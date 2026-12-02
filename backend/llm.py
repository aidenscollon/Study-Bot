"""LLM access layer. The only module that talks to the model provider.

Everything else in the backend calls `LLMClient.generate(...)` and gets back an
`LLMResult`. That keeps the provider swappable: today it is Google Gemini through the
`google-genai` SDK; a LangChain-backed client (or one that adds RAG context or tools)
can be added later as another class with the same `generate` method, and no route,
prompt builder or test has to change.

Configuration (read from the environment, so put it in .env):
    GEMINI_API_KEY          required. Never commit it.
    GEMINI_MODEL            required. The model id, e.g. a current Gemini Flash model.
    LLM_TEMPERATURE         optional, default 0.4 (consistent schedules, a little variety).
    LLM_MAX_OUTPUT_TOKENS   optional, default 8192. Includes the model's hidden reasoning
                            ("thinking") tokens on models that think, so keep it generous:
                            you pay for tokens used, not for the limit. A reply that hits the
                            limit is retried once with double the limit (see generate).
    LLM_TIMEOUT_SECONDS     optional, default 60.

Usage in a FastAPI route:
    def route(..., llm: LLMClient = Depends(get_llm)):
        result = llm.generate(system_prompt, history + [ChatMessage("user", user_prompt)])
Tests replace `get_llm` with a fake via `api.dependency_overrides`, so they never call the API.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any, Literal, Protocol, Sequence

Role = Literal["user", "assistant"]

DEFAULT_TEMPERATURE = 0.4
DEFAULT_MAX_OUTPUT_TOKENS = 8192
# A cut-off reply is retried once with double the limit, but never above this.
MAX_OUTPUT_TOKENS_CEILING = 65536
DEFAULT_TIMEOUT_SECONDS = 60
RETRY_ATTEMPTS = 3
# Rate limits and temporary server trouble are worth retrying; a bad request is not.
RETRY_STATUS_CODES = [429, 500, 502, 503, 504]


# ---------------------------------------------------------------------------
# Data passed in and out
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ChatMessage:
    """One turn of the conversation, in provider-neutral form.

    "assistant" is mapped to whatever the provider calls it (Gemini calls it "model").
    """
    role: Role
    content: str


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    finish_reason: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    thinking_tokens: int | None = None
    truncated: bool = False  # True if the reply hit the output-token limit (even after the retry)
    retried: bool = False    # True if the first attempt was cut off and the call was repeated
    raw: Any = field(default=None, repr=False, compare=False)  # provider response, for debugging


# ---------------------------------------------------------------------------
# Errors. Each carries the HTTP status the API should answer with, so routes can do:
#     except LLMError as e: raise HTTPException(e.status_code, e.user_message)
# ---------------------------------------------------------------------------

class LLMError(Exception):
    status_code = 502
    user_message = "The AI service failed to respond. Please try again."


class LLMConfigError(LLMError):
    """Missing or invalid configuration (API key, model name). A server-side problem."""
    status_code = 500
    user_message = "The AI service is not configured on the server."


class LLMRateLimitError(LLMError):
    status_code = 429
    user_message = "The AI service is busy right now. Please wait a moment and try again."


class LLMUnavailableError(LLMError):
    status_code = 503
    user_message = "The AI service is temporarily unavailable. Please try again shortly."


class LLMBlockedError(LLMError):
    """The provider refused to answer (safety filter, etc.)."""
    status_code = 422
    user_message = ("The AI could not answer that request. "
                    "Try rephrasing it as a study or scheduling question.")


class LLMTruncatedError(LLMError):
    """The reply was cut off at the output-token limit, even after a retry with more room.
    Raised by chat.py so a half-finished reply is never shown or saved."""
    status_code = 502
    user_message = ("The reply was too long and got cut off. "
                    "Please try again, or ask for something shorter.")


class LLMEmptyResponseError(LLMError):
    status_code = 502
    user_message = "The AI returned an empty reply. Please try again."


# ---------------------------------------------------------------------------
# The interface every client implements
# ---------------------------------------------------------------------------

class LLMClient(Protocol):
    def generate(self, system_prompt: str, messages: Sequence[ChatMessage]) -> LLMResult:
        """Send the system prompt plus the conversation; return the assistant's reply.

        `messages` must be non-empty, alternate user/assistant, and end with a user turn.
        """
        ...


def validate_messages(messages: Sequence[ChatMessage]) -> None:
    """Fail early, with a clear message, on a history the provider would reject or misread."""
    if not messages:
        raise ValueError("messages cannot be empty")
    if messages[-1].role != "user":
        raise ValueError("the last message must be from the user")
    if messages[0].role != "user":
        raise ValueError("the first message must be from the user")
    for prev, cur in zip(messages, messages[1:]):
        if prev.role == cur.role:
            raise ValueError("messages must alternate between user and assistant")
    for m in messages:
        if m.role not in ("user", "assistant"):
            raise ValueError(f"unknown role: {m.role!r}")
        if not m.content.strip():
            raise ValueError("message content cannot be empty")


# ---------------------------------------------------------------------------
# Gemini implementation
# ---------------------------------------------------------------------------

# Finish reasons that mean "the provider refused", as opposed to a normal stop.
_BLOCKED_FINISH_REASONS = {
    "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR",
}


class GeminiClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        temperature: float = DEFAULT_TEMPERATURE,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        client: Any = None,  # inject a fake in tests; built from api_key otherwise
    ) -> None:
        if not model:
            raise LLMConfigError("GEMINI_MODEL is not set")
        self.model = model
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens

        if client is None:
            if not api_key:
                raise LLMConfigError("GEMINI_API_KEY is not set")
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=int(timeout_seconds * 1000),  # the SDK takes milliseconds
                    retry_options=types.HttpRetryOptions(
                        attempts=RETRY_ATTEMPTS,
                        http_status_codes=RETRY_STATUS_CODES,
                    ),
                ),
            )
        self._client = client

    # -- conversion ---------------------------------------------------------

    @staticmethod
    def to_contents(messages: Sequence[ChatMessage]) -> list[Any]:
        from google.genai import types

        return [
            types.Content(
                role="model" if m.role == "assistant" else "user",
                parts=[types.Part(text=m.content)],
            )
            for m in messages
        ]

    def build_config(self, system_prompt: str, max_output_tokens: int | None = None) -> Any:
        from google.genai import types

        return types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=self.temperature,
            max_output_tokens=max_output_tokens or self.max_output_tokens,
        )

    # -- the call -----------------------------------------------------------

    def generate(self, system_prompt: str, messages: Sequence[ChatMessage]) -> LLMResult:
        validate_messages(messages)
        if not system_prompt.strip():
            raise ValueError("system_prompt cannot be empty")

        result = self._call(system_prompt, messages, self.max_output_tokens)
        if result.truncated and self.max_output_tokens < MAX_OUTPUT_TOKENS_CEILING:
            # Cut off at the limit. On thinking models the hidden reasoning shares this
            # budget, so a long plan can use it up before the visible reply is finished.
            # Try once more with twice the room; the caller decides what to do if the
            # reply is still cut off (chat.py refuses to save it).
            bigger = min(self.max_output_tokens * 2, MAX_OUTPUT_TOKENS_CEILING)
            result = replace(self._call(system_prompt, messages, bigger), retried=True)
        return result

    def _call(self, system_prompt: str, messages: Sequence[ChatMessage],
              max_output_tokens: int) -> LLMResult:
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=self.to_contents(messages),
                config=self.build_config(system_prompt, max_output_tokens),
            )
        except Exception as exc:  # translated below; anything unknown is re-raised
            raise _translate_error(exc) from exc

        return _to_result(response, self.model)


def _translate_error(exc: Exception) -> Exception:
    """Map SDK / network exceptions onto LLMError subclasses."""
    from google.genai import errors

    if isinstance(exc, LLMError):
        return exc
    if isinstance(exc, errors.APIError):
        code = getattr(exc, "code", None)
        detail = f"Gemini API error {code}: {getattr(exc, 'message', exc)}"
        # Bad or missing key: our fault, not the user's. Gemini reports an invalid key as a
        # 400 ("API key not valid"), not a 401, so check the message too.
        if code in (401, 403) or "api key" in str(getattr(exc, "message", "")).lower():
            return LLMConfigError(detail)
        if code == 404:
            return LLMConfigError(detail + " (check GEMINI_MODEL)")
        if code == 429:
            return LLMRateLimitError(detail)
        if code is not None and code >= 500:
            return LLMUnavailableError(detail)
        return LLMError(detail)
    try:
        import httpx

        if isinstance(exc, httpx.TimeoutException):
            return LLMUnavailableError(f"Gemini request timed out: {exc}")
        if isinstance(exc, httpx.HTTPError):
            return LLMUnavailableError(f"Network error reaching Gemini: {exc}")
    except ImportError:  # pragma: no cover - httpx ships with google-genai
        pass
    return exc


def _enum_name(value: Any) -> str | None:
    if value is None:
        return None
    return getattr(value, "name", None) or str(value)


def _to_result(response: Any, model: str) -> LLMResult:
    # A prompt can be blocked before any candidate is produced.
    feedback = getattr(response, "prompt_feedback", None)
    block_reason = _enum_name(getattr(feedback, "block_reason", None))
    if block_reason and block_reason != "BLOCKED_REASON_UNSPECIFIED":
        raise LLMBlockedError(f"Prompt blocked: {block_reason}")

    candidates = getattr(response, "candidates", None) or []
    finish_reason = _enum_name(getattr(candidates[0], "finish_reason", None)) if candidates else None
    if finish_reason in _BLOCKED_FINISH_REASONS:
        raise LLMBlockedError(f"Response blocked: {finish_reason}")

    # response.text joins the text parts and skips hidden "thought" parts.
    text = (getattr(response, "text", None) or "").strip()
    if not text:
        raise LLMEmptyResponseError(f"Empty response (finish_reason={finish_reason})")

    usage = getattr(response, "usage_metadata", None)
    return LLMResult(
        text=text,
        model=getattr(response, "model_version", None) or model,
        finish_reason=finish_reason,
        input_tokens=getattr(usage, "prompt_token_count", None),
        output_tokens=getattr(usage, "candidates_token_count", None),
        thinking_tokens=getattr(usage, "thoughts_token_count", None),
        truncated=finish_reason == "MAX_TOKENS",
        raw=response,
    )


# ---------------------------------------------------------------------------
# Construction from the environment / FastAPI dependency
# ---------------------------------------------------------------------------

def _env_number(name: str, default: float, cast: type = float) -> Any:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return cast(default)
    try:
        return cast(raw)
    except ValueError:
        raise LLMConfigError(f"{name} must be a number, got {raw!r}") from None


def client_from_env() -> GeminiClient:
    return GeminiClient(
        api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        model=os.getenv("GEMINI_MODEL", "").strip(),
        temperature=_env_number("LLM_TEMPERATURE", DEFAULT_TEMPERATURE),
        max_output_tokens=_env_number("LLM_MAX_OUTPUT_TOKENS", DEFAULT_MAX_OUTPUT_TOKENS, int),
        timeout_seconds=_env_number("LLM_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS),
    )


@lru_cache(maxsize=1)
def get_llm() -> LLMClient:
    """FastAPI dependency. Built once, on first use (not at import), so the app and the
    tests start fine without an API key; only a request that needs the LLM fails."""
    return client_from_env()