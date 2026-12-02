"""Tests for llm.py. The Gemini SDK client is replaced by a fake, so no network calls
are made and no API key is needed. Responses and errors use the SDK's real types."""
import httpx
import pytest
from google.genai import errors, types

import llm
from llm import (
    ChatMessage,
    GeminiClient,
    LLMBlockedError,
    LLMConfigError,
    LLMEmptyResponseError,
    LLMError,
    LLMRateLimitError,
    LLMUnavailableError,
    client_from_env,
    validate_messages,
)

SYSTEM = "You are a study assistant."
ONE_TURN = [ChatMessage("user", "Make me a plan for this week.")]


def make_response(text="## Assessment\nLooks good.", finish="STOP", block_reason=None,
                  prompt_tokens=120, output_tokens=40, thinking_tokens=15):
    candidates = []
    if text is not None or finish is not None:
        parts = [types.Part(text=text)] if text is not None else []
        candidates.append(types.Candidate(
            content=types.Content(role="model", parts=parts),
            finish_reason=getattr(types.FinishReason, finish) if finish else None,
        ))
    return types.GenerateContentResponse(
        candidates=candidates,
        prompt_feedback=(types.GenerateContentResponsePromptFeedback(
            block_reason=getattr(types.BlockedReason, block_reason))
            if block_reason else None),
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=prompt_tokens,
            candidates_token_count=output_tokens,
            thoughts_token_count=thinking_tokens,
        ),
        model_version="gemini-test-001",
    )


class FakeModels:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeGenaiClient:
    def __init__(self, result):
        self.models = FakeModels(result)


def make_llm(result=None, **kwargs):
    fake = FakeGenaiClient(make_response() if result is None else result)
    return GeminiClient(api_key="", model="gemini-test", client=fake, **kwargs), fake


# --- request building --------------------------------------------------------

def test_sends_system_prompt_model_and_settings():
    client, fake = make_llm(temperature=0.2, max_output_tokens=1000)
    client.generate(SYSTEM, ONE_TURN)
    call = fake.models.calls[0]
    assert call["model"] == "gemini-test"
    assert call["config"].system_instruction == SYSTEM
    assert call["config"].temperature == 0.2
    assert call["config"].max_output_tokens == 1000


def test_history_roles_are_mapped_to_gemini_names_in_order():
    client, fake = make_llm()
    history = [
        ChatMessage("user", "plan my week"),
        ChatMessage("assistant", "## Weekly Schedule ..."),
        ChatMessage("user", "make Tuesday shorter"),
    ]
    client.generate(SYSTEM, history)
    contents = fake.models.calls[0]["contents"]
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert [c.parts[0].text for c in contents] == [m.content for m in history]


# --- reading the response ----------------------------------------------------

def test_returns_text_usage_and_model_version():
    client, _ = make_llm()
    result = client.generate(SYSTEM, ONE_TURN)
    assert result.text == "## Assessment\nLooks good."
    assert result.model == "gemini-test-001"
    assert result.finish_reason == "STOP"
    assert (result.input_tokens, result.output_tokens, result.thinking_tokens) == (120, 40, 15)
    assert result.truncated is False


def test_hidden_thought_parts_are_not_returned_as_text():
    response = make_response()
    response.candidates[0].content.parts = [
        types.Part(text="secret reasoning", thought=True),
        types.Part(text="Final answer."),
    ]
    client, _ = make_llm(response)
    assert client.generate(SYSTEM, ONE_TURN).text == "Final answer."


def test_max_tokens_reply_is_returned_but_marked_truncated():
    client, _ = make_llm(make_response(text="Partial sched", finish="MAX_TOKENS"))
    result = client.generate(SYSTEM, ONE_TURN)
    assert result.text == "Partial sched"
    assert result.truncated is True


@pytest.mark.parametrize("finish", ["SAFETY", "RECITATION", "PROHIBITED_CONTENT"])
def test_blocked_reply_raises_blocked(finish):
    client, _ = make_llm(make_response(text=None, finish=finish))
    with pytest.raises(LLMBlockedError):
        client.generate(SYSTEM, ONE_TURN)


def test_blocked_prompt_raises_blocked():
    client, _ = make_llm(make_response(text=None, finish=None, block_reason="SAFETY"))
    with pytest.raises(LLMBlockedError) as e:
        client.generate(SYSTEM, ONE_TURN)
    assert e.value.status_code == 422


@pytest.mark.parametrize("text", [None, "", "   \n"])
def test_empty_reply_raises(text):
    client, _ = make_llm(make_response(text=text))
    with pytest.raises(LLMEmptyResponseError):
        client.generate(SYSTEM, ONE_TURN)


# --- error translation -------------------------------------------------------

def api_error(cls, code, status="ERROR"):
    return cls(code, {"error": {"code": code, "message": "boom", "status": status}})


@pytest.mark.parametrize(
    "exc, expected, http_status",
    [
        (api_error(errors.ClientError, 429, "RESOURCE_EXHAUSTED"), LLMRateLimitError, 429),
        (api_error(errors.ClientError, 401, "UNAUTHENTICATED"), LLMConfigError, 500),
        (api_error(errors.ClientError, 403, "PERMISSION_DENIED"), LLMConfigError, 500),
        (api_error(errors.ClientError, 404, "NOT_FOUND"), LLMConfigError, 500),
        (api_error(errors.ClientError, 400, "INVALID_ARGUMENT"), LLMError, 502),
        (api_error(errors.ServerError, 503, "UNAVAILABLE"), LLMUnavailableError, 503),
        (httpx.ReadTimeout("slow"), LLMUnavailableError, 503),
        (httpx.ConnectError("offline"), LLMUnavailableError, 503),
    ],
)
def test_sdk_errors_become_llm_errors(exc, expected, http_status):
    client, _ = make_llm(exc)
    with pytest.raises(expected) as e:
        client.generate(SYSTEM, ONE_TURN)
    assert type(e.value) is expected
    assert e.value.status_code == http_status
    assert e.value.__cause__ is exc  # original error kept for logs


def test_invalid_key_reported_as_400_is_a_config_error():
    # What the live API actually returns for a bad key.
    exc = errors.ClientError(400, {"error": {
        "code": 400, "status": "INVALID_ARGUMENT",
        "message": "API key not valid. Please pass a valid API key."}})
    client, _ = make_llm(exc)
    with pytest.raises(LLMConfigError):
        client.generate(SYSTEM, ONE_TURN)


def test_404_message_points_at_model_setting():
    client, _ = make_llm(api_error(errors.ClientError, 404, "NOT_FOUND"))
    with pytest.raises(LLMConfigError, match="GEMINI_MODEL"):
        client.generate(SYSTEM, ONE_TURN)


def test_unrelated_bugs_are_not_hidden():
    client, _ = make_llm(KeyError("a bug in our code"))
    with pytest.raises(KeyError):
        client.generate(SYSTEM, ONE_TURN)


# --- input validation --------------------------------------------------------

@pytest.mark.parametrize(
    "messages, match",
    [
        ([], "empty"),
        ([ChatMessage("user", "hi"), ChatMessage("assistant", "hello")], "last message"),
        ([ChatMessage("assistant", "hello"), ChatMessage("user", "hi")], "first message"),
        ([ChatMessage("user", "a"), ChatMessage("user", "b")], "alternate"),
        ([ChatMessage("user", "  ")], "content"),
    ],
)
def test_invalid_histories_are_rejected(messages, match):
    with pytest.raises(ValueError, match=match):
        validate_messages(messages)


def test_empty_system_prompt_is_rejected():
    client, fake = make_llm()
    with pytest.raises(ValueError):
        client.generate("  ", ONE_TURN)
    assert fake.models.calls == []  # nothing was sent


# --- configuration -----------------------------------------------------------

def test_missing_key_or_model_is_a_config_error(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(LLMConfigError, match="GEMINI_API_KEY"):
        client_from_env()

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "  ")
    with pytest.raises(LLMConfigError, match="GEMINI_MODEL"):
        client_from_env()


def test_env_settings_are_applied(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("LLM_TEMPERATURE", "0.9")
    monkeypatch.setenv("LLM_MAX_OUTPUT_TOKENS", "2048")
    client = client_from_env()  # builds a real SDK client, but makes no request
    assert (client.model, client.temperature, client.max_output_tokens) == ("gemini-test", 0.9, 2048)


def test_bad_number_in_env_is_a_config_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("LLM_TEMPERATURE", "warm")
    with pytest.raises(LLMConfigError, match="LLM_TEMPERATURE"):
        client_from_env()


def test_get_llm_is_lazy_and_cached(monkeypatch):
    llm.get_llm.cache_clear()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    try:
        assert llm.get_llm() is llm.get_llm()
    finally:
        llm.get_llm.cache_clear()

# --- truncation retry ----------------------------------------------------------

class SequenceModels:
    """Returns the given responses in order, recording each call's token limit."""

    def __init__(self, *responses):
        self.responses, self.limits = list(responses), []

    def generate_content(self, *, model, contents, config):
        self.limits.append(config.max_output_tokens)
        return self.responses.pop(0)


def sequence_llm(*responses, max_output_tokens=4096):
    fake = FakeGenaiClient(None)
    fake.models = SequenceModels(*responses)
    return GeminiClient(api_key="", model="gemini-test", client=fake,
                        max_output_tokens=max_output_tokens), fake.models


def test_cut_off_reply_is_retried_once_with_double_the_limit():
    client, models = sequence_llm(make_response(text="Half a sched", finish="MAX_TOKENS"),
                                  make_response(text="The whole schedule."))
    result = client.generate(SYSTEM, ONE_TURN)
    assert models.limits == [4096, 8192]
    assert (result.text, result.truncated, result.retried) == ("The whole schedule.", False, True)


def test_still_cut_off_after_the_retry_is_returned_marked_truncated():
    client, models = sequence_llm(make_response(text="Half", finish="MAX_TOKENS"),
                                  make_response(text="Still half", finish="MAX_TOKENS"))
    result = client.generate(SYSTEM, ONE_TURN)
    assert len(models.limits) == 2  # only one retry
    assert (result.text, result.truncated, result.retried) == ("Still half", True, True)


def test_complete_reply_is_not_retried():
    client, models = sequence_llm(make_response())
    result = client.generate(SYSTEM, ONE_TURN)
    assert models.limits == [4096] and result.retried is False


def test_retry_never_exceeds_the_ceiling():
    client, models = sequence_llm(make_response(text="Half", finish="MAX_TOKENS"), make_response(),
                                  max_output_tokens=40000)
    client.generate(SYSTEM, ONE_TURN)
    assert models.limits == [40000, llm.MAX_OUTPUT_TOKENS_CEILING]


def test_no_retry_when_already_at_the_ceiling():
    client, models = sequence_llm(make_response(text="Half", finish="MAX_TOKENS"),
                                  max_output_tokens=llm.MAX_OUTPUT_TOKENS_CEILING)
    assert client.generate(SYSTEM, ONE_TURN).truncated is True
    assert len(models.limits) == 1


def test_default_limit_leaves_room_for_thinking(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    monkeypatch.delenv("LLM_MAX_OUTPUT_TOKENS", raising=False)
    assert client_from_env().max_output_tokens == 8192
