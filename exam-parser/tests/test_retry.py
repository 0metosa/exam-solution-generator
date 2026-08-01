import pytest

from backend.app.services.reliability import RetryPolicy, retry_call


def test_retry_call_retries_transient_failures(monkeypatch):
    attempts = []
    monkeypatch.setattr("backend.app.services.reliability.time.sleep", lambda _: None)

    def operation():
        attempts.append(1)
        if len(attempts) < 3:
            raise TimeoutError("temporary timeout")
        return "ok"

    result = retry_call(
        operation,
        policy=RetryPolicy(max_retries=2, base_delay_seconds=0.01),
        is_retryable=lambda exc: isinstance(exc, TimeoutError),
    )

    assert result == "ok"
    assert len(attempts) == 3


def test_retry_call_does_not_retry_permanent_failures(monkeypatch):
    attempts = []
    monkeypatch.setattr("backend.app.services.reliability.time.sleep", lambda _: None)

    def operation():
        attempts.append(1)
        raise ValueError("invalid configuration")

    with pytest.raises(ValueError):
        retry_call(
            operation,
            policy=RetryPolicy(max_retries=2),
            is_retryable=lambda exc: isinstance(exc, TimeoutError),
        )

    assert len(attempts) == 1
