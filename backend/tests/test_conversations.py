"""Conversation storage and the chat turn. The LLM is a fake (no API key, no network);
it records what it was sent and returns scripted replies."""
import pytest

import chat
from conftest import MEETING, make_user
from llm import LLMRateLimitError, LLMResult, get_llm
from main import api
from routing import KeywordRouter, RoutingContext, get_router

SCHEDULE_REPLY = """## Assessment
Plenty of evening time.

## Weekly Schedule

| Day | Start | End   | Minutes | Focus |
| --- | ----- | ----- | ------- | ----- |
| Mon | 18:00 | 19:30 | 90      | CIS 4626: review |

Total: 1 h 30 min across 1 sessions.

## Rationale
- Evenings.

## Risk to Watch
Fatigue."""

GENERAL_REPLY = "Backpropagation applies the chain rule layer by layer."


class FakeLLM:
    def __init__(self, *replies):
        self.replies = list(replies) or [GENERAL_REPLY]
        self.calls = []  # (system_prompt, messages)

    def generate(self, system_prompt, messages):
        self.calls.append((system_prompt, list(messages)))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return LLMResult(text=reply, model="fake-model", finish_reason="STOP",
                         input_tokens=100, output_tokens=50, thinking_tokens=10)


@pytest.fixture()
def fake_llm():
    fake = FakeLLM()
    api.dependency_overrides[get_llm] = lambda: fake
    yield fake
    api.dependency_overrides.clear()

@pytest.fixture()
def conversation(client, profile):
    r = client.post(f"/profiles/{profile['profile_id']}/conversations")
    assert r.status_code == 201
    return r.json()


def send(client, conversation, text):
    return client.post(f"/conversations/{conversation['conversation_id']}/messages",
                       json={"content": text})


# --- conversation CRUD -------------------------------------------------------

def test_create_conversation_with_and_without_title(client, profile):
    pid = profile["profile_id"]
    untitled = client.post(f"/profiles/{pid}/conversations").json()
    titled = client.post(f"/profiles/{pid}/conversations", json={"title": "Midterm week"}).json()
    assert untitled["title"] is None and untitled["profile_id"] == pid
    assert titled["title"] == "Midterm week"

def test_conversation_for_another_profile_is_403(client, profile):
    other, _ = make_user(client, "sean")
    for pid in (other["profile_id"], 999):
        assert client.post(f"/profiles/{pid}/conversations").status_code == 403
        assert client.get(f"/profiles/{pid}/conversations").status_code == 403


def test_list_is_per_profile_and_most_recent_first(client, profile, fake_llm):
    pid = profile["profile_id"]
    first = client.post(f"/profiles/{pid}/conversations").json()
    second = client.post(f"/profiles/{pid}/conversations").json()
    send(client, first, "What is backpropagation?")  # first is now the most recent
    other, headers = make_user(client, "sean")
    client.post(f"/profiles/{other['profile_id']}/conversations", headers=headers)

    ids = [c["conversation_id"] for c in client.get(f"/profiles/{pid}/conversations").json()]
    assert ids == [first["conversation_id"], second["conversation_id"]]


def test_get_rename_delete(client, conversation):
    cid = conversation["conversation_id"]
    got = client.get(f"/conversations/{cid}").json()
    assert got["messages"] == []

    r = client.patch(f"/conversations/{cid}", json={"title": "  Finals plan "})
    assert r.status_code == 200 and r.json()["title"] == "Finals plan"
    assert client.patch(f"/conversations/{cid}", json={"title": ""}).status_code == 422

    assert client.delete(f"/conversations/{cid}").status_code == 204
    assert client.get(f"/conversations/{cid}").status_code == 404
    assert client.delete(f"/conversations/{cid}").status_code == 404

def test_deleting_profile_deletes_its_conversations_and_messages(client, profile, conversation, fake_llm):
    send(client, conversation, "What is backpropagation?")
    client.delete(f"/profiles/{profile['profile_id']}")
    from database import db
    from models import ConversationModel, MessageModel
    with db.get_session() as s:
        assert s.query(ConversationModel).count() == 0 and s.query(MessageModel).count() == 0

# --- sending messages ----------------------------------------------------------

def test_send_saves_both_turns_and_returns_them(client, conversation, fake_llm):
    r = send(client, conversation, "  What is backpropagation?  ")
    assert r.status_code == 201
    body = r.json()
    user, reply = body["user_message"], body["assistant_message"]
    assert user["role"] == "user" and user["content"] == "What is backpropagation?"
    assert user["route"] == "course_question"
    assert "<student_request>" in user["prompt"]  # the full prompt is kept for the report
    assert reply["role"] == "assistant" and reply["content"] == GENERAL_REPLY
    assert reply["is_schedule"] is False and reply["schedule_version"] is None
    assert (reply["model"], reply["input_tokens"], reply["output_tokens"]) == ("fake-model", 100, 50)

    stored = client.get(f"/conversations/{conversation['conversation_id']}").json()
    assert [m["message_id"] for m in stored["messages"]] == [user["message_id"], reply["message_id"]]
    assert stored["title"] == "What is backpropagation?"  # set from the first request


def test_long_first_request_makes_a_short_title(client, conversation, fake_llm):
    send(client, conversation, "word " * 40)
    title = client.get(f"/conversations/{conversation['conversation_id']}").json()["title"]
    assert len(title) <= chat.TITLE_MAX_CHARS and title.endswith("…")

def test_system_prompt_has_profile_and_meetings(client, profile, conversation, fake_llm):
    client.post(f"/profiles/{profile['profile_id']}/meetings", json=[MEETING])
    send(client, conversation, "Make me a study plan for this week")
    system_prompt, messages = fake_llm.calls[0]
    assert "Major: data science" in system_prompt
    assert "CIS 4626" in system_prompt
    assert len(messages) == 1 and messages[0].role == "user"


def test_schedule_versions_count_up_and_follow_up_template_is_used(client, conversation, fake_llm):
    fake_llm.replies = [SCHEDULE_REPLY, GENERAL_REPLY, SCHEDULE_REPLY]

    first = send(client, conversation, "Make me a study plan for this week").json()
    assert first["user_message"]["route"] == "schedule"
    assert "FORMAT EXAMPLE" in first["user_message"]["prompt"]  # initial template
    assert first["assistant_message"]["schedule_version"] == 1

    general = send(client, conversation, "What is backpropagation?").json()
    assert general["assistant_message"]["schedule_version"] is None

    second = send(client, conversation, "Move Monday's session to Tuesday").json()
    prompt = second["user_message"]["prompt"]
    assert "version 1" in prompt and "version 2" in prompt  # follow-up template
    assert "FORMAT EXAMPLE" not in prompt
    assert second["assistant_message"]["schedule_version"] == 2

def test_history_is_sent_raw_with_schedule_labels(client, conversation, fake_llm):
    fake_llm.replies = [SCHEDULE_REPLY, GENERAL_REPLY]
    send(client, conversation, "Make me a study plan for this week")
    send(client, conversation, "Make Monday shorter")

    _, messages = fake_llm.calls[1]
    assert [m.role for m in messages] == ["user", "assistant", "user"]
    assert messages[0].content == "Make me a study plan for this week"  # raw, not the full prompt
    assert messages[1].content.startswith("[Schedule version 1]\n## Assessment")
    assert "<student_request>" in messages[2].content  # only the current turn is the full prompt

def test_label_copied_by_the_model_is_stripped(client, conversation, fake_llm):
    fake_llm.replies = ["[Schedule version 2]\n" + SCHEDULE_REPLY]
    reply = send(client, conversation, "Make me a study plan for this week").json()["assistant_message"]
    assert reply["content"].startswith("## Assessment")


def test_short_edit_after_schedule_routes_to_schedule(client, conversation, fake_llm):
    fake_llm.replies = [SCHEDULE_REPLY, SCHEDULE_REPLY]
    send(client, conversation, "Make me a study plan for this week")
    r = send(client, conversation, "drop CIS for now").json()
    assert r["user_message"]["route"] == "schedule"

@pytest.mark.parametrize("text", ["", "   \n  ", "x" * 2001])
def test_bad_message_is_422_and_nothing_saved(client, conversation, fake_llm, text):
    r = send(client, conversation, text)
    assert r.status_code == 422
    assert fake_llm.calls == []
    assert client.get(f"/conversations/{conversation['conversation_id']}").json()["messages"] == []


def test_llm_failure_returns_its_status_and_saves_nothing(client, conversation, fake_llm):
    fake_llm.replies = [LLMRateLimitError("quota")]
    r = send(client, conversation, "What is backpropagation?")
    assert r.status_code == 429
    assert "busy" in r.json()["detail"]  # friendly message, not the internal detail
    stored = client.get(f"/conversations/{conversation['conversation_id']}").json()
    assert stored["messages"] == [] and stored["title"] is None

def test_message_to_missing_conversation_is_404(client, profile, fake_llm):
    assert client.post("/conversations/999/messages", json={"content": "hi"}).status_code == 404


def test_router_can_be_swapped(client, conversation, fake_llm):
    class AlwaysAdvice:
        def route(self, text, context):
            return "study_advice"

    api.dependency_overrides[get_router] = lambda: AlwaysAdvice()
    r = send(client, conversation, "Make me a study plan for this week").json()
    assert r["user_message"]["route"] == "study_advice"
    assert "FORMAT EXAMPLE" not in r["user_message"]["prompt"]

# --- history trimming ----------------------------------------------------------

class Msg:
    def __init__(self, i, role, is_schedule=False):
        self.message_id, self.role, self.is_schedule = i, role, is_schedule


def make_history(n_pairs, schedule_at=None):
    out = []
    for p in range(n_pairs):
        out += [Msg(2 * p, "user"), Msg(2 * p + 1, "assistant", is_schedule=(p == schedule_at))]
    return out


def test_short_history_is_sent_whole():
    history = make_history(3)
    assert chat._select_history(history) == history


def test_long_history_keeps_recent_turns_and_the_latest_schedule():
    history = make_history(20, schedule_at=2)  # 40 messages, schedule early on
    kept = chat._select_history(history)
    assert kept[0].role == "user"
    assert kept[1] is history[5] and kept[1].is_schedule  # the schedule pair is kept
    assert kept[2:] == history[-chat.MAX_HISTORY_MESSAGES:]
    roles = [m.role for m in kept]
    assert all(a != b for a, b in zip(roles, roles[1:]))  # still alternates


def test_long_history_without_schedule_is_just_trimmed():
    history = make_history(20)
    assert chat._select_history(history) == history[-chat.MAX_HISTORY_MESSAGES:]


# --- keyword router --------------------------------------------------------------

@pytest.mark.parametrize(
    "text, last_was_schedule, expected",
    [
        ("Make me a study plan for this week", False, "schedule"),
        ("What is backpropagation?", False, "course_question"),
        ("make it lighter", True, "schedule"),       # edit verb right after a schedule
        ("make it lighter", False, "course_question"),
        ("Explain step 2 again", True, "course_question"),
    ],
)

def test_keyword_router(text, last_was_schedule, expected):
    ctx = RoutingContext(last_reply_was_schedule=last_was_schedule, has_schedule=last_was_schedule)
    assert KeywordRouter().route(text, ctx).route == expected


def test_schedule_detection():
    assert chat.is_schedule_reply(SCHEDULE_REPLY)
    assert chat.is_schedule_reply("**What changed:** x\n\n### weekly schedule\n|...")
    assert not chat.is_schedule_reply("A weekly schedule helps you study.")

def test_missing_ai_config_is_a_clean_500_not_a_crash(client, conversation, monkeypatch):
    # No fake here: the real get_llm() runs and fails because the env is empty.
    import llm
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    llm.get_llm.cache_clear()
    r = send(client, conversation, "What is backpropagation?")
    assert r.status_code == 500
    assert r.json() == {"detail": llm.LLMConfigError.user_message}
    assert client.get(f"/conversations/{conversation['conversation_id']}").json()["messages"] == []

def test_timestamps_are_marked_as_utc(client, conversation, fake_llm):
    # SQLite forgets the time zone; the API must still say the times are UTC.
    r = send(client, conversation, "What is backpropagation?").json()
    assert r["user_message"]["created_at"].endswith("Z")
    got = client.get(f"/conversations/{conversation['conversation_id']}").json()
    assert got["created_at"].endswith("Z") and got["updated_at"].endswith("Z")

def test_cut_off_reply_is_a_502_and_nothing_is_saved(client, conversation, fake_llm):
    """A reply still truncated after llm.py's retry must not be shown or saved: it could
    otherwise become a broken schedule version that later follow-ups build on."""
    from llm import LLMResult, LLMTruncatedError

    class CutOff:
        def generate(self, system_prompt, messages):
            return LLMResult(text="## Assessment\nok\n\n## Weekly Schedule\n\n| Day", model="fake",
                             finish_reason="MAX_TOKENS", output_tokens=900, thinking_tokens=7000,
                             truncated=True, retried=True)

    api.dependency_overrides[get_llm] = CutOff
    r = send(client, conversation, "Make me a study plan for this week")
    assert r.status_code == 502
    assert r.json() == {"detail": LLMTruncatedError.user_message}
    stored = client.get(f"/conversations/{conversation['conversation_id']}").json()
    assert stored["messages"] == [] and stored["title"] is None

    # the next attempt works normally and starts at version 1, not 2
    fake_llm.replies = [SCHEDULE_REPLY]
    api.dependency_overrides[get_llm] = lambda: fake_llm
    reply = send(client, conversation, "Make me a study plan for this week").json()["assistant_message"]
    assert reply["schedule_version"] == 1


# --- system prompt (for the front end's prompt inspector) ----------------------------------

@pytest.mark.parametrize("route, template, marker", [
    ("schedule", "system_prompt.md", "SCHEDULING RULES"),
    ("course_question", "tutor_system_prompt.md", "USING COURSE MATERIALS"),
    ("study_advice", "advice_system_prompt.md", "study coach"),
])
def test_system_prompt_for_each_route(client, profile, route, template, marker):
    client.post(f"/profiles/{profile['profile_id']}/meetings", json=[MEETING])
    r = client.get(f"/profiles/{profile['profile_id']}/system-prompt", params={"route": route})
    assert r.status_code == 200
    body = r.json()
    assert (body["route"], body["template"]) == (route, template)
    assert marker in body["prompt"]
    assert "Major: data science" in body["prompt"]  # built from this student's profile
    assert "{{" not in body["prompt"]                # every placeholder filled in


def test_system_prompt_matches_what_chat_sends(client, profile, conversation, fake_llm):
    send(client, conversation, "Make me a study plan for this week")
    sent_system_prompt, _ = fake_llm.calls[0]
    shown = client.get(f"/profiles/{profile['profile_id']}/system-prompt", params={"route": "schedule"}).json()
    assert shown["prompt"] == sent_system_prompt


def test_system_prompt_rejects_unknown_routes(client, profile):
    r = client.get(f"/profiles/{profile['profile_id']}/system-prompt", params={"route": "weather"})
    assert r.status_code == 422
