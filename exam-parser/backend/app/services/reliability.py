"""Shared reliability primitives for external calls and pipeline failures."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, TypeVar


T = TypeVar("T")


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 2
    base_delay_seconds: float = 0.5


@dataclass(frozen=True)
class StageError:
    stage: str
    code: str
    user_message: str
    retryable: bool = False
    detail: str = ""

    def to_dict(self, include_detail: bool = True) -> dict:
        result = {
            "stage": self.stage,
            "code": self.code,
            "message": self.user_message,
            "retryable": self.retryable,
        }
        if include_detail and self.detail:
            result["detail"] = self.detail
        return result


class StageFailure(RuntimeError):
    def __init__(self, error: StageError):
        super().__init__(error.user_message)
        self.error = error


def is_transient_exception(exc: Exception) -> bool:
    """Return True for network-style failures that are safe to retry."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True

    response = getattr(exc, "response", None)
    status_code = getattr(response, "status_code", None)
    if status_code == 429 or (isinstance(status_code, int) and status_code >= 500):
        return True

    name = exc.__class__.__name__.lower()
    text = str(exc).lower()
    transient_markers = ("timeout", "timed out", "connection", "rate limit", "temporarily unavailable")
    return any(marker in name or marker in text for marker in transient_markers)


def retry_call(
    operation: Callable[[], T],
    *,
    policy: RetryPolicy | None = None,
    is_retryable: Callable[[Exception], bool] = is_transient_exception,
) -> T:
    """Run an operation and retry only failures classified as transient."""
    policy = policy or RetryPolicy()
    attempt = 0

    while True:
        try:
            return operation()
        except Exception as exc:
            if attempt >= policy.max_retries or not is_retryable(exc):
                raise
            delay = policy.base_delay_seconds * (2 ** attempt)
            attempt += 1
            time.sleep(delay)


def failed_problem(error: StageError, *, problem_text: str = "", image_path: str = "") -> dict:
    """Build the canonical failed-problem result returned by the pipeline."""
    return {
        "status": "failed",
        "problem_text": problem_text,
        "image_path": image_path,
        "answer": "",
        "analysis": "",
        "solution": "",
        "error": error.to_dict(),
    }
