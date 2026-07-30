"""SQLite cache for processed problems — avoids reprocessing identical images."""

import hashlib
import json
import os
import sqlite3
import threading
from pathlib import Path

DB_PATH = None
_lock = threading.Lock()


def _get_db():
    global DB_PATH
    if DB_PATH is None:
        root = Path(__file__).parent.parent.parent.parent
        DB_PATH = str(root / "data" / "cache" / "problems.db")
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return DB_PATH


def _init_db():
    db = _get_db()
    with _lock:
        conn = sqlite3.connect(db)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS problems (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_hash TEXT UNIQUE NOT NULL,
                subject TEXT DEFAULT '',
                answer TEXT DEFAULT '',
                analysis TEXT DEFAULT '',
                solution TEXT DEFAULT '',
                problem_text TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                hit_count INTEGER DEFAULT 1
            )
        """)
        conn.commit()
    return conn


def _image_hash(image_path: str) -> str:
    """Compute SHA256 hash of image file."""
    sha = hashlib.sha256()
    with open(image_path, "rb") as f:
        while True:
            chunk = f.read(8192)
            if not chunk:
                break
            sha.update(chunk)
    return sha.hexdigest()


def cache_get(image_path: str) -> dict | None:
    """Look up a problem by image hash. Returns None if not found."""
    try:
        h = _image_hash(image_path)
        conn = _init_db()
        row = conn.execute(
            "SELECT answer, analysis, solution, problem_text, subject, hit_count FROM problems WHERE image_hash = ?",
            (h,)
        ).fetchone()
        conn.close()
        if row:
            # Update hit count
            _init_db().execute(
                "UPDATE problems SET hit_count = hit_count + 1 WHERE image_hash = ?", (h,)
            ).connection.commit()
            return {
                "answer": row[0],
                "analysis": row[1],
                "solution": row[2],
                "problem_text": row[3],
                "subject": row[4],
                "cached": True,
            }
        return None
    except Exception as e:
        print(f"Cache read error: {e}")
        return None


def cache_put(image_path: str, result: dict, subject: str = ""):
    """Store a processed problem in the cache."""
    try:
        h = _image_hash(image_path)
        conn = _init_db()
        conn.execute(
            """INSERT OR REPLACE INTO problems 
               (image_hash, subject, answer, analysis, solution, problem_text)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                h,
                subject,
                result.get("answer", ""),
                result.get("analysis", ""),
                result.get("solution", ""),
                result.get("problem_text", ""),
            )
        )
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Cache write error: {e}")


def cache_stats() -> dict:
    """Return cache statistics."""
    try:
        conn = _init_db()
        count = conn.execute("SELECT COUNT(*), SUM(hit_count) FROM problems").fetchone()
        conn.close()
        return {"total_problems": count[0] or 0, "total_hits": count[1] or 0}
    except Exception:
        return {"total_problems": 0, "total_hits": 0}
