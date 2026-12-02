"""Decides which pipeline handles a student's message.

    schedule         -> schedule system prompt + class meetings + few-shot example, no retrieval
    course_question  -> tutor system prompt + RAG retrieval from the student's course materials
    study_advice     -> study-coach system prompt, no retrieval

Two routers implement the same `route(text, context) -> RoutingDecision` interface:

  LangChainRouter  an LCEL chain: ChatPromptTemplate | GeminiChat | StrOutputParser | parse.
                   It also rewrites follow-ups ("explain step 2 again") into a standalone
                   search query for retrieval. If the call fails or its answer can't be
                   parsed, it falls back to KeywordRouter, so routing never breaks a chat.
  KeywordRouter    the regex heuristic from user_prompt_builder; no API call.

`get_router` is a FastAPI dependency: LangChainRouter when Gemini is configured, else
KeywordRouter. Tests override it.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal, Protocol, get_args

from user_prompt_builder import PROMPTS_DIR, RequestKind, _EDIT_VERB, classify_request

log = logging.getLogger(__name__)

Route = Literal["schedule", "course_question", "study_advice"]
ROUTES: tuple[str, ...] = get_args(Route)

ROUTER_PROMPT_FILE = "router_prompt.md"
PREVIOUS_MESSAGE_CHARS = 500  # how much of the previous student message the router sees


@dataclass(frozen=True)
class RoutingContext:
    """What a router may look at besides the message itself. Short follow-ups like
    "make it shorter" are ambiguous on their own; the previous turn disambiguates them."""
    last_reply_was_schedule: bool = False
    has_schedule: bool = False          # any schedule produced earlier in this conversation
    previous_user_message: str = ""     # the student's previous message, if any


@dataclass(frozen=True)
class RoutingDecision:
    route: Route
    search_query: str                   # what to search the course materials for
    router: str = "keyword"             # which router decided: "langchain" | "keyword" | "fallback"


class RequestRouter(Protocol):
    def route(self, text: str, context: RoutingContext) -> RoutingDecision: ...


# ---------------------------------------------------------------------------
# Keyword router (no API call; also the fallback)
# ---------------------------------------------------------------------------

class KeywordRouter:
    """Regex heuristic. Can tell schedule vs not, but not course_question vs
    study_advice, so every non-schedule message goes to course_question: retrieval with
    no relevant hits does little harm, while skipping it for a real course question would."""

    name = "keyword"

    def route(self, text: str, context: RoutingContext) -> RoutingDecision:
        if classify_request(text) == "schedule":
            route: Route = "schedule"
        # Right after a schedule, an edit verb alone ("make it lighter", "drop CIS")
        # is almost always a change request.
        elif context.last_reply_was_schedule and _EDIT_VERB.search(text):
            route = "schedule"
        else:
            route = "course_question"
        return RoutingDecision(route=route, search_query=text, router=self.name)


# ---------------------------------------------------------------------------
# LangChain router (LCEL chain with an LLM)
# ---------------------------------------------------------------------------

_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


def parse_router_output(raw: str, message: str) -> RoutingDecision:
    """Parse the model's JSON reply. Raises ValueError if it is unusable."""
    match = _JSON_OBJECT.search(raw or "")  # tolerates ```json fences and stray words
    if not match:
        raise ValueError(f"no JSON object in router output: {raw!r}")
    data = json.loads(match.group(0))
    route = str(data.get("route", "")).strip().lower()
    if route not in ROUTES:
        raise ValueError(f"unknown route {route!r}")
    query = " ".join(str(data.get("search_query") or "").split()) or message
    return RoutingDecision(route=route, search_query=query[:500], router="langchain")


def build_router_chain(chat_model: Any):
    """LCEL: {message, previous_message, last_reply_was_schedule} -> raw model text."""
    from langchain_core.messages import SystemMessage
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    system_text = (PROMPTS_DIR / ROUTER_PROMPT_FILE).read_text(encoding="utf-8")
    prompt = ChatPromptTemplate.from_messages([
        # A SystemMessage object, not a template string, so the JSON braces in the
        # prompt file are taken literally instead of as template variables.
        SystemMessage(content=system_text),
        ("human",
         "Previous student message: {previous_message}\n"
         "Was the last assistant reply a schedule? {last_reply_was_schedule}\n\n"
         "Latest student message:\n<message>\n{message}\n</message>"),
    ])
    return prompt | chat_model | StrOutputParser()


class LangChainRouter:
    name = "langchain"

    def __init__(self, chat_model: Any, fallback: RequestRouter | None = None) -> None:
        self.chain = build_router_chain(chat_model)
        self.fallback = fallback or KeywordRouter()

    def route(self, text: str, context: RoutingContext) -> RoutingDecision:
        try:
            raw = self.chain.invoke({
                "message": text,
                "previous_message": context.previous_user_message[:PREVIOUS_MESSAGE_CHARS] or "(none)",
                "last_reply_was_schedule": "yes" if context.last_reply_was_schedule else "no",
            })
            return parse_router_output(raw, text)
        except Exception as exc:  # any failure: API error, bad JSON, unknown label
            log.warning("LangChain router failed, using keyword fallback: %r", exc)
            decision = self.fallback.route(text, context)
            return RoutingDecision(decision.route, decision.search_query, router="fallback")


# ---------------------------------------------------------------------------

def route_to_kind(route: Route) -> RequestKind:
    """Which user-prompt variant (profile fields, few-shot example) a route uses."""
    return "schedule" if route == "schedule" else "general"


@lru_cache(maxsize=1)
def get_router() -> RequestRouter:
    """FastAPI dependency. LangChainRouter if Gemini is configured, else KeywordRouter.

    ROUTER_MODEL (optional) lets the router use a smaller, faster model than the main
    chat; it defaults to GEMINI_MODEL."""
    model = os.getenv("ROUTER_MODEL", "").strip() or os.getenv("GEMINI_MODEL", "").strip()
    if not (model and os.getenv("GEMINI_API_KEY", "").strip()):
        log.warning("Gemini not configured; using the keyword router")
        return KeywordRouter()
    from lc_gemini import GeminiChat

    return LangChainRouter(GeminiChat(model=model, temperature=0.0, max_output_tokens=2048))
