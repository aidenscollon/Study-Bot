"""lc_gemini.py: the LangChain wrappers around Gemini, with fake SDK clients."""
import pytest
from google.genai import errors, types
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

import lc_gemini
from lc_gemini import GeminiChat, GeminiEmbeddings
from llm import LLMConfigError, LLMEmptyResponseError, LLMRateLimitError, LLMResult


# --- embeddings ----------------------------------------------------------------

class FakeEmbedModels:
    def __init__(self, error=None, drop_one=False):
        self.calls, self.error, self.drop_one = [], error, drop_one

    def embed_content(self, *, model, contents, config):
        self.calls.append((model, list(contents), config.task_type))
        if self.error:
            raise self.error
        n = len(contents) - (1 if self.drop_one else 0)
        return types.EmbedContentResponse(
            embeddings=[types.ContentEmbedding(values=[float(len(contents[i])), 1.0]) for i in range(n)])


class FakeGenai:
    def __init__(self, **kw):
        self.models = FakeEmbedModels(**kw)


def test_documents_are_embedded_in_batches_with_document_task_type(monkeypatch):
    monkeypatch.setattr(lc_gemini, "EMBED_BATCH_SIZE", 2)
    fake = FakeGenai()
    emb = GeminiEmbeddings(model="emb-model", client=fake)
    vectors = emb.embed_documents(["a", "bb", "ccc", "dddd", "eeeee"])
    assert vectors == [[1.0, 1.0], [2.0, 1.0], [3.0, 1.0], [4.0, 1.0], [5.0, 1.0]]
    assert [len(c[1]) for c in fake.models.calls] == [2, 2, 1]
    assert {c[0] for c in fake.models.calls} == {"emb-model"}
    assert {c[2] for c in fake.models.calls} == {"RETRIEVAL_DOCUMENT"}


def test_query_uses_query_task_type():
    fake = FakeGenai()
    assert GeminiEmbeddings(client=fake).embed_query("hello") == [5.0, 1.0]
    assert fake.models.calls[0][2] == "RETRIEVAL_QUERY"


def test_no_documents_makes_no_call():
    fake = FakeGenai()
    assert GeminiEmbeddings(client=fake).embed_documents([]) == []
    assert fake.models.calls == []


def test_model_defaults_and_env_override(monkeypatch):
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    assert GeminiEmbeddings(client=FakeGenai()).model == "gemini-embedding-001"
    monkeypatch.setenv("EMBEDDING_MODEL", "other-embedder")
    assert GeminiEmbeddings(client=FakeGenai()).model == "other-embedder"


def test_embedding_errors_become_llm_errors():
    exc = errors.ClientError(429, {"error": {"code": 429, "message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    with pytest.raises(LLMRateLimitError):
        GeminiEmbeddings(client=FakeGenai(error=exc)).embed_query("x")


def test_wrong_number_of_vectors_is_an_error():
    with pytest.raises(LLMEmptyResponseError):
        GeminiEmbeddings(client=FakeGenai(drop_one=True)).embed_documents(["a", "b"])


def test_missing_key_is_a_config_error_only_when_used(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    emb = GeminiEmbeddings()  # constructing is fine
    with pytest.raises(LLMConfigError):
        emb.embed_query("x")


# --- chat model ----------------------------------------------------------------

class FakeGeminiClient:
    def __init__(self, reply="ok"):
        self.reply, self.calls = reply, []

    def generate(self, system_prompt, messages):
        self.calls.append((system_prompt, list(messages)))
        return LLMResult(text=self.reply, model="fake", finish_reason="STOP")


def chat_with(fake):
    model = GeminiChat(model="m")
    model._client = fake
    return model


def test_messages_keep_their_roles_and_system_becomes_instruction():
    fake = FakeGeminiClient("answer")
    out = chat_with(fake).invoke([
        SystemMessage(content="Rule A"), SystemMessage(content="Rule B"),
        HumanMessage(content="q1"), AIMessage(content="a1"), HumanMessage(content="q2")])
    system, messages = fake.calls[0]
    assert system == "Rule A\n\nRule B"
    assert [(m.role, m.content) for m in messages] == [("user", "q1"), ("assistant", "a1"), ("user", "q2")]
    assert out.content == "answer"


def test_no_system_message_gets_a_default():
    fake = FakeGeminiClient()
    chat_with(fake).invoke("hi")
    assert fake.calls[0][0] == "You are a helpful assistant."


def test_works_inside_an_lcel_chain():
    fake = FakeGeminiClient("Paris")
    chain = ChatPromptTemplate.from_messages([("system", "Be brief."), ("human", "{q}")]) \
        | chat_with(fake) | StrOutputParser()
    assert chain.invoke({"q": "Capital of France?"}) == "Paris"
    assert fake.calls[0][1][0].content == "Capital of France?"


def test_client_is_built_lazily_from_settings(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    model = GeminiChat(model="router-model", temperature=0.0, max_output_tokens=500)
    client = model._get_client()  # real GeminiClient, no request made
    assert (client.model, client.temperature, client.max_output_tokens) == ("router-model", 0.0, 500)
    assert model._get_client() is client
