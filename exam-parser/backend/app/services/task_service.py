"""SQLite persistence for parsing tasks and per-problem states."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path


DB_PATH: str | None = None
_lock = threading.RLock()


def _get_db_path() -> str:
    global DB_PATH
    if DB_PATH is None:
        root = Path(__file__).resolve().parents[3]
        DB_PATH = str(root / "data" / "cache" / "tasks.db")
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return DB_PATH


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_get_db_path(), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def _init_db() -> None:
    with _lock, _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS parsing_tasks (
                task_id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                status TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '试卷解析',
                pdf_path TEXT NOT NULL DEFAULT '',
                error TEXT NOT NULL DEFAULT '',
                elapsed REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS task_problems (
                task_id TEXT NOT NULL,
                problem_index INTEGER NOT NULL,
                image_path TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'PENDING',
                answer TEXT NOT NULL DEFAULT '',
                analysis TEXT NOT NULL DEFAULT '',
                solution TEXT NOT NULL DEFAULT '',
                problem_text TEXT NOT NULL DEFAULT '',
                is_diagram INTEGER NOT NULL DEFAULT 0,
                error_json TEXT NOT NULL DEFAULT '',
                stage TEXT NOT NULL DEFAULT 'waiting',
                stage_message TEXT NOT NULL DEFAULT '等待开始',
                attempt_number INTEGER NOT NULL DEFAULT 0,
                attempt_kind TEXT NOT NULL DEFAULT 'initial',
                started_at TEXT NOT NULL DEFAULT '',
                completed_at TEXT NOT NULL DEFAULT '',
                problem_elapsed REAL,
                from_cache INTEGER NOT NULL DEFAULT 0,
                comparison TEXT NOT NULL DEFAULT '',
                changed_sections_json TEXT NOT NULL DEFAULT '',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (task_id, problem_index),
                FOREIGN KEY (task_id) REFERENCES parsing_tasks(task_id) ON DELETE CASCADE
            );
            """
        )
        _ensure_problem_columns(conn)


def _ensure_problem_columns(conn: sqlite3.Connection) -> None:
    """Apply additive migrations to task databases created by earlier versions."""
    existing = {
        row["name"] for row in conn.execute("PRAGMA table_info(task_problems)").fetchall()
    }
    columns = {
        "stage": "TEXT NOT NULL DEFAULT 'waiting'",
        "stage_message": "TEXT NOT NULL DEFAULT '等待开始'",
        "attempt_number": "INTEGER NOT NULL DEFAULT 0",
        "attempt_kind": "TEXT NOT NULL DEFAULT 'initial'",
        "started_at": "TEXT NOT NULL DEFAULT ''",
        "completed_at": "TEXT NOT NULL DEFAULT ''",
        "problem_elapsed": "REAL",
        "from_cache": "INTEGER NOT NULL DEFAULT 0",
        "comparison": "TEXT NOT NULL DEFAULT ''",
        "changed_sections_json": "TEXT NOT NULL DEFAULT ''",
    }
    for name, definition in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE task_problems ADD COLUMN {name} {definition}")


def create_task(task_id: str, image_paths: list[str], *, subject: str, title: str) -> None:
    _init_db()
    with _lock, _connect() as conn:
        conn.execute(
            """INSERT INTO parsing_tasks (task_id, state, status, subject, title)
               VALUES (?, 'PENDING', '等待处理...', ?, ?)""",
            (task_id, subject, title),
        )
        conn.executemany(
            """INSERT INTO task_problems (task_id, problem_index, image_path, state)
               VALUES (?, ?, ?, 'PENDING')""",
            [(task_id, index, path) for index, path in enumerate(image_paths)],
        )


def update_task(task_id: str, **fields) -> None:
    allowed = {"state", "status", "pdf_path", "error", "elapsed"}
    values = {key: value for key, value in fields.items() if key in allowed}
    if not values:
        return
    values["updated_at"] = None
    assignments = []
    params = []
    for key, value in values.items():
        if key == "updated_at":
            assignments.append("updated_at = CURRENT_TIMESTAMP")
        else:
            assignments.append(f"{key} = ?")
            params.append(value)
    params.append(task_id)
    _init_db()
    with _lock, _connect() as conn:
        conn.execute(
            f"UPDATE parsing_tasks SET {', '.join(assignments)} WHERE task_id = ?",
            params,
        )


def set_problem_state(task_id: str, index: int, state: str, error: dict | None = None) -> None:
    _init_db()
    error_json = json.dumps(error, ensure_ascii=False) if error else ""
    with _lock, _connect() as conn:
        conn.execute(
            """UPDATE task_problems
               SET state = ?, error_json = ?, updated_at = CURRENT_TIMESTAMP
               WHERE task_id = ? AND problem_index = ?""",
            (state, error_json, task_id, index),
        )


def start_problem_attempt(task_id: str, index: int, *, kind: str = "regenerate") -> None:
    """Start a new attempt while preserving the previous successful content."""
    _init_db()
    started_at = datetime.now().isoformat(timespec="seconds")
    waiting_message = {
        "initial": "等待开始",
        "reidentify": "等待重新识题",
        "resolve": "等待重新解题",
        "rewrite": "等待重写解析",
        "specified_answer": "等待按指定答案生成解析",
    }.get(kind, "等待开始")
    with _lock, _connect() as conn:
        conn.execute(
            """UPDATE task_problems
               SET state = 'PROCESSING', stage = 'waiting', stage_message = ?,
                   attempt_number = attempt_number + 1, attempt_kind = ?,
                   started_at = ?, completed_at = '', problem_elapsed = NULL,
                   from_cache = 0, comparison = '', changed_sections_json = '',
                   error_json = '', updated_at = CURRENT_TIMESTAMP
               WHERE task_id = ? AND problem_index = ?""",
            (waiting_message, kind, started_at, task_id, index),
        )


def queue_problem_attempt(task_id: str, index: int, *, kind: str) -> None:
    """Mark an attempt as queued without starting its elapsed-time clock."""
    _init_db()
    with _lock, _connect() as conn:
        conn.execute(
            """UPDATE task_problems
               SET state = 'PENDING', stage = 'queued', stage_message = '等待处理名额',
                   attempt_kind = ?, completed_at = '', problem_elapsed = NULL,
                   started_at = '',
                   from_cache = 0, comparison = '', changed_sections_json = '',
                   error_json = '', updated_at = CURRENT_TIMESTAMP
               WHERE task_id = ? AND problem_index = ?""",
            (kind, task_id, index),
        )


def update_problem_progress(task_id: str, index: int, stage: str, message: str) -> None:
    _init_db()
    with _lock, _connect() as conn:
        conn.execute(
            """UPDATE task_problems
               SET state = 'PROCESSING', stage = ?, stage_message = ?,
                   updated_at = CURRENT_TIMESTAMP
               WHERE task_id = ? AND problem_index = ?""",
            (stage, message, task_id, index),
        )


def save_problem_success(
    task_id: str,
    index: int,
    result: dict,
    *,
    elapsed: float | None = None,
    comparison: str = "",
    changed_sections: list[str] | None = None,
    attempt_kind: str = "",
) -> None:
    _init_db()
    completed_at = datetime.now().isoformat(timespec="seconds")
    from_cache = bool(result.get("cached", False))
    if from_cache:
        stage_message = "已从缓存载入"
    elif attempt_kind == "reidentify":
        stage_message = (
            "重新识题完成，结果与上次一致"
            if comparison == "same"
            else "重新识题完成，解析已更新"
        )
    elif attempt_kind == "resolve":
        stage_message = "重新解题成功，答案已更新"
    elif attempt_kind == "rewrite":
        stage_message = "解析已重写"
    elif attempt_kind == "specified_answer":
        stage_message = "已采用指定答案并生成解析"
    elif comparison == "same":
        stage_message = "重新生成成功，结果与上次一致"
    elif comparison == "changed":
        stage_message = "重新生成成功，解析已更新"
    else:
        stage_message = "生成成功"
    with _lock, _connect() as conn:
        conn.execute(
            """UPDATE task_problems
               SET state = 'SUCCESS', answer = ?, analysis = ?, solution = ?,
                   problem_text = ?, is_diagram = ?, error_json = '',
                   stage = ?, stage_message = ?, completed_at = ?, problem_elapsed = ?,
                   from_cache = ?, comparison = ?, changed_sections_json = ?,
                   updated_at = CURRENT_TIMESTAMP
               WHERE task_id = ? AND problem_index = ?""",
            (
                result.get("answer", ""),
                result.get("analysis", ""),
                result.get("solution", ""),
                result.get("problem_text", ""),
                1 if result.get("is_diagram") else 0,
                "cached" if from_cache else "completed",
                stage_message,
                completed_at,
                elapsed,
                1 if from_cache else 0,
                comparison,
                json.dumps(changed_sections or [], ensure_ascii=False),
                task_id,
                index,
            ),
        )


def save_problem_failure(
    task_id: str,
    index: int,
    error: dict,
    *,
    problem_text: str = "",
    preserve_existing: bool = False,
    elapsed: float | None = None,
) -> None:
    _init_db()
    completed_at = datetime.now().isoformat(timespec="seconds")
    with _lock, _connect() as conn:
        if preserve_existing:
            conn.execute(
                """UPDATE task_problems
                   SET state = 'FAILED', stage = 'failed', stage_message = ?,
                       error_json = ?, completed_at = ?, problem_elapsed = ?,
                       updated_at = CURRENT_TIMESTAMP
                   WHERE task_id = ? AND problem_index = ?""",
                (
                    error.get("message", "处理失败，请重试。"),
                    json.dumps(error, ensure_ascii=False),
                    completed_at,
                    elapsed,
                    task_id,
                    index,
                ),
            )
        else:
            conn.execute(
                """UPDATE task_problems
                   SET state = 'FAILED', answer = '', analysis = '', solution = '',
                       problem_text = ?, stage = 'failed', stage_message = ?,
                       error_json = ?, completed_at = ?, problem_elapsed = ?,
                       updated_at = CURRENT_TIMESTAMP
                   WHERE task_id = ? AND problem_index = ?""",
                (
                    problem_text,
                    error.get("message", "处理失败，请重试。"),
                    json.dumps(error, ensure_ascii=False),
                    completed_at,
                    elapsed,
                    task_id,
                    index,
                ),
            )


def get_task(task_id: str) -> dict | None:
    _init_db()
    with _lock, _connect() as conn:
        task = conn.execute(
            "SELECT * FROM parsing_tasks WHERE task_id = ?", (task_id,)
        ).fetchone()
        if not task:
            return None
        rows = conn.execute(
            """SELECT * FROM task_problems WHERE task_id = ?
               ORDER BY problem_index""",
            (task_id,),
        ).fetchall()

    problems = []
    for row in rows:
        error = json.loads(row["error_json"]) if row["error_json"] else None
        changed_sections = (
            json.loads(row["changed_sections_json"])
            if row["changed_sections_json"]
            else []
        )
        problems.append(
            {
                "index": row["problem_index"],
                "image_path": row["image_path"],
                "state": row["state"],
                "answer": row["answer"],
                "analysis": row["analysis"],
                "solution": row["solution"],
                "problem_text": row["problem_text"],
                "is_diagram": bool(row["is_diagram"]),
                "error": error,
                "stage": row["stage"],
                "stage_message": row["stage_message"],
                "attempt_number": row["attempt_number"],
                "attempt_kind": row["attempt_kind"],
                "started_at": row["started_at"],
                "completed_at": row["completed_at"],
                "elapsed": row["problem_elapsed"],
                "from_cache": bool(row["from_cache"]),
                "comparison": row["comparison"],
                "changed_sections": changed_sections,
            }
        )

    return {
        "task_id": task["task_id"],
        "state": task["state"],
        "status": task["status"],
        "subject": task["subject"],
        "title": task["title"],
        "pdf_path": task["pdf_path"],
        "error": task["error"],
        "elapsed": task["elapsed"],
        "problems": problems,
        "image_paths": [problem["image_path"] for problem in problems],
    }


def all_problems_success(task_id: str) -> bool:
    task = get_task(task_id)
    return bool(task and task["problems"] and all(p["state"] == "SUCCESS" for p in task["problems"]))


def refresh_task_processing_state(task_id: str) -> None:
    """Derive the task state from its per-problem states."""
    task = get_task(task_id)
    if not task:
        return
    active = [p for p in task["problems"] if p["state"] in ("PENDING", "PROCESSING")]
    if active:
        update_task(
            task_id,
            state="PROCESSING",
            status=f"正在处理 {len(active)} 道题...",
        )
    else:
        update_task(task_id, state="REVIEW", status="处理完成，请预览确认")


def recover_interrupted_tasks() -> None:
    """Mark work that was in-flight during a process restart as interrupted."""
    _init_db()
    interrupted_error = json.dumps(
        {
            "stage": "task",
            "code": "processing_interrupted",
            "message": "服务重启导致处理被中断，请重新生成此题。",
            "retryable": True,
        },
        ensure_ascii=False,
    )
    with _lock, _connect() as conn:
        conn.execute(
            """UPDATE task_problems
               SET state = 'INTERRUPTED', error_json = ?, updated_at = CURRENT_TIMESTAMP
               WHERE state IN ('PENDING', 'PROCESSING')
                 AND task_id IN (
                     SELECT task_id FROM parsing_tasks WHERE state = 'PROCESSING'
                 )""",
            (interrupted_error,),
        )
        conn.execute(
            """UPDATE parsing_tasks
               SET state = 'REVIEW', status = '处理被中断，请重试未完成题目',
                   error = '', updated_at = CURRENT_TIMESTAMP
               WHERE state IN ('PROCESSING', 'GENERATING_PDF')"""
        )
