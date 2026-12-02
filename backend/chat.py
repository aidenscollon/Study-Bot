"""One chat turn: route -> build prompts -> call the LLM -> save both messages.

Kept out of the FastAPI routes so it can be tested and reused (e.g. by a script) and so
the routes stay thin. Pipeline for each student message:

  1. sanitize the text                         (user_prompt_builder.sanitize_request)
  2. read this conversation's history          (messages table)
  3. route it                                  (routing: LangChain router, keyword fallback)
  4. course_question only: retrieve excerpts   (knowledge_base: Chroma MMR, this student only)
  5. build the system prompt for that route    (prompt_builder + SYSTEM_PROMPTS)
  6. build this turn's user prompt             (user_prompt_builder)
  7. call the LLM with history + this turn     (llm.LLMClient)
  8. detect whether the reply is a schedule, number it, save the user/assistant pair
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from typing import Any, Sequence

from sqlalchemy.orm import Session

from llm import ChatMessage, LLMClient, LLMResult, LLMTruncatedError
from models import ConversationModel, MessageModel, _utcnow
from prompt_builder import build_system_prompt
from routing import RequestRouter, Route, RoutingContext, RoutingDecision, route_to_kind
from user_prompt_builder import (
    NO_UPLOADS,
    SEARCH_UNAVAILABLE,
    build_materials_section,
    build_question_prompt,
    build_user_prompt,
    sanitize_request,
)

log = logging.getLogger(__name__)

# Which system prompt each route uses (files in prompts/).
SYSTEM_PROMPTS: dict[str, str] = {
    "schedule": "system_prompt.md",
    "course_question": "tutor_system_prompt.md",
    "study_advice": "advice_system_prompt.md",
}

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
    return build_system_prompt(profile, meetings, template=SYSTEM_PROMPTS[route])


@dataclass(frozen=True)
class Retrieval:
    materials_section: str
    sources: list[Any]  # knowledge_base.Source


def retrieve_materials(kb: Any, profile, query: str) -> Retrieval:
    """Search this student's course materials. Never raises: if there is nothing to
    search or the search fails (e.g. the embedding API is down), the tutor is told so
    and answers from general knowledge instead of the whole chat failing."""
    from knowledge_base import format_docs, to_sources

    if not profile.documents:
        return Retrieval(build_materials_section(None, NO_UPLOADS), [])
    if kb is None:
        return Retrieval(build_materials_section(None, SEARCH_UNAVAILABLE), [])
    try:
        docs = kb.retrieve(profile.profile_id, query)
    except Exception as exc:
        log.warning("Course-material search failed for profile %s: %r", profile.profile_id, exc)
        return Retrieval(build_materials_section(None, SEARCH_UNAVAILABLE), [])
    if not docs:
        return Retrieval(build_materials_section(None, NO_UPLOADS), [])
    return Retrieval(build_materials_section(format_docs(docs)), to_sources(docs))


def _as_decision(result: Any, text: str) -> RoutingDecision:
    """Accept a RoutingDecision, or a bare route string from a simple custom router."""
    if isinstance(result, RoutingDecision):
        return result
    return RoutingDecision(route=result, search_query=text, router="keyword")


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
                 llm: LLMClient, router: RequestRouter, kb: Any = None) -> TurnResult:
    """Run one turn and save it. Raises ValueError for a bad message (-> 422) and
    llm.LLMError if the model call fails; in both cases nothing is saved, so the
    student can simply resend and the history stays a clean user/assistant alternation.
    """
    request = sanitize_request(text)

    history = list(conversation.messages)
    assistant_turns = [m for m in history if m.role == "assistant"]
    schedule_versions = max((m.schedule_version or 0 for m in assistant_turns), default=0)
    user_turns = [m for m in history if m.role == "user"]
    context = RoutingContext(
        last_reply_was_schedule=bool(assistant_turns and assistant_turns[-1].is_schedule),
        has_schedule=schedule_versions > 0,
        previous_user_message=user_turns[-1].content if user_turns else "",
    )
    decision = _as_decision(router.route(request, context), request)
    route = decision.route

    profile = conversation.profile
    system_prompt = system_prompt_for(route, profile, profile.meetings)
    sources: list[Any] = []
    if route == "schedule":
        user_prompt = build_user_prompt(request, profile, schedule_versions, kind=route_to_kind(route))
    elif route == "course_question":
        retrieval = retrieve_materials(kb, profile, decision.search_query)
        sources = retrieval.sources
        user_prompt = build_question_prompt(request, profile, route, retrieval.materials_section)
    else:
        user_prompt = build_question_prompt(request, profile, route)

    messages = [_history_message(m) for m in _select_history(history)]
    messages.append(ChatMessage("user", user_prompt))
    result: LLMResult = llm.generate(system_prompt, messages)
    if result.truncated:
        # Still cut off after llm.py's retry. Saving it would show the student half a
        # reply and could store a broken schedule as the next version, which later
        # follow-ups would then build on. Fail instead (nothing is saved).
        raise LLMTruncatedError(
            f"Reply cut off at the output-token limit (model {result.model}, "
            f"{result.output_tokens} output + {result.thinking_tokens} thinking tokens)")

    reply = _LEAKED_LABEL.sub("", result.text, count=1)
    schedule = is_schedule_reply(reply)

    user_msg = MessageModel(
        role="user", content=request, route=route, router=decision.router,
        search_query=decision.search_query if route == "course_question" else None,
        prompt=user_prompt,
    )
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
        sources=json.dumps([asdict(src) for src in sources]) if sources else None,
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