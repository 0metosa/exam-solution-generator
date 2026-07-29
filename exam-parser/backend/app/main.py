"""FastAPI application — REST API for exam parser.

Uses in-memory task queue (no Redis/Celery required).
"""

import os
import uuid
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.config import UPLOAD_DIR, OUTPUT_DIR, MAX_IMAGES_PER_BATCH

app = FastAPI(title="高中题目解析生成器", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
Path(OUTPUT_DIR).mkdir(parents=True, exist_ok=True)

# ── In-memory task store ──
_tasks: dict[str, dict] = {}
_executor = ThreadPoolExecutor(max_workers=2)
_lock = threading.Lock()


def _process_batch(task_id: str, image_paths: list[str], subject: str, title: str):
    """Background processing function."""
    try:
        from backend.app.services.pipeline import process_single_problem
        from backend.app.services.latex_service import generate_latex, compile_pdf

        total = len(image_paths)
        problems = []

        for i, path in enumerate(image_paths):
            with _lock:
                _tasks[task_id] = {
                    "state": "PROGRESS",
                    "current": i + 1,
                    "total": total,
                    "status": f"正在处理第 {i+1}/{total} 题...",
                }

            from backend.app.services.mineru_service import extract_text
            extracted = extract_text(path)
            is_diagram = extracted.get("text_length", 0) < 20
            result = process_single_problem(path, subject=subject, is_diagram=is_diagram)
            problems.append(result)

        with _lock:
            _tasks[task_id] = {
                "state": "PROGRESS",
                "current": total,
                "total": total,
                "status": "正在生成 PDF...",
            }

        latex = generate_latex(problems, title=title, subject=subject)
        pdf_path = compile_pdf(latex, OUTPUT_DIR)

        with _lock:
            _tasks[task_id] = {
                "state": "SUCCESS",
                "status": "处理完成",
                "pdf_path": pdf_path,
                "total_problems": total,
            }
    except Exception as e:
        with _lock:
            _tasks[task_id] = {
                "state": "FAILURE",
                "status": "处理失败",
                "error": str(e),
            }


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
        info = _tasks.get(task_id)
    if not info:
        return {"task_id": task_id, "state": "NOT_FOUND"}

    result = {"task_id": task_id, **info}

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


# Static files for frontend
frontend_dir = Path(__file__).parent.parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
