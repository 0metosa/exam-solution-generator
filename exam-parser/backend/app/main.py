"""FastAPI application for reliable problem parsing and PDF generation."""

import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.app.services import task_service
from backend.app.services.answer_equivalence import answers_equivalent
from backend.app.services.reliability import StageError
from backend.app.config import APP_VERSION


app = FastAPI(title=f"题目解析生成器 v{APP_VERSION}", version=APP_VERSION)

ROOT = Path(__file__).parent.parent.parent
UPLOAD_DIR = ROOT / "data" / "uploads"
OUTPUT_DIR = ROOT / "data" / "outputs"
MAX_IMAGES_PER_BATCH = 20
MAX_WORKERS = 3

_executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)


class RegenerateRequest(BaseModel):
    mode: str
    specified_answer: str = ""
    correction_note: str = ""

# Any work that was active before a restart must become explicitly retryable.
task_service.recover_interrupted_tasks()


def _unexpected_problem_error(exc: Exception) -> dict:
    return StageError(
        stage="task",
        code="unexpected_processing_failure",
        user_message="处理过程中发生异常，请重新生成此题。",
        retryable=False,
        detail=str(exc),
    ).to_dict()


def _compare_results(previous: dict, current: dict) -> tuple[str, list[str]]:
    """Compare the user-visible sections of two successful parsing results."""
    changed_sections = []
    for field in ("answer", "analysis", "solution"):
        old_value = re.sub(r"\s+", " ", previous.get(field, "")).strip()
        new_value = re.sub(r"\s+", " ", current.get(field, "")).strip()
        if field == "answer":
            changed = not answers_equivalent(old_value, new_value)
        else:
            changed = old_value != new_value
        if changed:
            changed_sections.append(field)
    return ("changed", changed_sections) if changed_sections else ("same", [])


def _process_one(
    task_id: str,
    index: int,
    image_path: str,
    subject: str,
    *,
    bypass_cache: bool = False,
    attempt_kind: str = "initial",
    attempt_started: bool = False,
    specified_answer: str = "",
    correction_note: str = "",
) -> str:
    """Process one problem without allowing its failure to abort the batch."""
    from backend.app.services.pipeline import process_single_problem

    task = task_service.get_task(task_id)
    previous = task["problems"][index] if task and index < len(task["problems"]) else {}
    if not attempt_started:
        task_service.start_problem_attempt(task_id, index, kind=attempt_kind)
    started = time.time()

    def progress(stage: str, message: str) -> None:
        task_service.update_problem_progress(task_id, index, stage, message)

    try:
        result = process_single_problem(
            image_path,
            subject=subject,
            bypass_cache=bypass_cache,
            progress_callback=progress,
            correction_mode=attempt_kind,
            previous_result=previous,
            specified_answer=specified_answer,
            correction_note=correction_note,
        )
        elapsed = round(time.time() - started, 1)
        if result.get("status") == "success":
            comparison = ""
            changed_sections = []
            if bypass_cache and any(previous.get(field) for field in ("answer", "analysis", "solution")):
                comparison, changed_sections = _compare_results(previous, result)
            task_service.save_problem_success(
                task_id,
                index,
                result,
                elapsed=elapsed,
                comparison=comparison,
                changed_sections=changed_sections,
                attempt_kind=attempt_kind,
            )
            if attempt_kind != "initial" and task and task.get("pdf_path"):
                task_service.update_task(task_id, pdf_path="")
            return "SUCCESS"

        task_service.save_problem_failure(
            task_id,
            index,
            result.get("error") or _unexpected_problem_error(RuntimeError("missing pipeline error")),
            problem_text=result.get("problem_text", ""),
            preserve_existing=bypass_cache,
            elapsed=elapsed,
        )
        return "FAILED"
    except Exception as exc:
        task_service.save_problem_failure(
            task_id,
            index,
            _unexpected_problem_error(exc),
            preserve_existing=bypass_cache,
            elapsed=round(time.time() - started, 1),
        )
        return "FAILED"


def _process_batch(task_id: str, image_paths: list[str], subject: str, title: str):
    """Process a batch in parallel while isolating every problem failure."""
    start_time = time.time()
    total = len(image_paths)
    task_service.update_task(task_id, state="PROCESSING", status=f"正在处理 0/{total} 题...")

    completed = 0
    try:
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, total)) as pool:
            futures = {
                pool.submit(_process_one, task_id, index, path, subject): index
                for index, path in enumerate(image_paths)
            }
            for future in as_completed(futures):
                # _process_one catches per-problem exceptions; result() only exposes infrastructure failures.
                try:
                    future.result()
                except Exception as exc:
                    index = futures[future]
                    task_service.save_problem_failure(task_id, index, _unexpected_problem_error(exc))
                completed += 1
                task_service.update_task(
                    task_id,
                    state="PROCESSING",
                    status=f"正在处理 {completed}/{total} 题...",
                )
    finally:
        task = task_service.get_task(task_id)
        if task:
            for problem in task["problems"]:
                if problem["state"] in ("PENDING", "PROCESSING"):
                    task_service.save_problem_failure(
                        task_id,
                        problem["index"],
                        _unexpected_problem_error(RuntimeError("batch processing stopped")),
                    )
        task_service.update_task(
            task_id,
            state="REVIEW",
            status="处理完成，请预览确认",
            elapsed=round(time.time() - start_time, 1),
            error="",
        )


def _finalize_pdf(task_id: str):
    """Generate a PDF without discarding successful problem results on failure."""
    from backend.app.services.latex_service import compile_pdf, generate_latex

    task = task_service.get_task(task_id)
    if not task:
        return
    if not task_service.all_problems_success(task_id):
        task_service.update_task(
            task_id,
            state="REVIEW",
            status="存在未成功题目，暂不能生成 PDF",
        )
        return

    task_service.update_task(task_id, state="GENERATING_PDF", status="正在生成 PDF...", error="")
    try:
        latex_source = generate_latex(
            task["problems"],
            title=task["title"],
            subject=task["subject"],
            output_dir=str(OUTPUT_DIR),
        )
        pdf_path = compile_pdf(latex_source, OUTPUT_DIR)
        task_service.update_task(
            task_id,
            state="SUCCESS",
            status="PDF 已生成",
            pdf_path=pdf_path,
            error="",
        )
    except Exception as exc:
        task_service.update_task(
            task_id,
            state="REVIEW",
            status="PDF 生成失败，可重新尝试",
            error=str(exc),
        )


def _regenerate_problem(
    task_id: str,
    index: int,
    mode: str,
    specified_answer: str,
    correction_note: str,
):
    """Start a fresh processing attempt for one failed or successful problem."""
    task = task_service.get_task(task_id)
    if not task or index >= len(task["problems"]):
        return

    problem = task["problems"][index]
    _process_one(
        task_id,
        index,
        problem["image_path"],
        task["subject"],
        bypass_cache=True,
        attempt_kind=mode,
        attempt_started=True,
        specified_answer=specified_answer,
        correction_note=correction_note,
    )
    task_service.refresh_task_processing_state(task_id)


@app.get("/api/health")
async def health_check():
    from backend.app.services.latex_service import check_latex_available

    return {
        "status": "ok",
        "version": f"v{APP_VERSION}",
        "latex_available": check_latex_available(),
    }


@app.post("/api/upload")
async def upload_problems(
    files: list[UploadFile] = File(...),
    subject: str = Form(""),
    title: str = Form("试卷解析"),
):
    if not files:
        raise HTTPException(status_code=400, detail="请上传至少一张题目图片")
    if len(files) > MAX_IMAGES_PER_BATCH:
        raise HTTPException(status_code=400, detail=f"单次最多 {MAX_IMAGES_PER_BATCH} 张")

    batch_dir = Path(UPLOAD_DIR) / uuid.uuid4().hex[:8]
    batch_dir.mkdir(parents=True, exist_ok=True)

    image_paths = []
    for uploaded in files:
        if not uploaded.filename:
            continue
        ext = Path(uploaded.filename).suffix or ".png"
        filepath = batch_dir / f"{uuid.uuid4().hex[:8]}{ext}"
        filepath.write_bytes(await uploaded.read())
        image_paths.append(str(filepath))

    if not image_paths:
        raise HTTPException(status_code=400, detail="没有成功保存的图片")

    task_id = uuid.uuid4().hex[:12]
    task_service.create_task(task_id, image_paths, subject=subject, title=title)
    _executor.submit(_process_batch, task_id, image_paths, subject, title)

    return {"task_id": task_id, "status": "processing", "image_count": len(image_paths)}


def _public_error(error: dict | None) -> dict | None:
    if not error:
        return None
    return {
        "stage": error.get("stage", "unknown"),
        "code": error.get("code", "unknown_error"),
        "message": error.get("message", "处理失败，请重试。"),
        "retryable": bool(error.get("retryable", False)),
    }


@app.get("/api/status/{task_id}")
async def task_status(task_id: str):
    task = task_service.get_task(task_id)
    if not task:
        return {"task_id": task_id, "state": "NOT_FOUND"}

    terminal_states = {"SUCCESS", "FAILED", "INTERRUPTED"}
    current = sum(1 for problem in task["problems"] if problem["state"] in terminal_states)
    result = {
        "task_id": task_id,
        "state": task["state"],
        "status": task["status"],
        "current": current,
        "total": len(task["problems"]),
    }
    if task.get("elapsed") is not None:
        result["elapsed"] = task["elapsed"]
    if task.get("error"):
        result["error"] = "PDF 生成失败，请检查 LaTeX 环境后重试。"

    if task["state"] in ("PENDING", "REVIEW", "PROCESSING", "GENERATING_PDF", "SUCCESS"):
        result["problems"] = [
            {
                "index": problem["index"],
                "state": problem["state"],
                "answer": problem["answer"],
                "analysis": problem["analysis"],
                "solution": problem["solution"],
                "problem_text_available": bool(problem["problem_text"].strip()),
                "error": _public_error(problem["error"]),
                "stage": problem["stage"],
                "stage_message": problem["stage_message"],
                "attempt_number": problem["attempt_number"],
                "attempt_kind": problem["attempt_kind"],
                "started_at": problem["started_at"],
                "completed_at": problem["completed_at"],
                "elapsed": problem["elapsed"],
                "from_cache": problem["from_cache"],
                "comparison": problem["comparison"],
                "changed_sections": problem["changed_sections"],
            }
            for problem in task["problems"]
        ]

    if task.get("pdf_path"):
        result["pdf_url"] = f"/api/download/{task_id}"
    return result


@app.get("/api/download/{task_id}")
async def download_result(task_id: str):
    task = task_service.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")

    pdf_path = task.get("pdf_path", "")
    if not pdf_path or not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="PDF 文件不存在")
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=f"{task.get('title', '试卷解析')}.pdf",
    )


@app.post("/api/confirm/{task_id}")
async def confirm_and_generate(task_id: str):
    task = task_service.get_task(task_id)
    if not task or task["state"] != "REVIEW":
        raise HTTPException(status_code=400, detail="任务不在预览状态")
    if not task_service.all_problems_success(task_id):
        raise HTTPException(status_code=400, detail="存在未成功题目，请先重新生成")

    task_service.update_task(task_id, state="GENERATING_PDF", status="正在生成 PDF...", error="")
    _executor.submit(_finalize_pdf, task_id)
    return {"status": "generating"}


@app.post("/api/regenerate/{task_id}/{problem_index}")
async def regenerate_problem(
    task_id: str,
    problem_index: int,
    request: RegenerateRequest,
):
    task = task_service.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task["state"] not in ("REVIEW", "PROCESSING", "SUCCESS"):
        raise HTTPException(status_code=400, detail="只能在预览状态重新生成")
    if problem_index < 0 or problem_index >= len(task["problems"]):
        raise HTTPException(status_code=400, detail="题目索引无效")

    problem = task["problems"][problem_index]
    if problem["state"] == "PROCESSING":
        raise HTTPException(status_code=409, detail="此题正在处理中")

    allowed_modes = {"reidentify", "resolve", "rewrite", "specified_answer"}
    if request.mode not in allowed_modes:
        raise HTTPException(status_code=400, detail="重新生成方式无效")
    if len(request.correction_note) > 1000:
        raise HTTPException(status_code=400, detail="修正说明不能超过 1000 字")
    specified_answer = request.specified_answer.strip()
    if len(specified_answer) > 2000:
        raise HTTPException(status_code=400, detail="指定答案不能超过 2000 字")
    if request.mode != "reidentify" and not problem.get("problem_text", "").strip():
        raise HTTPException(status_code=400, detail="尚未识别出题目文本，只能重新识题")
    if request.mode == "rewrite" and not problem.get("answer", "").strip():
        raise HTTPException(status_code=400, detail="当前没有可保留的答案")
    if request.mode == "specified_answer" and not specified_answer:
        raise HTTPException(status_code=400, detail="请填写指定答案")

    task_service.start_problem_attempt(task_id, problem_index, kind=request.mode)
    task_service.update_task(
        task_id,
        state="PROCESSING",
        status=f"正在重新生成第 {problem_index + 1} 题...",
        error="",
    )
    _executor.submit(
        _regenerate_problem,
        task_id,
        problem_index,
        request.mode,
        specified_answer,
        request.correction_note.strip(),
    )
    return {
        "status": "regenerating",
        "problem_index": problem_index,
        "mode": request.mode,
    }


frontend_dir = ROOT / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
