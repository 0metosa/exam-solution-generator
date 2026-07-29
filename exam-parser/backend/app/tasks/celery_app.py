"""Celery task definitions for async processing.

Uses fakeredis (in-memory) when no real Redis is available.
"""

import os
from celery import Celery
from celery.result import AsyncResult

# Detect if real Redis is available; fall back to fakeredis
def _get_broker_url():
    url = os.getenv("CELERY_BROKER_URL", "")
    if url and url != "redis://localhost:6379/0":
        return url  # User configured a real Redis
    # Check if real Redis is reachable
    try:
        import redis
        r = redis.Redis(host="localhost", port=6379, socket_connect_timeout=1)
        r.ping()
        return "redis://localhost:6379/0"
    except Exception:
        pass
    # Fallback: use in-memory broker (no external Redis needed)
    return "memory://localhost/"

celery_app = Celery(
    "exam_parser",
    broker=_get_broker_url(),
    backend="cache+memory://",
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=600,
    result_expires=3600,
    worker_pool="solo",  # single-process for Windows compatibility
)


@celery_app.task(bind=True, name="process_exam_batch")
def process_exam_batch_task(
    self,
    image_paths: list[str],
    subject: str = "",
    title: str = "试卷解析",
) -> dict:
    """
    Celery task: process a batch of problem images.
    
    Updates task state with progress information.
    """
    from backend.app.services.pipeline import process_single_problem
    from backend.app.services.latex_service import generate_latex, compile_pdf
    from backend.app.config import OUTPUT_DIR

    total = len(image_paths)
    if total == 0:
        return {"status": "error", "message": "No images provided"}

    # Process each problem with progress updates
    problems = []
    for i, path in enumerate(image_paths):
        self.update_state(
            state="PROGRESS",
            meta={
                "current": i + 1,
                "total": total,
                "status": f"正在处理第 {i+1}/{total} 题...",
            },
        )

        from backend.app.services.mineru_service import extract_text
        extracted = extract_text(path)
        is_diagram = extracted.get("text_length", 0) < 20

        result = process_single_problem(
            image_path=path,
            subject=subject,
            is_diagram=is_diagram,
        )
        problems.append(result)

    # Generate LaTeX
    self.update_state(
        state="PROGRESS",
        meta={"current": total, "total": total, "status": "正在生成 PDF..."},
    )

    latex_source = generate_latex(problems, title=title, subject=subject)

    # Compile PDF
    pdf_path = compile_pdf(latex_source, OUTPUT_DIR)

    return {
        "status": "completed",
        "pdf_path": pdf_path,
        "total_problems": total,
        "problems": [
            {
                "problem_text": p["problem_text"][:100],
                "extraction_method": p.get("extraction_method", ""),
            }
            for p in problems
        ],
    }
