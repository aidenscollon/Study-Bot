"""LangChain-compatible Gemini wrappers, as in the class VectorDB/RAG notebook.

    GeminiEmbeddings  -> langchain_core Embeddings   (used by the Chroma vector store)
    GeminiChat        -> langchain_core BaseChatModel (used by the LCEL router chain)

Both use the same `google-genai` SDK as the rest of the backend. GeminiChat does not call
the SDK itself: it hands the messages to llm.GeminiClient, so retries, timeouts and error
translation (LLMError subclasses) work exactly as they do for the main chat call.

Differences from the notebook versions, and why:
  - System messages become Gemini's real `system_instruction` and the turns keep their
    roles, instead of being pasted into one "System: ... User: ..." string.
  - Embeddings are sent in batches (the API caps how many texts one request may hold)
    and tagged with a task type (RETRIEVAL_DOCUMENT for chunks, RETRIEVAL_QUERY for the
    question), which Google recommends for retrieval quality.
  - Clients are created lazily, on first use, so importing this module or building the
    app never needs an API key.

Configuration (.env):
    GEMINI_API_KEY      required (shared with llm.py)
    EMBEDDING_MODEL     optional, default "gemini-embedding-001" (the notebook's model)
"""
from __future__ import annotations

import os
from typing import Any, List, Optional

from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from llm import (
    DEFAULT_TIMEOUT_SECONDS,
    RETRY_ATTEMPTS,
    RETRY_STATUS_CODES,
    ChatMessage,
    GeminiClient,
    LLMConfigError,
    LLMEmptyResponseError,
    _translate_error,
)

DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
EMBED_BATCH_SIZE = 100  # texts per embed_content request


class GeminiEmbeddings(Embeddings):
    def __init__(self, model: str | None = None, api_key: str | None = None,
                 client: Any = None) -> None:
        self.model = model or os.getenv("EMBEDDING_MODEL", "").strip() or DEFAULT_EMBEDDING_MODEL
        self._api_key = api_key
        self._client = client  # inject a fake in tests

    def _get_client(self) -> Any:
        if self._client is None:
            api_key = self._api_key or os.getenv("GEMINI_API_KEY", "").strip()
            if not api_key:
                raise LLMConfigError("GEMINI_API_KEY is not set")
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=int(DEFAULT_TIMEOUT_SECONDS * 1000),
                    retry_options=types.HttpRetryOptions(
                        attempts=RETRY_ATTEMPTS, http_status_codes=RETRY_STATUS_CODES),
                ),
            )
        return self._client

    def _embed(self, texts: List[str], task_type: str) -> List[List[float]]:
        from google.genai import types

        client = self._get_client()
        vectors: List[List[float]] = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = texts[start:start + EMBED_BATCH_SIZE]
            try:
                result = client.models.embed_content(
                    model=self.model,
                    contents=batch,
                    config=types.EmbedContentConfig(task_type=task_type),
                )
            except Exception as exc:
                raise _translate_error(exc) from exc
            embeddings = result.embeddings or []
            if len(embeddings) != len(batch):
                raise LLMEmptyResponseError(
                    f"Expected {len(batch)} embeddings, got {len(embeddings)}")
            vectors.extend(list(e.values) for e in embeddings)
        return vectors

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT") if texts else []

    def embed_query(self, text: str) -> List[float]:
        return self._embed([text], "RETRIEVAL_QUERY")[0]


class GeminiChat(BaseChatModel):
    """Chat model for LCEL chains: `prompt | GeminiChat(...) | StrOutputParser()`."""

    model: str
    temperature: float = 0.0
    max_output_tokens: int = 1024
    api_key: Optional[str] = None

    _client: Any = PrivateAttr(default=None)

    @property
    def _llm_type(self) -> str:
        return "gemini-chat"

    def _get_client(self) -> GeminiClient:
        if self._client is None:
            self._client = GeminiClient(
                api_key=self.api_key or os.getenv("GEMINI_API_KEY", "").strip(),
                model=self.model,
                temperature=self.temperature,
                max_output_tokens=self.max_output_tokens,
            )
        return self._client

    def _generate(self, messages: List[BaseMessage], stop: Optional[List[str]] = None,
                  run_manager: Optional[Any] = None, **kwargs: Any) -> ChatResult:
        system_parts: list[str] = []
        turns: list[ChatMessage] = []
        for m in messages:
            text = m.content if isinstance(m.content, str) else str(m.content)
            if isinstance(m, SystemMessage):
                system_parts.append(text)
            elif isinstance(m, AIMessage):
                turns.append(ChatMessage("assistant", text))
            elif isinstance(m, HumanMessage):
                turns.append(ChatMessage("user", text))
            else:
                raise ValueError(f"Unsupported message type: {type(m).__name__}")

        result = self._get_client().generate(
            "\n\n".join(system_parts) or "You are a helpful assistant.", turns)
        message = AIMessage(content=result.text, response_metadata={
            "model": result.model, "finish_reason": result.finish_reason})
        return ChatResult(generations=[ChatGeneration(message=message)])
