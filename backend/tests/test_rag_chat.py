"""The chat turn across all three routes, with RAG for course questions. Uses the fake
LLM from test_conversations and the offline knowledge base from conftest."""
import pytest

from knowledge_base import get_knowledge_base
from main import api
from routing import RoutingDecision, get_router
from test_conversations import GENERAL_REPLY, SCHEDULE_REPLY, FakeLLM, send
from test_documents import upload


@pytest.fixture()
def fake_llm():
    from llm import get_llm

    fake = FakeLLM()
    api.dependency_overrides[get_llm] = lambda: fake
    yield fake
    api.dependency_overrides.pop(get_llm, None)


@pytest.fixture()
def conversation(client, profile):
    return client.post(f"/profiles/{profile['profile_id']}/conversations").json()


class FixedRouter:
    """Routes everything to one route, with an optional rewritten search query."""

    def __init__(self, route, search_query=None):
        self.decision_route, self.search_query, self.seen = route, search_query, []

    def route(self, text, context):
        self.seen.append(context)
        return RoutingDecision(self.decision_route, self.search_query or text, "langchain")


def use_router(router):
    api.dependency_overrides[get_router] = lambda: router
    return router


def test_course_question_retrieves_cites_and_stores_sources(client, profile, conversation, fake_llm):
    pid = profile["profile_id"]
    upload(client, pid, "lecture5.txt", b"Backpropagation applies the chain rule to compute gradients.",
           course_code="CIS 4626")
    use_router(FixedRouter("course_question", search_query="backpropagation chain rule"))

    r = send(client, conversation, "how does it work?").json()
    user, reply = r["user_message"], r["assistant_message"]

    assert (user["route"], user["router"]) == ("course_question", "langchain")
    assert user["search_query"] == "backpropagation chain rule"
    assert "[Source 1 - lecture5.txt, p. 1 (CIS 4626)]:\nBackpropagation applies" in user["prompt"]
    assert "<course_materials>" in user["prompt"]

    system_prompt, _ = fake_llm.calls[0]
    assert "AI tutor" in system_prompt and "Major: data science" in system_prompt

    assert len(reply["sources"]) == 1
    src = reply["sources"][0]
    assert (src["n"], src["filename"], src["page"], src["course_code"]) == (1, "lecture5.txt", 1, "CIS 4626")
    stored = client.get(f"/conversations/{conversation['conversation_id']}").json()["messages"]
    assert stored[1]["sources"] == reply["sources"]  # survives the round trip through the DB


def test_course_question_without_uploads_says_so(client, conversation, fake_llm):
    use_router(FixedRouter("course_question"))
    r = send(client, conversation, "What is BERT?").json()
    assert "has not uploaded any course materials" in r["user_message"]["prompt"]
    assert r["assistant_message"]["sources"] == []


def test_search_failure_degrades_instead_of_failing(client, profile, conversation, fake_llm, offline_ai):
    upload(client, profile["profile_id"])

    class BrokenKB:
        def retrieve(self, profile_id, query):
            raise RuntimeError("embedding API down")

    api.dependency_overrides[get_knowledge_base] = lambda: BrokenKB()
    use_router(FixedRouter("course_question"))
    r = send(client, conversation, "What is attention?")
    assert r.status_code == 201
    assert "search is unavailable" in r.json()["user_message"]["prompt"]


def test_students_never_see_each_others_materials(client, profile, fake_llm):
    from conftest import make_user

    other, headers = make_user(client, "sean")
    upload(client, other["profile_id"], "secret.txt", b"Sean's private notes on attention.",
           headers=headers)
    upload(client, profile["profile_id"], "mine.txt", b"My notes on attention.")
    use_router(FixedRouter("course_question"))
    conv = client.post(f"/profiles/{profile['profile_id']}/conversations").json()
    prompt = send(client, conv, "attention").json()["user_message"]["prompt"]
    assert "mine.txt" in prompt and "secret.txt" not in prompt


def test_study_advice_uses_coach_prompt_and_no_retrieval(client, profile, conversation, fake_llm):
    upload(client, profile["profile_id"])
    use_router(FixedRouter("study_advice"))
    r = send(client, conversation, "How do I stop procrastinating?").json()
    system_prompt, _ = fake_llm.calls[0]
    assert "study coach" in system_prompt and "Target study time: 15 hours" in system_prompt
    assert "<course_materials>" not in r["user_message"]["prompt"]
    assert r["user_message"]["search_query"] is None and r["assistant_message"]["sources"] == []


def test_schedule_route_uses_schedule_prompt(client, conversation, fake_llm):
    fake_llm.replies = [SCHEDULE_REPLY]
    use_router(FixedRouter("schedule"))
    r = send(client, conversation, "plan my week").json()
    system_prompt, _ = fake_llm.calls[0]
    assert "SCHEDULING RULES" in system_prompt
    assert r["assistant_message"]["schedule_version"] == 1


def test_router_sees_previous_message_and_schedule_flag(client, conversation, fake_llm):
    fake_llm.replies = [SCHEDULE_REPLY, GENERAL_REPLY]
    router = use_router(FixedRouter("schedule"))
    send(client, conversation, "plan my week")
    send(client, conversation, "make it lighter")
    first, second = router.seen
    assert first.previous_user_message == "" and not first.last_reply_was_schedule
    assert second.previous_user_message == "plan my week" and second.last_reply_was_schedule


def test_router_returning_a_plain_string_still_works(client, conversation, fake_llm):
    class OldStyle:
        def route(self, text, context):
            return "study_advice"

    use_router(OldStyle())
    r = send(client, conversation, "tips?").json()
    assert (r["user_message"]["route"], r["user_message"]["router"]) == ("study_advice", "keyword")


def test_tutor_prompt_lists_the_students_courses(client, profile, conversation, fake_llm):
    from conftest import MEETING

    client.post(f"/profiles/{profile['profile_id']}/meetings", json=[MEETING])
    use_router(FixedRouter("course_question"))
    send(client, conversation, "What is attention?")
    system_prompt, _ = fake_llm.calls[0]
    assert "Courses this term: CIS 4626 (Intro to Deep Learning and LLMs)" in system_prompt


def test_reply_returns_relevance_and_grounding(client, profile, conversation, fake_llm):
    text = b"Backpropagation applies the chain rule to compute gradients."
    upload(client, profile["profile_id"], "lec5.txt", text)
    # search for the chunk's exact text, so the fake embeddings score it 1.0
    use_router(FixedRouter("course_question", search_query=text.decode()))
    fake_llm.replies = ["It uses the chain rule [Source 1]."]
    reply = send(client, conversation, "how does backprop work?").json()["assistant_message"]
    assert reply["sources"][0]["relevance"] == pytest.approx(1.0)
    assert reply["grounding"]["status"] == "grounded"
    assert reply["grounding"]["cited"] == [1]

    fake_llm.replies = ["It uses the chain rule [Source 7]."]
    reply = send(client, conversation, "again?").json()["assistant_message"]
    assert reply["grounding"]["status"] == "invalid_citations"
    # and it is still there when the conversation is read back later
    stored = client.get(f"/conversations/{conversation['conversation_id']}").json()["messages"]
    assert stored[-1]["grounding"]["invalid_citations"] == [7]
