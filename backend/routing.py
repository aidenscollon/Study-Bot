"""Decides which pipeline handles a student's message.

    schedule         -> schedule system prompt + class meetings + few-shot example, no retrieval
    course_question  -> tutor prompt + RAG retrieval from the student's course materials
    study_advice     -> light general prompt, no retrieval

Today only KeywordRouter exists (the regex heuristic from user_prompt_builder). The plan
is a LangChain router (an LLM call with structured output) that implements the same
`route(...)` method, with KeywordRouter as its fallback if that call fails. Nothing else
changes when it is swapped in: chat.py only depends on the RequestRouter interface, and
`get_router` is a FastAPI dependency that tests can override.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol, get_args

from user_prompt_builder import RequestKind, _EDIT_VERB, classify_request

Route = Literal["schedule", "course_question", "study_advice"]
ROUTES: tuple[str, ...] = get_args(Route)


@dataclass(frozen=True)
class RoutingContext:
    """What a router may look at besides the message itself. Short follow-ups like
    "make it shorter" are ambiguous on their own; the previous reply disambiguates them."""
    last_reply_was_schedule: bool = False
    has_schedule: bool = False  # any schedule produced earlier in this conversation


class RequestRouter(Protocol):
    def route(self, text: str, context: RoutingContext) -> Route: ...


class KeywordRouter:
    """Regex heuristic. Can tell schedule vs not, but not course_question vs
    study_advice, so every non-schedule message goes to course_question: once RAG exists
    that path retrieves course material, and a retrieval with no relevant hits does
    little harm, while skipping retrieval for a real course question would."""

    def route(self, text: str, context: RoutingContext) -> Route:
        if classify_request(text) == "schedule":
            return "schedule"
        # Right after a schedule, an edit verb alone ("make it lighter", "drop CIS")
        # is almost always a change request.
        if context.last_reply_was_schedule and _EDIT_VERB.search(text):
            return "schedule"
        return "course_question"


def route_to_kind(route: Route) -> RequestKind:
    """Which user-prompt variant (profile fields, few-shot example) a route uses."""
    return "schedule" if route == "schedule" else "general"


def get_router() -> RequestRouter:
    """FastAPI dependency. Swap in the LangChain router here later."""
    return KeywordRouter()
