"""LiteLLM is imported here (about 12 seconds), but no real LLM is ever called."""

from typing import Any

import httpx
import litellm
import pytest
from pydantic import SecretStr

from jobfinder.llm.client import LiteLLMClient, LLMJobError, LLMSetupError, LLMTemporaryError

MODEL = "gemini/gemini-3.5-flash-lite"


def fake_completion(monkeypatch: pytest.MonkeyPatch, *outcomes: Any) -> list[dict[str, Any]]:
    """Each call takes the next outcome (the last one repeats); exceptions are raised."""
    calls: list[dict[str, Any]] = []

    def completion(**kwargs: Any) -> Any:
        calls.append(kwargs)
        outcome = outcomes[min(len(calls), len(outcomes)) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return litellm.ModelResponse(
            choices=[{"message": {"role": "assistant", "content": outcome}}]
        )

    monkeypatch.setattr(litellm, "completion", completion)
    return calls


def client(sleeps: list[float] | None = None) -> LiteLLMClient:
    pauses = sleeps if sleeps is not None else []
    return LiteLLMClient(MODEL, SecretStr("test-key"), sleep=pauses.append)


def test_sends_messages_key_and_json_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_completion(monkeypatch, '{"score": 1}')
    reply = LiteLLMClient(MODEL, SecretStr("test-key")).complete("system text", "user text")
    assert reply == '{"score": 1}'
    [call] = calls
    assert call["model"] == MODEL
    assert call["messages"] == [
        {"role": "system", "content": "system text"},
        {"role": "user", "content": "user text"},
    ]
    assert call["api_key"] == "test-key"
    assert call["response_format"] == {"type": "json_object"}
    assert "num_retries" not in call  # needs an extra package; we retry ourselves


def test_no_key_is_sent_when_none_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_completion(monkeypatch, "{}")
    LiteLLMClient("ollama/llama3", None).complete("s", "u")
    assert "api_key" not in calls[0]


def test_empty_reply_becomes_empty_text(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_completion(monkeypatch, None)
    assert LiteLLMClient(MODEL, None).complete("s", "u") == ""


def api_error(kind: type[Exception], **extra: Any) -> Exception:
    response = httpx.Response(400, request=httpx.Request("POST", "https://llm.test"))
    options: dict[str, Any] = {"message": "boom", "llm_provider": "gemini", "model": MODEL}
    if kind not in (litellm.Timeout, litellm.APIConnectionError, litellm.APIError):
        options["response"] = response
    if kind is litellm.APIError:
        options["status_code"] = 500
    return kind(**(options | extra))


@pytest.mark.parametrize(
    ("kind", "expected", "message"),
    [
        (litellm.AuthenticationError, LLMSetupError, "Check LLM_API_KEY"),
        (litellm.PermissionDeniedError, LLMSetupError, "Check LLM_API_KEY"),
        (litellm.NotFoundError, LLMSetupError, "was not found"),
        (litellm.BadRequestError, LLMSetupError, "refused the request"),
        (litellm.ContextWindowExceededError, LLMJobError, "ContextWindowExceeded"),
        (litellm.ContentPolicyViolationError, LLMJobError, "ContentPolicyViolation"),
        (litellm.RateLimitError, LLMTemporaryError, "RateLimitError"),
        (litellm.APIConnectionError, LLMTemporaryError, "APIConnectionError"),
        (litellm.Timeout, LLMTemporaryError, "Timeout"),
        (litellm.ServiceUnavailableError, LLMTemporaryError, "ServiceUnavailable"),
        (litellm.InternalServerError, LLMTemporaryError, "InternalServerError"),
        (litellm.APIError, LLMTemporaryError, "APIError"),
    ],
)
def test_errors_are_sorted_into_three_kinds(
    monkeypatch: pytest.MonkeyPatch, kind: type[Exception], expected: type[Exception], message: str
) -> None:
    fake_completion(monkeypatch, api_error(kind))
    with pytest.raises(expected, match=message):
        client().complete("s", "u")


def test_key_never_appears_in_error_messages(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_completion(monkeypatch, api_error(litellm.AuthenticationError))
    with pytest.raises(LLMSetupError) as caught:
        LiteLLMClient(MODEL, SecretStr("secret-123")).complete("s", "u")
    assert "secret-123" not in str(caught.value)


def test_temporary_problem_is_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_completion(monkeypatch, api_error(litellm.RateLimitError), '{"score": 1}')
    sleeps: list[float] = []
    assert client(sleeps).complete("s", "u") == '{"score": 1}'
    assert (len(calls), sleeps) == (2, [2.0])


def test_temporary_problem_gives_up_after_three_tries(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = fake_completion(monkeypatch, api_error(litellm.ServiceUnavailableError))
    sleeps: list[float] = []
    with pytest.raises(LLMTemporaryError):
        client(sleeps).complete("s", "u")
    assert (len(calls), sleeps) == (3, [2.0, 4.0])


@pytest.mark.parametrize("kind", [litellm.AuthenticationError, litellm.ContextWindowExceededError])
def test_permanent_problems_are_not_retried(
    monkeypatch: pytest.MonkeyPatch, kind: type[Exception]
) -> None:
    calls = fake_completion(monkeypatch, api_error(kind))
    with pytest.raises((LLMSetupError, LLMJobError)):
        client().complete("s", "u")
    assert len(calls) == 1


def test_unexpected_error_becomes_temporary(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_completion(monkeypatch, Exception("tenacity import failed"))
    with pytest.raises(LLMTemporaryError, match="unexpected Exception"):
        client().complete("s", "u")
