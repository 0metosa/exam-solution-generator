from types import SimpleNamespace

from backend.app.services import llm_service


VALID_SOLUTION = """【答案】
A

【分析】
利用定义判断。

【详解】
由题意得 A。
"""


class _FakeCompletions:
    def __init__(self, calls, content=VALID_SOLUTION, responses=None):
        self.calls = calls
        self.content = content
        self.responses = list(responses or [])

    def create(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses.pop(0) if self.responses else {"content": self.content}
        message = SimpleNamespace(
            content=response.get("content"),
            reasoning_content=response.get("reasoning_content", ""),
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _fake_client(calls, content=VALID_SOLUTION, responses=None):
    completions = _FakeCompletions(calls, content, responses)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions))


def test_normal_problem_explicitly_disables_thinking(monkeypatch):
    calls = []
    monkeypatch.setattr(llm_service, "get_llm_client", lambda: _fake_client(calls))

    llm_service.solve_problem("题目", subject="数学", use_reasoner=False)

    assert calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}
    assert "reasoning_effort" not in calls[0]
    assert calls[0]["max_tokens"] == 4096


def test_complex_problem_enables_high_thinking(monkeypatch):
    calls = []
    monkeypatch.setattr(llm_service, "get_llm_client", lambda: _fake_client(calls))

    llm_service.solve_problem("复杂题目", subject="数学", use_reasoner=True)

    assert calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}
    assert calls[0]["reasoning_effort"] == "high"
    assert calls[0]["max_tokens"] == 16384


def test_format_repair_always_disables_thinking(monkeypatch):
    calls = []
    monkeypatch.setattr(llm_service, "get_llm_client", lambda: _fake_client(calls))

    llm_service.repair_solution_format(
        problem_text="题目",
        invalid_output="格式错误",
        subject="数学",
        use_reasoner=True,
    )

    assert calls[0]["extra_body"] == {"thinking": {"type": "disabled"}}
    assert "reasoning_effort" not in calls[0]


def test_empty_complex_answer_is_finalized_from_reasoning(monkeypatch):
    calls = []
    responses = [
        {"content": "", "reasoning_content": "已经完成关键推导，答案为 A。"},
        {"content": VALID_SOLUTION},
    ]
    monkeypatch.setattr(
        llm_service,
        "get_llm_client",
        lambda: _fake_client(calls, responses=responses),
    )

    result = llm_service.solve_problem("复杂题目", subject="数学", use_reasoner=True)

    assert result == VALID_SOLUTION.strip()
    assert len(calls) == 2
    assert calls[0]["extra_body"] == {"thinking": {"type": "enabled"}}
    assert calls[1]["extra_body"] == {"thinking": {"type": "disabled"}}
    assert calls[1]["max_tokens"] == 4096


def test_spatial_section_problem_is_classified_as_hard():
    problem = "在正方体中，过两条棱的中点作截面多边形，判断下列说法。"

    assert llm_service.is_hard_problem(problem, "数学") is True
