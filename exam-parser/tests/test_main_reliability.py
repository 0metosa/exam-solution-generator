import asyncio
import threading
import time

import pytest
from fastapi import HTTPException

from backend.app import main
from backend.app.config import APP_VERSION
from backend.app.services import pipeline


def test_backend_exposes_v1_1_version(monkeypatch):
    from backend.app.services import latex_service

    monkeypatch.setattr(latex_service, "check_latex_available", lambda: True)
    health = asyncio.run(main.health_check())

    assert APP_VERSION == "1.1"
    assert main.app.version == "1.1"
    assert health["version"] == "v1.1"
    assert health["problem_concurrency"]["limit"] == main.MAX_CONCURRENT_PROBLEMS
    assert set(health["problem_concurrency"]) == {"limit", "active", "waiting"}


def test_fifo_problem_executor_enforces_limit_and_submission_order():
    executor = main.FIFOProblemExecutor(max_workers=1)
    first_started = threading.Event()
    release_first = threading.Event()
    order = []

    def first():
        order.append("first")
        first_started.set()
        release_first.wait(timeout=2)

    def second():
        order.append("second")

    first_future = executor.submit(first)
    second_future = executor.submit(second)
    assert first_started.wait(timeout=2)
    assert executor.stats() == {"limit": 1, "active": 1, "waiting": 1}

    release_first.set()
    first_future.result(timeout=2)
    second_future.result(timeout=2)

    assert order == ["first", "second"]


def test_process_one_saves_failure_without_raising(monkeypatch):
    saved = []
    monkeypatch.setattr(main.task_service, "set_problem_state", lambda *args: None)
    monkeypatch.setattr(main.task_service, "save_problem_success", lambda *args: None)
    monkeypatch.setattr(
        main.task_service,
        "save_problem_failure",
        lambda *args, **kwargs: saved.append((args, kwargs)),
    )
    monkeypatch.setattr(
        pipeline,
        "process_single_problem",
        lambda *_args, **_kwargs: {
            "status": "failed",
            "problem_text": "题目",
            "error": {
                "stage": "solving",
                "code": "llm_request_failed",
                "message": "生成失败",
                "retryable": True,
            },
        },
    )

    state = main._process_one("task-1", 0, "problem.png", "数学")

    assert state == "FAILED"
    assert len(saved) == 1
    assert saved[0][0][2]["stage"] == "solving"


def test_public_error_never_exposes_internal_detail():
    public = main._public_error(
        {
            "stage": "solving",
            "code": "llm_request_failed",
            "message": "生成失败",
            "retryable": True,
            "detail": "secret diagnostic content",
        }
    )

    assert public == {
        "stage": "solving",
        "code": "llm_request_failed",
        "message": "生成失败",
        "retryable": True,
    }


def test_batch_isolates_failed_problem(tmp_path, monkeypatch):
    monkeypatch.setattr(main.task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    main.task_service.create_task(
        "task-1",
        ["success.png", "failed.png"],
        subject="数学",
        title="测试",
    )

    def process(image_path, **_kwargs):
        if image_path == "success.png":
            return {
                "status": "success",
                "problem_text": "成功题目",
                "answer": "A",
                "analysis": "方法",
                "solution": "详解",
            }
        return {
            "status": "failed",
            "problem_text": "失败题目",
            "error": {
                "stage": "solving",
                "code": "llm_request_failed",
                "message": "生成失败",
                "retryable": True,
            },
        }

    monkeypatch.setattr(pipeline, "process_single_problem", process)

    main._process_batch("task-1", ["success.png", "failed.png"], "数学", "测试")
    task = main.task_service.get_task("task-1")

    assert task["state"] == "REVIEW"
    assert [problem["state"] for problem in task["problems"]] == ["SUCCESS", "FAILED"]
    assert main.task_service.all_problems_success("task-1") is False


def test_batch_finish_preserves_a_queued_regeneration(tmp_path, monkeypatch):
    monkeypatch.setattr(main.task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    main.task_service.create_task("task-1", ["one.png"], subject="数学", title="测试")
    main.task_service.queue_problem_attempt("task-1", 0, kind="resolve")

    main._finish_batch("task-1", time.time())
    task = main.task_service.get_task("task-1")

    assert task["state"] == "PROCESSING"
    assert task["problems"][0]["state"] == "PENDING"


def test_compare_results_identifies_same_and_changed_sections():
    old = {"answer": "A", "analysis": "方法", "solution": "旧详解"}

    same_status, same_sections = main._compare_results(old, old.copy())
    changed_status, changed_sections = main._compare_results(
        old,
        {"answer": "A", "analysis": "新方法", "solution": "新详解"},
    )

    assert same_status == "same"
    assert same_sections == []
    assert changed_status == "changed"
    assert changed_sections == ["analysis", "solution"]


def test_compare_results_treats_equivalent_math_answers_as_unchanged():
    status, sections = main._compare_results(
        {"answer": "1/2", "analysis": "方法", "solution": "详解"},
        {"answer": r"$\frac{1}{2}$", "analysis": "新方法", "solution": "详解"},
    )

    assert status == "changed"
    assert sections == ["analysis"]


def test_status_exposes_attempt_progress_and_comparison(tmp_path, monkeypatch):
    monkeypatch.setattr(main.task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    main.task_service.create_task(
        "task-1",
        ["one.png"],
        subject="数学",
        title="测试",
    )
    main.task_service.start_problem_attempt("task-1", 0, kind="regenerate")
    main.task_service.update_problem_progress("task-1", 0, "solving", "正在生成解析")
    main.task_service.save_problem_success(
        "task-1",
        0,
        {
            "answer": "B",
            "analysis": "新分析",
            "solution": "新详解",
            "problem_text": "题目",
            "cached": False,
        },
        elapsed=1.2,
        comparison="changed",
        changed_sections=["answer", "analysis", "solution"],
    )
    main.task_service.refresh_task_processing_state("task-1")

    status = asyncio.run(main.task_status("task-1"))
    problem = status["problems"][0]

    assert status["state"] == "REVIEW"
    assert problem["stage_message"] == "重新生成成功，解析已更新"
    assert problem["attempt_kind"] == "regenerate"
    assert problem["elapsed"] == 1.2
    assert problem["completed_at"]
    assert problem["from_cache"] is False
    assert problem["comparison"] == "changed"
    assert problem["changed_sections"] == ["answer", "analysis", "solution"]


def test_regeneration_start_preserves_existing_pdf_until_success(tmp_path, monkeypatch):
    monkeypatch.setattr(main.task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    main.task_service.create_task("task-1", ["one.png"], subject="数学", title="测试")
    main.task_service.save_problem_success(
        "task-1",
        0,
        {"answer": "A", "analysis": "旧分析", "solution": "旧详解", "problem_text": "题目"},
    )
    main.task_service.update_task(
        "task-1",
        state="SUCCESS",
        status="PDF 已生成",
        pdf_path="old.pdf",
    )
    submitted = []
    monkeypatch.setattr(main._problem_executor, "submit", lambda *args: submitted.append(args))

    response = asyncio.run(
        main.regenerate_problem(
            "task-1",
            0,
            main.RegenerateRequest(mode="resolve", correction_note="重新验算"),
        )
    )
    task = main.task_service.get_task("task-1")

    assert response["mode"] == "resolve"
    assert task["pdf_path"] == "old.pdf"
    assert task["problems"][0]["state"] == "PENDING"
    assert task["problems"][0]["stage_message"] == "等待处理名额"
    assert task["problems"][0]["attempt_kind"] == "resolve"
    assert submitted[0][3:] == ("resolve", "", "重新验算")


def test_successful_correction_invalidates_existing_pdf(tmp_path, monkeypatch):
    monkeypatch.setattr(main.task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    main.task_service.create_task("task-1", ["one.png"], subject="数学", title="测试")
    main.task_service.save_problem_success(
        "task-1",
        0,
        {"answer": "A", "analysis": "旧分析", "solution": "旧详解", "problem_text": "题目"},
    )
    main.task_service.update_task("task-1", state="SUCCESS", status="完成", pdf_path="old.pdf")
    monkeypatch.setattr(
        pipeline,
        "process_single_problem",
        lambda *_args, **_kwargs: {
            "status": "success",
            "answer": "B",
            "analysis": "新分析",
            "solution": "新详解",
            "problem_text": "题目",
            "cached": False,
        },
    )

    state = main._process_one(
        "task-1",
        0,
        "one.png",
        "数学",
        bypass_cache=True,
        attempt_kind="resolve",
    )

    assert state == "SUCCESS"
    assert main.task_service.get_task("task-1")["pdf_path"] == ""


def test_regeneration_rejects_modes_without_required_existing_content(tmp_path, monkeypatch):
    monkeypatch.setattr(main.task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    main.task_service.create_task("task-1", ["one.png"], subject="数学", title="测试")
    main.task_service.update_task("task-1", state="REVIEW", status="等待修正")

    with pytest.raises(HTTPException, match="只能重新识题"):
        asyncio.run(
            main.regenerate_problem(
                "task-1",
                0,
                main.RegenerateRequest(mode="resolve"),
            )
        )

    with pytest.raises(HTTPException, match="只能重新识题"):
        asyncio.run(
            main.regenerate_problem(
                "task-1",
                0,
                main.RegenerateRequest(mode="specified_answer", specified_answer="A"),
            )
        )
