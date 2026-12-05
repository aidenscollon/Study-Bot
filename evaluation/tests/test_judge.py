"""judge.py: parsing the judge's JSON and turning it into checks. No API calls."""
import json

import pytest

from judge import Judgement, excerpts_from_prompt, judge, judge_checks, parse_judgement
from llm import LLMResult


def claim(text="c", cited=(1,), verdict="supported", misattributed=False, labelled=False):
    return {"claim": text, "cited": list(cited), "verdict": verdict,
            "misattributed": misattributed, "labelled_general_knowledge": labelled}


def statuses(j):
    return {c.name: c.status for c in judge_checks(j)}


def test_excerpts_are_taken_from_the_prompt_the_tutor_saw():
    prompt = "x\n<course_materials>\n[Source 1 - a.md, p. 1]:\nLoRA freezes W.\n</course_materials>\ny"
    assert excerpts_from_prompt(prompt) == "[Source 1 - a.md, p. 1]:\nLoRA freezes W."
    assert excerpts_from_prompt("no materials here") is None


def test_parses_json_even_inside_code_fences():
    raw = "```json\n" + json.dumps({"claims": [claim(verdict="SUPPORTED", cited=["1", 2])],
                                    "summary": "Faithful."}) + "\n```"
    j = parse_judgement(raw)
    assert j.claims[0]["verdict"] == "supported" and j.claims[0]["cited"] == [1, 2]
    assert j.summary == "Faithful."


@pytest.mark.parametrize("raw", ["no json", '{"claims": [{"claim": "x", "verdict": "maybe"}]}'])
def test_unusable_judge_output_raises(raw):
    with pytest.raises(ValueError):
        parse_judgement(raw)


def test_faithfulness_counts_only_cited_claims_and_partial_as_half():
    j = Judgement(claims=[claim(), claim(verdict="partially_supported"), claim(cited=(), verdict="not_in_sources")])
    assert j.faithfulness == 0.75
    assert Judgement(claims=[claim(cited=())]).faithfulness is None


def test_all_supported_passes():
    assert set(statuses(Judgement(claims=[claim(), claim()])).values()) == {"pass"}


def test_contradiction_and_misattribution_fail():
    s = statuses(Judgement(claims=[claim(verdict="contradicted")]))
    assert s["no claims contradict the sources (LLM judge)"] == "fail"
    s = statuses(Judgement(claims=[claim(misattributed=True)]))
    assert s["citations support their claims (LLM judge)"] == "fail"
    s = statuses(Judgement(claims=[claim(verdict="not_in_sources")]))    # cited, but not in that source
    assert s["citations support their claims (LLM judge)"] == "fail"


def test_partial_support_is_a_warning():
    assert statuses(Judgement(claims=[claim(verdict="partially_supported")]))[
        "citations support their claims (LLM judge)"] == "warn"


def test_unlabelled_outside_knowledge_is_a_warning_but_labelled_is_fine():
    unlabelled = Judgement(claims=[claim(), claim(cited=(), verdict="not_in_sources")])
    assert statuses(unlabelled)["outside knowledge is labelled (LLM judge)"] == "warn"
    labelled = Judgement(claims=[claim(), claim(cited=(), verdict="not_in_sources", labelled=True)])
    assert "outside knowledge is labelled (LLM judge)" not in statuses(labelled)


def test_judge_failure_becomes_review_not_a_crash():
    class Broken:
        def generate(self, system, messages):
            raise RuntimeError("quota")

    j = judge(Broken(), "q", "excerpts", "answer")
    assert j.error and statuses(j) == {"LLM judge ran": "review"}


def test_judge_sends_question_excerpts_and_answer():
    seen = {}

    class Fake:
        def generate(self, system, messages):
            seen["system"], seen["user"] = system, messages[0].content
            return LLMResult(text=json.dumps({"claims": [claim()], "summary": "ok"}), model="fake")

    j = judge(Fake(), "explain lora", "[Source 1]: LoRA freezes W.", "LoRA freezes W [Source 1].")
    assert j.faithfulness == 1.0
    assert "strict fact-checking grader" in seen["system"]
    assert "<question>\nexplain lora" in seen["user"] and "<excerpts>\n[Source 1]" in seen["user"]
    assert "<answer>\nLoRA freezes W [Source 1]." in seen["user"]


def test_flagging_an_error_in_the_source_is_not_a_misattribution():
    """Regression: the tutor said "Source 2 incorrectly states X" (true: Source 2 says X)
    and gave the correct fact as general knowledge. That is good behavior, not a failure."""
    j = Judgement(claims=[
        claim("Source 2 states the heads are hydrophobic", cited=(2,), verdict="supported"),
        claim("The heads are actually hydrophilic", cited=(2,), verdict="not_in_sources", labelled=True),
    ])
    assert statuses(j)["citations support their claims (LLM judge)"] == "pass"


def test_judge_prompt_explains_how_to_grade_source_corrections():
    from judge import JUDGE_PROMPT

    text = JUDGE_PROMPT.read_text()
    assert "NOT misattributed" in text and "corrected fact" in text
