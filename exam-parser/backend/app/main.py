"""FastAPI application — REST API for exam parser with preview & regeneration."""

import os
import uuid
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="题目解析生成器")

# ── Configuration ──
ROOT = Path(__file__).parent.parent.parent
UPLOAD_DIR = ROOT / "data" / "uploads"
OUTPUT_DIR = ROOT / "data" / "outputs"
MAX_IMAGES_PER_BATCH = 20
MAX_WORKERS = 3

_executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)
_tasks: dict = {}
_lock = threading.Lock()


def _process_batch(task_id: str, image_paths: list[str], subject: str, title: str):
    """Background processing — process problems in parallel."""
    import time
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from backend.app.services.pipeline import process_single_problem
    from backend.app.services.mineru_service import extract_text

    start_time = time.time()
    total = len(image_paths)

    try:
        # Pre-extract text for is_diagram detection (fast, done serially)
        extracted_list = []
        for path in image_paths:
            ext = extract_text(path)
            extracted_list.append(ext)

        # Process in parallel, up to 3 at a time
        problems = [None] * total
        completed = 0

        def process_one(idx, path, ext):
            is_diagram = ext.get("text_length", 0) < 20
            result = process_single_problem(path, subject=subject, is_diagram=is_diagram)
            return idx, {
                "answer": result.get("answer", ""),
                "analysis": result.get("analysis", ""),
                "solution": result.get("solution", ""),
                "image_path": path,
                "problem_text": result.get("problem_text", ""),
                "is_diagram": is_diagram,
            }

        with ThreadPoolExecutor(max_workers=min(3, total)) as pool:
            futures = {pool.submit(process_one, i, image_paths[i], extracted_list[i]): i for i in range(total)}
            for future in as_completed(futures):
                idx, problem = future.result()
                problems[idx] = problem
                completed += 1
                with _lock:
                    _tasks[task_id] = {
                        "state": "PROGRESS",
                        "current": completed,
                        "total": total,
                        "status": f"正在处理第 {completed}/{total} 题...",
                    }

        with _lock:
            _tasks[task_id] = {
                "state": "REVIEW",
                "current": total,
                "total": total,
                "status": "处理完成，请预览确认",
                "problems": problems,
                "subject": subject,
                "title": title,
                "image_paths": image_paths,
                "elapsed": round(time.time() - start_time, 1),
            }
    except Exception as e:
        with _lock:
            _tasks[task_id] = {
                "state": "FAILURE",
                "status": "处理失败",
                "error": str(e),
            }


def _finalize_pdf(task_id: str):
    """Generate the final PDF from reviewed problems."""
    try:
        from backend.app.services.latex_service import generate_latex, compile_pdf

        with _lock:
            info = _tasks.get(task_id, {})
        problems = info.get("problems", [])
        subject = info.get("subject", "")
        title = info.get("title", "试卷解析")

        # Build problem dicts for LaTeX
        latex_problems = []
        for p in problems:
            latex_problems.append({
                "answer": p.get("answer", ""),
                "analysis": p.get("analysis", ""),
                "solution": p.get("solution", ""),
                "image_path": p.get("image_path", ""),
                "problem_text": p.get("problem_text", ""),
            })

        latex = generate_latex(latex_problems, title=title, subject=subject)
        pdf_path = compile_pdf(latex, OUTPUT_DIR)

        with _lock:
            _tasks[task_id]["state"] = "SUCCESS"
            _tasks[task_id]["status"] = "PDF 已生成"
            _tasks[task_id]["pdf_path"] = pdf_path
    except Exception as e:
        with _lock:
            _tasks[task_id]["status"] = f"PDF 生成失败: {e}"


def _regenerate_problem(task_id: str, index: int):
    """Regenerate a single problem."""
    try:
        from backend.app.services.mineru_service import extract_text
        from backend.app.services.pipeline import process_single_problem

        with _lock:
            info = _tasks.get(task_id, {})
        problems = info.get("problems", [])
        subject = info.get("subject", "")
        image_paths = info.get("image_paths", [])

        if index >= len(image_paths):
            return

        path = image_paths[index]
        extracted = extract_text(path)
        is_diagram = extracted.get("text_length", 0) < 20

        with _lock:
            _tasks[task_id][f"regenerating_{index}"] = True
            _tasks[task_id]["status"] = f"正在重新生成第 {index+1} 题..."

        result = process_single_problem(path, subject=subject, is_diagram=is_diagram)

        with _lock:
            problems[index] = {
                "answer": result.get("answer", ""),
                "analysis": result.get("analysis", ""),
                "solution": result.get("solution", ""),
                "image_path": path,
                "problem_text": result.get("problem_text", ""),
                "is_diagram": is_diagram,
            }
            _tasks[task_id]["problems"] = problems
            _tasks[task_id]["status"] = "处理完成，请预览确认"
            _tasks[task_id].pop(f"regenerating_{index}", None)
    except Exception as e:
        with _lock:
            _tasks[task_id]["status"] = f"重新生成失败: {e}"
            _tasks[task_id].pop(f"regenerating_{index}", None)


# ── API Endpoints ──

@app.get("/api/health")
async def health_check():
    from backend.app.services.latex_service import check_latex_available
    return {"status": "ok", "latex_available": check_latex_available()}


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
    for f in files:
        if not f.filename:
            continue
        ext = Path(f.filename).suffix or ".png"
        filepath = batch_dir / f"{uuid.uuid4().hex[:8]}{ext}"
        content = await f.read()
        filepath.write_bytes(content)
        image_paths.append(str(filepath))

    if not image_paths:
        raise HTTPException(status_code=400, detail="没有成功保存的图片")

    task_id = uuid.uuid4().hex[:12]
    with _lock:
        _tasks[task_id] = {"state": "PENDING", "status": "等待处理..."}

    _executor.submit(_process_batch, task_id, image_paths, subject, title)

    return {"task_id": task_id, "status": "processing", "image_count": len(image_paths)}


@app.get("/api/status/{task_id}")
async def task_status(task_id: str):
    with _lock:
        info = _tasks.get(task_id, {}).copy()

    if not info:
        return {"task_id": task_id, "state": "NOT_FOUND"}

    result = {"task_id": task_id}
    # Always include state, status, current, total, elapsed
    for k in ("state", "status", "current", "total", "elapsed"):
        if k in info:
            result[k] = info[k]

    # In REVIEW state: include problems for preview
    if info.get("state") == "REVIEW" or info.get("state") == "SUCCESS":
        problems = info.get("problems", [])
        # Only send display fields, not raw paths
        display_problems = []
        for p in problems:
            display_problems.append({
                "answer": p.get("answer", ""),
                "analysis": p.get("analysis", ""),
                "solution": p.get("solution", ""),
                "index": len(display_problems),
            })
        result["problems"] = display_problems

    if info.get("state") == "SUCCESS":
        result["pdf_url"] = f"/api/download/{task_id}"

    return result


@app.get("/api/download/{task_id}")
async def download_result(task_id: str):
    with _lock:
        info = _tasks.get(task_id)

    if not info or info.get("state") != "SUCCESS":
        raise HTTPException(status_code=404, detail="任务未完成或不存在")

    pdf_path = info.get("pdf_path", "")
    if not pdf_path or not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="PDF 文件不存在")

    title = info.get("title", "试卷解析")
    return FileResponse(pdf_path, media_type="application/pdf", filename=f"{title}.pdf")


@app.post("/api/confirm/{task_id}")
async def confirm_and_generate(task_id: str):
    """Confirm review and generate final PDF."""
    with _lock:
        info = _tasks.get(task_id)

    if not info or info.get("state") != "REVIEW":
        raise HTTPException(status_code=400, detail="任务不在预览状态")

    _executor.submit(_finalize_pdf, task_id)
    return {"status": "generating"}


@app.post("/api/regenerate/{task_id}/{problem_index}")
async def regenerate_problem(task_id: str, problem_index: int):
    """Regenerate a single problem."""
    with _lock:
        info = _tasks.get(task_id)

    if not info:
        raise HTTPException(status_code=404, detail="任务不存在")
    if info.get("state") not in ("REVIEW", "SUCCESS"):
        raise HTTPException(status_code=400, detail="只能在预览状态重新生成")

    max_idx = len(info.get("problems", []))
    if problem_index >= max_idx:
        raise HTTPException(status_code=400, detail=f"题目索引无效 (0~{max_idx-1})")

    _executor.submit(_regenerate_problem, task_id, problem_index)
    return {"status": "regenerating", "problem_index": problem_index}


# ── Static files for frontend ──
frontend_dir = ROOT / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
