from backend.app.services import task_service


def test_task_and_problem_states_survive_reopen(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.db"
    monkeypatch.setattr(task_service, "DB_PATH", str(db_path))

    task_service.create_task(
        "task-1",
        ["one.png", "two.png"],
        subject="数学",
        title="测试",
    )
    task_service.set_problem_state("task-1", 0, "PROCESSING")
    task_service.save_problem_success(
        "task-1",
        1,
        {"answer": "A", "analysis": "方法", "solution": "详解", "problem_text": "题目"},
    )

    loaded = task_service.get_task("task-1")

    assert loaded["state"] == "PENDING"
    assert loaded["problems"][0]["state"] == "PROCESSING"
    assert loaded["problems"][1]["state"] == "SUCCESS"


def test_recovery_marks_processing_items_interrupted(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.db"
    monkeypatch.setattr(task_service, "DB_PATH", str(db_path))
    task_service.create_task("task-1", ["one.png", "two.png"], subject="数学", title="测试")
    task_service.set_problem_state("task-1", 0, "PROCESSING")
    task_service.update_task("task-1", state="PROCESSING", status="处理中")

    task_service.recover_interrupted_tasks()
    loaded = task_service.get_task("task-1")

    assert loaded["state"] == "REVIEW"
    assert loaded["problems"][0]["state"] == "INTERRUPTED"
    assert loaded["problems"][1]["state"] == "INTERRUPTED"


def test_regeneration_failure_preserves_previous_result(tmp_path, monkeypatch):
    monkeypatch.setattr(task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    task_service.create_task("task-1", ["one.png"], subject="数学", title="测试")
    task_service.save_problem_success(
        "task-1",
        0,
        {"answer": "A", "analysis": "旧分析", "solution": "旧详解", "problem_text": "题目"},
    )
    task_service.start_problem_attempt("task-1", 0)
    task_service.save_problem_failure(
        "task-1",
        0,
        {"stage": "solving", "code": "failed", "message": "失败", "retryable": True},
        preserve_existing=True,
    )

    problem = task_service.get_task("task-1")["problems"][0]
    assert problem["state"] == "FAILED"
    assert problem["answer"] == "A"
    assert problem["analysis"] == "旧分析"
    assert problem["solution"] == "旧详解"


def test_task_remains_processing_while_any_problem_is_active(tmp_path, monkeypatch):
    monkeypatch.setattr(task_service, "DB_PATH", str(tmp_path / "tasks.db"))
    task_service.create_task("task-1", ["one.png", "two.png"], subject="数学", title="测试")
    task_service.start_problem_attempt("task-1", 0)
    task_service.start_problem_attempt("task-1", 1)
    task_service.save_problem_success(
        "task-1",
        0,
        {"answer": "A", "analysis": "分析", "solution": "详解", "problem_text": "题目"},
    )

    task_service.refresh_task_processing_state("task-1")
    assert task_service.get_task("task-1")["state"] == "PROCESSING"

    task_service.save_problem_success(
        "task-1",
        1,
        {"answer": "B", "analysis": "分析", "solution": "详解", "problem_text": "题目"},
    )
    task_service.refresh_task_processing_state("task-1")
    assert task_service.get_task("task-1")["state"] == "REVIEW"
