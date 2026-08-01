from backend.app.services import pipeline


VALID_SOLUTION = """【答案】
A

【分析】
利用定义判断。

【详解】
由题意得结论 A。
"""


def _stub_common(monkeypatch):
    monkeypatch.setattr(pipeline, "cache_get", lambda _: None)
    monkeypatch.setattr(
        pipeline,
        "extract_text",
        lambda _: {
            "text": "题目内容",
            "markdown": "题目内容",
            "text_length": 4,
            "graph_desc": "",
            "has_formulas": False,
        },
    )
    monkeypatch.setattr(pipeline, "search_kb", lambda *_: [])
    monkeypatch.setattr(pipeline, "format_kb_reference", lambda _: "")
    monkeypatch.setattr(pipeline, "is_hard_problem", lambda *_: False)


def test_successful_problem_is_structured_and_cached(monkeypatch):
    _stub_common(monkeypatch)
    cached = []
    monkeypatch.setattr(pipeline, "solve_problem", lambda **_: VALID_SOLUTION)
    monkeypatch.setattr(pipeline, "cache_put", lambda *args: cached.append(args))

    result = pipeline.process_single_problem("problem.png", subject="数学")

    assert result["status"] == "success"
    assert result["answer"] == "A"
    assert result["analysis"] == "利用定义判断。"
    assert result["solution"] == "由题意得结论 A。"
    assert "knowledge_points" not in result
    assert len(cached) == 1


def test_invalid_output_is_repaired_once(monkeypatch):
    _stub_common(monkeypatch)
    repairs = []
    monkeypatch.setattr(pipeline, "solve_problem", lambda **_: "不符合格式")
    monkeypatch.setattr(
        pipeline,
        "repair_solution_format",
        lambda **kwargs: repairs.append(kwargs) or VALID_SOLUTION,
    )
    monkeypatch.setattr(pipeline, "cache_put", lambda *_: None)

    result = pipeline.process_single_problem("problem.png", subject="数学")

    assert result["status"] == "success"
    assert len(repairs) == 1


def test_invalid_output_after_repair_becomes_failed_and_is_not_cached(monkeypatch):
    _stub_common(monkeypatch)
    cached = []
    monkeypatch.setattr(pipeline, "solve_problem", lambda **_: "不符合格式")
    monkeypatch.setattr(pipeline, "repair_solution_format", lambda **_: "仍然不符合格式")
    monkeypatch.setattr(pipeline, "cache_put", lambda *args: cached.append(args))

    result = pipeline.process_single_problem("problem.png", subject="数学")

    assert result["status"] == "failed"
    assert result["error"]["stage"] == "validation"
    assert result["error"]["retryable"] is False
    assert cached == []


def test_extraction_failure_is_structured(monkeypatch):
    monkeypatch.setattr(pipeline, "cache_get", lambda _: None)
    monkeypatch.setattr(
        pipeline,
        "extract_text",
        lambda _: {"text": "", "markdown": "", "text_length": 0, "error": "decode failed"},
    )
    cached = []
    monkeypatch.setattr(pipeline, "cache_put", lambda *args: cached.append(args))

    result = pipeline.process_single_problem("problem.png", subject="数学")

    assert result["status"] == "failed"
    assert result["error"]["stage"] == "extraction"
    assert cached == []


def test_regeneration_bypasses_cache_and_reports_stages(monkeypatch):
    _stub_common(monkeypatch)
    stages = []

    def fail_if_cache_is_read(_path):
        raise AssertionError("regeneration must not read the result cache")

    monkeypatch.setattr(pipeline, "cache_get", fail_if_cache_is_read)
    monkeypatch.setattr(pipeline, "solve_problem", lambda **_: VALID_SOLUTION)
    monkeypatch.setattr(pipeline, "cache_put", lambda *_: None)

    result = pipeline.process_single_problem(
        "problem.png",
        subject="数学",
        bypass_cache=True,
        progress_callback=lambda stage, message: stages.append((stage, message)),
    )

    assert result["status"] == "success"
    assert result["cached"] is False
    assert [stage for stage, _ in stages] == [
        "extracting",
        "searching",
        "solving",
        "validating",
        "completed",
    ]


def test_cache_hit_reports_cached_completion(monkeypatch):
    cached_result = {
        "answer": "A",
        "analysis": "方法",
        "solution": "详解",
        "problem_text": "题目",
    }
    monkeypatch.setattr(pipeline, "cache_get", lambda _: cached_result.copy())
    stages = []

    result = pipeline.process_single_problem(
        "problem.png",
        progress_callback=lambda stage, message: stages.append((stage, message)),
    )

    assert result["cached"] is True
    assert stages == [("cached", "已从缓存载入")]


def test_resolve_reuses_problem_text_and_rejects_equivalent_answer(monkeypatch):
    _stub_common(monkeypatch)
    monkeypatch.setattr(
        pipeline,
        "extract_text",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("resolve must reuse the accepted problem text")
        ),
    )
    solve_calls = []
    monkeypatch.setattr(
        pipeline,
        "solve_problem",
        lambda **kwargs: solve_calls.append(kwargs) or VALID_SOLUTION,
    )
    cached = []
    monkeypatch.setattr(pipeline, "cache_put", lambda *args: cached.append(args))

    result = pipeline.process_single_problem(
        "problem.png",
        subject="数学",
        bypass_cache=True,
        correction_mode="resolve",
        previous_result={
            "problem_text": "已有题目",
            "answer": "A",
            "analysis": "旧分析",
            "solution": "旧详解",
        },
        correction_note="请重新验算",
    )

    assert result["status"] == "failed"
    assert result["error"]["code"] == "answer_unchanged"
    assert solve_calls[0]["use_reasoner"] is True
    assert solve_calls[0]["rejected_answer"] == "A"
    assert cached == []


def test_rewrite_preserves_answer_and_replaces_both_explanation_sections(monkeypatch):
    _stub_common(monkeypatch)
    monkeypatch.setattr(
        pipeline,
        "solve_problem",
        lambda **_: """【答案】\nB\n\n【分析】\n新分析。\n\n【详解】\n新详解。""",
    )
    monkeypatch.setattr(pipeline, "cache_put", lambda *_: None)

    result = pipeline.process_single_problem(
        "problem.png",
        subject="数学",
        bypass_cache=True,
        correction_mode="rewrite",
        previous_result={
            "problem_text": "已有题目",
            "answer": "A",
            "analysis": "旧分析",
            "solution": "旧详解",
        },
    )

    assert result["status"] == "success"
    assert result["answer"] == "A"
    assert result["analysis"] == "新分析。"
    assert result["solution"] == "新详解。"


def test_specified_answer_is_required_and_remains_authoritative(monkeypatch):
    _stub_common(monkeypatch)
    monkeypatch.setattr(pipeline, "solve_problem", lambda **_: VALID_SOLUTION)
    monkeypatch.setattr(pipeline, "cache_put", lambda *_: None)
    previous = {
        "problem_text": "已有题目",
        "answer": "A",
        "analysis": "旧分析",
        "solution": "旧详解",
    }

    missing = pipeline.process_single_problem(
        "problem.png",
        bypass_cache=True,
        correction_mode="specified_answer",
        previous_result=previous,
    )
    generated = pipeline.process_single_problem(
        "problem.png",
        bypass_cache=True,
        correction_mode="specified_answer",
        previous_result=previous,
        specified_answer="C",
    )

    assert missing["status"] == "failed"
    assert missing["error"]["code"] == "fixed_answer_required"
    assert generated["status"] == "success"
    assert generated["answer"] == "C"


def test_reidentify_passes_correction_note_to_extraction(monkeypatch):
    _stub_common(monkeypatch)
    extraction_calls = []
    monkeypatch.setattr(
        pipeline,
        "extract_text",
        lambda path, **kwargs: extraction_calls.append((path, kwargs)) or {
            "text": "题目内容",
            "markdown": "题目内容",
            "text_length": 4,
            "graph_desc": "",
            "has_formulas": False,
        },
    )
    monkeypatch.setattr(pipeline, "solve_problem", lambda **_: VALID_SOLUTION)
    monkeypatch.setattr(pipeline, "cache_put", lambda *_: None)

    result = pipeline.process_single_problem(
        "problem.png",
        bypass_cache=True,
        correction_mode="reidentify",
        previous_result={"answer": "A", "analysis": "利用定义判断。", "solution": "由题意得结论 A。"},
        correction_note="根号覆盖到最后一项",
    )

    assert result["status"] == "success"
    assert extraction_calls == [("problem.png", {"correction_note": "根号覆盖到最后一项"})]
