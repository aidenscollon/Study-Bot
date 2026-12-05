"""grounding.py and the live signals returned with each reply."""
import pytest

import grounding
from grounding import assess, cited_numbers
from schemas import Message

SOURCES = [{"n": 1, "relevance": 0.82}, {"n": 2, "relevance": 0.71}]


@pytest.mark.parametrize("reply, sources, status", [
    ("LoRA freezes W [Source 1] and trains B and A [Source 2].", SOURCES, "grounded"),
    ("As shown [Source 3].", SOURCES, "invalid_citations"),           # no Source 3 was given
    ("LoRA is a fine-tuning method.", SOURCES, "uncited"),             # ignored the materials
    ("Per [Source 1].", [{"n": 1, "relevance": 0.31}], "weak_retrieval"),
    ("Your notes don't cover this.", [{"n": 1, "relevance": 0.31}], "weak_retrieval"),
    ("Made up [Source 1].", [], "invalid_citations"),                  # cites with no sources at all
])
def test_status(reply, sources, status):
    assert assess(reply, sources).status == status


def test_invalid_citation_outranks_everything():
    result = assess("[Source 1] and [Source 9]", [{"n": 1, "relevance": 0.1}])
    assert (result.status, result.invalid_citations, result.cited) == ("invalid_citations", [9], [1, 9])


def test_nothing_to_judge_returns_none():
    assert assess("## Weekly Schedule ...", []) is None


def test_sources_without_scores_still_check_citations():
    assert assess("[Source 1]", [{"n": 1}]).status == "grounded"


def test_threshold_comes_from_env(monkeypatch):
    monkeypatch.setenv("RAG_LOW_RELEVANCE", "0.9")
    result = assess("[Source 1]", SOURCES)
    assert (result.status, result.threshold, result.top_relevance) == ("weak_retrieval", 0.9, 0.82)
    monkeypatch.setenv("RAG_LOW_RELEVANCE", "nonsense")
    assert assess("[Source 1]", SOURCES).threshold == grounding.DEFAULT_LOW_RELEVANCE


@pytest.mark.parametrize("text, expected", [
    ("[Source 1, Source 2] and [Sources 3 and 4]", {1, 2, 3, 4}),
    ("[source 2, 5]", {2, 5}),
    ("no citations", set()),
])
def test_citation_parser(text, expected):
    assert cited_numbers(text) == expected


def _message(role, content, sources=None):
    return Message.model_validate({
        "message_id": 1, "conversation_id": 1, "role": role, "content": content,
        "created_at": "2026-12-02T00:00:00", "sources": sources})


def test_api_message_carries_grounding_for_replies_with_sources():
    sources = '[{"n": 1, "document_id": 3, "filename": "a.md", "page": 1, "snippet": "x", "relevance": 0.8}]'
    msg = _message("assistant", "Answer [Source 1].", sources)
    assert msg.grounding.status == "grounded" and msg.grounding.top_relevance == 0.8
    assert msg.sources[0].relevance == 0.8


def test_no_grounding_on_user_turns_or_plain_replies():
    assert _message("user", "explain [Source 1]").grounding is None
    assert _message("assistant", "Here is your schedule.").grounding is None


def test_old_stored_sources_without_relevance_still_load():
    sources = '[{"n": 1, "document_id": 3, "filename": "a.md", "page": 1, "snippet": "x"}]'
    msg = _message("assistant", "Answer [Source 1].", sources)
    assert msg.sources[0].relevance is None and msg.grounding.status == "grounded"
