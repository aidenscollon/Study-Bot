"""routing.py: the LangChain (LCEL) router, its JSON parsing, and the keyword fallback.
The chat model is LangChain's FakeListChatModel, so no API calls are made."""
import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

import routing
from routing import (
    KeywordRouter,
    LangChainRouter,
    RoutingContext,
    RoutingDecision,
    parse_router_output,
)

CTX = RoutingContext()


def router_replying(*replies):
    return LangChainRouter(FakeListChatModel(responses=list(replies)))


# --- parsing -------------------------------------------------------------------

@pytest.mark.parametrize(
    "raw",
    [
        '{"route": "course_question", "search_query": "backprop gradients"}',
        '```json\n{"route": "course_question", "search_query": "backprop gradients"}\n```',
        'Sure! {"route": "COURSE_QUESTION", "search_query": "  backprop   gradients "}',
    ],
)
def test_parse_accepts_json_with_noise(raw):
    assert parse_router_output(raw, "msg") == RoutingDecision(
        "course_question", "backprop gradients", "langchain")


def test_parse_missing_query_uses_the_message():
    assert parse_router_output('{"route": "study_advice"}', "how to focus?").search_query == "how to focus?"


@pytest.mark.parametrize("raw", ["", "schedule", '{"route": "weather"}', "{not json}"])
def test_parse_rejects_unusable_output(raw):
    with pytest.raises(ValueError):
        parse_router_output(raw, "msg")


# --- LangChain router ----------------------------------------------------------

@pytest.mark.parametrize("route", ["schedule", "course_question", "study_advice"])
def test_langchain_router_returns_model_choice(route):
    r = router_replying(f'{{"route": "{route}", "search_query": "q"}}')
    assert r.route("anything", CTX) == RoutingDecision(route, "q", "langchain")


def test_unusable_reply_falls_back_to_keyword_router():
    decision = router_replying("I think it's a schedule thing").route(
        "Make me a study plan for this week", CTX)
    assert decision == RoutingDecision("schedule", "Make me a study plan for this week", "fallback")


def test_api_error_falls_back_to_keyword_router():
    class Broken:
        def invoke(self, _):
            raise RuntimeError("Gemini is down")

    r = router_replying("unused")
    r.chain = Broken()
    assert r.route("What is backpropagation?", CTX).router == "fallback"


def test_prompt_contains_rules_message_and_context():
    r = router_replying('{"route": "schedule"}')
    prompt = r.chain.first.invoke({
        "message": "make it lighter", "previous_message": "plan my week",
        "last_reply_was_schedule": "yes"})
    system, human = prompt.messages
    assert '"course_question"' in system.content and "search_query" in system.content
    assert "make it lighter" in human.content
    assert "Previous student message: plan my week" in human.content
    assert "Was the last assistant reply a schedule? yes" in human.content


def test_router_passes_conversation_context_to_the_model():
    seen = {}
    r = router_replying('{"route": "schedule"}')
    original = r.chain

    class Spy:
        def invoke(self, inputs):
            seen.update(inputs)
            return original.invoke(inputs)

    r.chain = Spy()
    r.route("make it lighter", RoutingContext(last_reply_was_schedule=True,
                                              previous_user_message="x" * 2000))
    assert seen["last_reply_was_schedule"] == "yes"
    assert len(seen["previous_message"]) == routing.PREVIOUS_MESSAGE_CHARS
    assert seen["message"] == "make it lighter"


def test_first_message_has_no_previous_message():
    seen = {}
    r = router_replying('{"route": "schedule"}')
    original = r.chain

    class Spy:
        def invoke(self, inputs):
            seen.update(inputs)
            return original.invoke(inputs)

    r.chain = Spy()
    r.route("hi", CTX)
    assert seen["previous_message"] == "(none)"


# --- keyword router and get_router ----------------------------------------------

def test_keyword_router_search_query_is_the_message():
    assert KeywordRouter().route("What is BERT?", CTX) == RoutingDecision(
        "course_question", "What is BERT?", "keyword")


def test_get_router_without_gemini_config_is_keyword(monkeypatch):
    routing.get_router.cache_clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("ROUTER_MODEL", raising=False)
    try:
        assert isinstance(routing.get_router(), KeywordRouter)
    finally:
        routing.get_router.cache_clear()


def test_get_router_with_gemini_config_is_langchain(monkeypatch):
    routing.get_router.cache_clear()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "main-model")
    monkeypatch.setenv("ROUTER_MODEL", "small-model")
    try:
        r = routing.get_router()  # builds the chain; makes no request
        assert isinstance(r, LangChainRouter)
        assert r.chain.steps[1].model == "small-model"
    finally:
        routing.get_router.cache_clear()
