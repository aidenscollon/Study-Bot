"""Live grounding signals for course-question replies: is the answer backed by the
student's materials?

True retrieval *accuracy* needs ground truth (knowing which passage answers a
question), so it can only be measured offline (evaluation/retrieval_eval.py). Live, we
can still flag the warning signs, cheaply and deterministically, from data every reply
already has (its text and the sources it was given):

    invalid_citations  cites [Source N] that was never given (an invented citation)
    weak_retrieval     even the best excerpt is only loosely related to the question,
                       so the materials probably don't cover it (where models are most
                       tempted to make things up)
    uncited            relevant excerpts were given but the reply cites none of them
                       (it answered from memory instead of the materials)
    grounded           cites only real sources, and retrieval found relevant material

Checking that each cited *claim* is actually supported needs a second model call (an
"LLM judge"); that runs in evaluation runs only (evaluation/judge.py), not live.

RAG_LOW_RELEVANCE (.env, default 0.64) is the relevance below which retrieval counts as
weak. Relevance is cosine similarity (1.0 = same meaning). The right value depends on
the embedding model: calibrate it with evaluation/retrieval_eval.py, which prints the
score ranges for questions the notes do and do not answer.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Literal, Optional

# calibrated for gemini-embedding-001 with evaluation/retrieval_eval.py
DEFAULT_LOW_RELEVANCE = 0.64

Status = Literal["grounded", "weak_retrieval", "uncited", "invalid_citations"]

_CITATION = re.compile(r"\[Sources?\s+([^\]]+)\]", re.IGNORECASE)

_NOTES: dict[str, str] = {
    "grounded": "Based on your course materials.",
    "weak_retrieval": ("Your uploaded materials may not cover this question well, so parts of "
                       "this answer may come from general knowledge. Double-check it."),
    "uncited": ("This answer does not cite your course materials, so it may be based on "
                "general knowledge rather than your course."),
    "invalid_citations": ("This answer cites a source that does not exist. Treat its "
                          "citations with caution."),
}


@dataclass(frozen=True)
class Grounding:
    status: Status
    note: str                                   # a sentence the front end can show the student
    cited: list[int] = field(default_factory=list)
    invalid_citations: list[int] = field(default_factory=list)
    top_relevance: Optional[float] = None
    threshold: float = DEFAULT_LOW_RELEVANCE


def cited_numbers(text: str) -> set[int]:
    """{1, 2} from '[Source 1]', '[Source 1, Source 2]', '[Sources 1 and 2]', '[Source 1, 2]'."""
    numbers: set[int] = set()
    for inside in _CITATION.findall(text or ""):
        numbers |= {int(n) for n in re.findall(r"\d+", inside)}
    return numbers


def low_relevance_threshold() -> float:
    raw = os.getenv("RAG_LOW_RELEVANCE", "").strip()
    try:
        return float(raw) if raw else DEFAULT_LOW_RELEVANCE
    except ValueError:
        return DEFAULT_LOW_RELEVANCE


def _get(source: Any, name: str) -> Any:
    return source.get(name) if isinstance(source, dict) else getattr(source, name, None)


def assess(reply: str, sources: Iterable[Any]) -> Optional[Grounding]:
    """Grounding signals for one reply. None when there is nothing to judge (no sources
    and no citations: a schedule, advice, or a course answer with nothing uploaded)."""
    sources = list(sources)
    cited = sorted(cited_numbers(reply))
    if not sources and not cited:
        return None

    threshold = low_relevance_threshold()
    numbers = {_get(s, "n") for s in sources}
    invalid = [n for n in cited if n not in numbers]
    scores = [r for r in (_get(s, "relevance") for s in sources) if r is not None]
    top = max(scores) if scores else None

    if invalid:
        status: Status = "invalid_citations"
    elif top is not None and top < threshold:
        status = "weak_retrieval"
    elif sources and not cited:
        status = "uncited"
    else:
        status = "grounded"
    return Grounding(status=status, note=_NOTES[status], cited=cited, invalid_citations=invalid,
                     top_relevance=top, threshold=threshold)
