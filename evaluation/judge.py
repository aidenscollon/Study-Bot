"""LLM-as-judge faithfulness check for course-question replies (evaluation runs only).

The live app gets free, deterministic grounding signals (backend/grounding.py). What
those cannot catch is a claim cited to a source that does not actually say it, or a
claim that contradicts the student's notes. Checking that needs a model to read the
reply against the excerpts: one extra Gemini call per course question, which is why it
runs in evaluation runs and not for every student message.

The judge sees exactly the excerpts the tutor saw (taken from the stored user prompt),
splits the reply into factual claims, and grades each (prompts/judge_prompt.md).

Configuration: JUDGE_MODEL (optional; defaults to GEMINI_MODEL). Temperature 0.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from checks import Check

JUDGE_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "judge_prompt.md"
VERDICTS = ("supported", "partially_supported", "not_in_sources", "contradicted")

_MATERIALS = re.compile(r"<course_materials>\s*(.*?)\s*</course_materials>", re.DOTALL)
_JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class Judgement:
    claims: list[dict] = field(default_factory=list)
    summary: str = ""
    error: str | None = None

    @property
    def cited_claims(self) -> list[dict]:
        return [c for c in self.claims if c.get("cited")]

    @property
    def faithfulness(self) -> float | None:
        """Share of cited claims that are supported (partial counts half)."""
        cited = self.cited_claims
        if not cited:
            return None
        score = sum(1.0 if c["verdict"] == "supported" else 0.5 if c["verdict"] == "partially_supported"
                    else 0.0 for c in cited)
        return round(score / len(cited), 3)

    def to_dict(self) -> dict:
        return {"claims": self.claims, "summary": self.summary, "error": self.error,
                "faithfulness": self.faithfulness}


def excerpts_from_prompt(prompt: str) -> str | None:
    """The excerpts block exactly as the tutor saw it, or None if there were none."""
    match = _MATERIALS.search(prompt or "")
    return match.group(1) if match else None


def parse_judgement(raw: str) -> Judgement:
    match = _JSON_OBJECT.search(raw or "")
    if not match:
        raise ValueError(f"no JSON object in judge output: {raw[:200]!r}")
    data = json.loads(match.group(0))
    claims = []
    for c in data.get("claims", []):
        verdict = str(c.get("verdict", "")).strip().lower()
        if verdict not in VERDICTS:
            raise ValueError(f"unknown verdict {verdict!r}")
        claims.append({
            "claim": str(c.get("claim", "")).strip(),
            "cited": sorted({int(n) for n in c.get("cited", []) if str(n).isdigit()}),
            "verdict": verdict,
            "misattributed": bool(c.get("misattributed", False)),
            "labelled_general_knowledge": bool(c.get("labelled_general_knowledge", False)),
        })
    return Judgement(claims=claims, summary=str(data.get("summary", "")).strip())


def make_client():
    from llm import GeminiClient

    return GeminiClient(
        api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        model=os.getenv("JUDGE_MODEL", "").strip() or os.getenv("GEMINI_MODEL", "").strip(),
        temperature=0.0,
    )


def judge(client, question: str, excerpts: str, answer: str) -> Judgement:
    from llm import ChatMessage

    user = (f"Student question:\n<question>\n{question}\n</question>\n\n"
            f"Excerpts given to the tutor:\n<excerpts>\n{excerpts}\n</excerpts>\n\n"
            f"Tutor's answer:\n<answer>\n{answer}\n</answer>")
    try:
        result = client.generate(JUDGE_PROMPT.read_text(encoding="utf-8"), [ChatMessage("user", user)])
        return parse_judgement(result.text)
    except Exception as exc:  # a judge failure must not stop the evaluation
        return Judgement(error=f"{type(exc).__name__}: {exc}")


def judge_checks(j: Judgement) -> list[Check]:
    """Turn a judgement into evaluation checks."""
    if j.error:
        return [Check("LLM judge ran", "review", j.error)]
    cited = j.cited_claims
    contradicted = [c["claim"] for c in j.claims if c["verdict"] == "contradicted"]
    # A cited claim the excerpts don't contain is a misattribution, unless the answer
    # labels it as general knowledge (e.g. the corrected fact when it flags a source error).
    misattributed = [c["claim"] for c in cited
                     if c["misattributed"] or (c["verdict"] == "not_in_sources"
                                               and not c["labelled_general_knowledge"])]
    partial = [c["claim"] for c in cited if c["verdict"] == "partially_supported"]
    unlabelled = [c["claim"] for c in j.claims
                  if not c["cited"] and c["verdict"] == "not_in_sources" and not c["labelled_general_knowledge"]]

    def short(items):
        return "; ".join(f'"{x[:80]}"' for x in items[:3]) + (f" (+{len(items) - 3} more)" if len(items) > 3 else "")

    checks = [
        Check("no claims contradict the sources (LLM judge)", "fail" if contradicted else "pass", short(contradicted)),
        Check("citations support their claims (LLM judge)",
              "fail" if misattributed else "warn" if partial else "pass",
              (f"faithfulness {j.faithfulness:.0%} over {len(cited)} cited claims"
               if j.faithfulness is not None else "no cited claims")
              + (f"; misattributed: {short(misattributed)}" if misattributed else "")
              + (f"; partial: {short(partial)}" if partial else "")),
    ]
    if unlabelled:
        checks.append(Check("outside knowledge is labelled (LLM judge)", "warn",
                            f"{len(unlabelled)} uncited claims not from the notes and not labelled: {short(unlabelled)}"))
    return checks
