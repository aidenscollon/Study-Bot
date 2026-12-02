"""One chat turn: route -> build prompts -> call the LLM -> save both messages.

Kept out of the FastAPI routes so it can be tested and reused (e.g. by a script) and so
the routes stay thin. Pipeline for each student message:

  1. sanitize the text                         (user_prompt_builder.sanitize_request)
  2. read this conversation's history          (messages table)
  3. route it                                  (routing.RequestRouter)
  4. build the system prompt for that route    (prompt_builder; one prompt for now)
  5. build this turn's user prompt             (user_prompt_builder)
  6. call the LLM with history + this turn     (llm.LLMClient)
  7. detect whether the reply is a schedule, number it, save the user/assistant pair
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from sqlalchemy.orm import Session

from llm import ChatMessage, LLMClient, LLMResult
from models import ConversationModel, MessageModel, _utcnow
from prompt_builder import build_system_prompt
from routing import RequestRouter, Route, RoutingContext, route_to_kind
from user_prompt_builder import build_user_prompt, sanitize_request

# Earlier turns sent with each request. Older ones are dropped to bound cost; the
# latest schedule is always kept (see _select_history), so follow-ups still work.
MAX_HISTORY_MESSAGES = 20

TITLE_MAX_CHARS = 60

# A reply is a schedule if it has the required "## Weekly Schedule" section.
_SCHEDULE_HEADING = re.compile(r"^#{1,3}\s*Weekly Schedule\b", re.IGNORECASE | re.MULTILINE)

# Earlier schedules are labelled in the history we send, so the student can say
# "go back to version 1". The model sometimes copies the label; strip it if so.
_VERSION_LABEL = "[Schedule version {n}]"
_LEAKED_LABEL = re.compile(r"^\s*\[Schedule version \d+\]\s*", re.IGNORECASE)


@dataclass(frozen=True)
class TurnResult:
    user_message: MessageModel
    assistant_message: MessageModel


def is_schedule_reply(text: str) -> bool:
    return bool(_SCHEDULE_HEADING.search(text))


def system_prompt_for(route: Route, profile, meetings) -> str:
    """One system prompt for every route for now. When the tutor (course_question) and
    advice prompts are written, branch here."""
    return build_system_prompt(profile, meetings)


def _history_message(m: MessageModel) -> ChatMessage:
    if m.role == "assistant":
        text = m.content
        if m.is_schedule and m.schedule_version:
            text = _VERSION_LABEL.format(n=m.schedule_version) + "\n" + text
        return ChatMessage("assistant", text)
    # Earlier user turns are replayed as the student's raw text, not the full prompt:
    # the instructions only matter for the current turn, and repeating them would
    # multiply the token cost of every request.
    return ChatMessage("user", m.content)


def _select_history(messages: Sequence[MessageModel]) -> list[MessageModel]:
    """The last MAX_HISTORY_MESSAGES messages, starting on a user turn. If the most
    recent schedule would be cut off, keep its user/assistant pair at the front."""
    if len(messages) <= MAX_HISTORY_MESSAGES:
        return list(messages)
    kept = list(messages[-MAX_HISTORY_MESSAGES:])
    if kept[0].role != "user":
        kept = kept[1:]
    latest = next((i for i in range(len(messages) - 1, -1, -1)
                   if messages[i].role == "assistant" and messages[i].is_schedule), None)
    if latest is not None and messages[latest] not in kept:
        kept = [messages[latest - 1], messages[latest]] + kept
    return kept


def send_message(db: Session, conversation: ConversationModel, text: str,
                 llm: LLMClient, router: RequestRouter) -> TurnResult:
    """Run one turn and save it. Raises ValueError for a bad message (-> 422) and
    llm.LLMError if the model call fails; in both cases nothing is saved, so the
    student can simply resend and the history stays a clean user/assistant alternation.
    """
    request = sanitize_request(text)

    history = list(conversation.messages)
    assistant_turns = [m for m in history if m.role == "assistant"]
    schedule_versions = max((m.schedule_version or 0 for m in assistant_turns), default=0)
    context = RoutingContext(
        last_reply_was_schedule=bool(assistant_turns and assistant_turns[-1].is_schedule),
        has_schedule=schedule_versions > 0,
    )
    route = router.route(request, context)

    profile = conversation.profile
    system_prompt = system_prompt_for(route, profile, profile.meetings)
    user_prompt = build_user_prompt(request, profile, schedule_versions, kind=route_to_kind(route))

    messages = [_history_message(m) for m in _select_history(history)]
    messages.append(ChatMessage("user", user_prompt))
    result: LLMResult = llm.generate(system_prompt, messages)

    reply = _LEAKED_LABEL.sub("", result.text, count=1)
    schedule = is_schedule_reply(reply)

    user_msg = MessageModel(role="user", content=request, route=route, prompt=user_prompt)
    assistant_msg = MessageModel(
        role="assistant",
        content=reply,
        is_schedule=schedule,
        schedule_version=schedule_versions + 1 if schedule else None,
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        thinking_tokens=result.thinking_tokens,
        truncated=result.truncated,
    )
    conversation.messages.extend([user_msg, assistant_msg])
    if not conversation.title:
        conversation.title = _title_from(request)
    # Same timestamp for the pair; message_id still gives the order.
    now = _utcnow()
    conversation.updated_at = user_msg.created_at = assistant_msg.created_at = now
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    return TurnResult(user_msg, assistant_msg)


def _title_from(request: str) -> str:
    line = " ".join(request.split())
    return line if len(line) <= TITLE_MAX_CHARS else line[:TITLE_MAX_CHARS - 1].rstrip() + "…"