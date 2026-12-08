"""Run the evaluation scenarios end to end through the real API and write a report.

    python evaluation/run_eval.py                       # all scenarios, real Gemini (uses .env)
    python evaluation/run_eval.py --scenario maya_eval  # just one student
    python evaluation/run_eval.py --offline             # no API calls: fake model, to test the harness

For each student in scenarios.py it signs up and logs in, adds their classes, uploads
their course materials, then plays the conversation turn by turn through
POST /conversations/{id}/messages, exactly as the front end will. It calls the app
in-process (FastAPI's TestClient), so no server is needed, and it uses its own
throwaway database and vector store, so your dev data is never touched.

Output, in evaluation/results/<timestamp>/:
    summary.md          overview table + everything that failed or needs a human look
    <student>.md        full transcript: profile, system + user prompts, replies, sources, checks
    results.json        the same data, machine-readable
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(EVAL_DIR))

from checks import (  # noqa: E402
    Check, check_absent, check_citations, check_no_invented_focus, check_phrases, check_schedule,
)
from judge import excerpts_from_prompt, judge, judge_checks  # noqa: E402
from scenarios import SCENARIOS, Scenario, Turn  # noqa: E402

ICONS = {"pass": "✅", "fail": "❌", "warn": "⚠️", "review": "🔎"}
RETRY_WAITS = (20, 40, 60)  # seconds to wait after a 429/503 before retrying


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

def prepare_environment(data_dir: Path) -> None:
    """Must run before the backend is imported: database.py reads APP_DB_PATH at import."""
    from dotenv import load_dotenv

    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["APP_DB_PATH"] = str(data_dir / "eval.db")
    os.environ["CHROMA_DIR"] = str(data_dir / "chroma")
    load_dotenv(ROOT / ".env")  # never overrides the two paths set above


class OfflineLLM:
    """Stands in for Gemini in --offline mode: canned replies in the right format, so
    the harness, checks and report can be tested without an API key or quota."""

    def generate(self, system_prompt, messages):
        from llm import LLMResult

        prompt = messages[-1].content
        if "SCHEDULING RULES" in system_prompt:
            changed = "**What changed:** Moved a session as requested.\n\n" if "version" in prompt else ""
            text = (changed + "## Assessment\nOffline placeholder.\n\n## Weekly Schedule\n\n"
                    "| Day | Start | End | Minutes |\n| --- | --- | --- | --- |\n"
                    "| Sat | 15:00 | 16:00 | 60 |\n| Sun | 15:00 | 15:45 | 45 |\n\n"
                    "Total: 1 h 45 min across 2 sessions.\n\n## Rationale\n- Offline.\n\n"
                    "## Risk to Watch\nNone.\n\nWhat do you want to work on this week?")
        elif "[Source 1" in prompt:
            text = "Offline answer: tuples are immutable, lists are mutable [Source 1]."
        else:
            text = "Offline answer. I don't have your syllabus; here is an outline to help you instead."
        return LLMResult(text=text, model="offline-fake", finish_reason="STOP",
                         input_tokens=0, output_tokens=0, thinking_tokens=0)


def build_client(offline: bool):
    from fastapi.testclient import TestClient

    from main import api

    if offline:
        from langchain_core.embeddings import DeterministicFakeEmbedding

        from knowledge_base import KnowledgeBase, get_knowledge_base
        from llm import get_llm
        from routing import KeywordRouter, get_router

        kb = KnowledgeBase(DeterministicFakeEmbedding(size=64))
        api.dependency_overrides[get_llm] = OfflineLLM
        api.dependency_overrides[get_router] = KeywordRouter
        api.dependency_overrides[get_knowledge_base] = lambda: kb
    else:
        missing = [v for v in ("GEMINI_API_KEY", "GEMINI_MODEL") if not os.getenv(v, "").strip()]
        if missing:
            sys.exit(f"Missing {', '.join(missing)} in .env (or use --offline to test the harness).")
    return TestClient(api)


# ---------------------------------------------------------------------------
# Running one student
# ---------------------------------------------------------------------------

def _ok(r, what):
    if r.status_code >= 300:
        raise RuntimeError(f"{what} failed: {r.status_code} {r.text}")
    return r.json()


def send_with_retry(client, path, payload, headers, log):
    for attempt, wait in enumerate((0, *RETRY_WAITS)):
        if wait:
            log(f"      AI busy/unavailable; waiting {wait}s (retry {attempt}/{len(RETRY_WAITS)})")
            time.sleep(wait)
        started = time.perf_counter()
        r = client.post(path, json=payload, headers=headers)
        elapsed = time.perf_counter() - started
        if r.status_code not in (429, 503):
            return r, elapsed
    return r, elapsed


def run_scenario(client, sc: Scenario, delay: float, log, judge_client=None) -> dict:
    password = secrets.token_urlsafe(12)
    profile = _ok(client.post("/profiles", json={"username": sc.name, "password": password, **sc.profile}),
                  "sign-up")
    token = _ok(client.post("/auth/login", data={"username": sc.name, "password": password}), "login")
    headers = {"Authorization": f"Bearer {token['access_token']}"}
    pid = profile["profile_id"]

    if sc.meetings:
        _ok(client.post(f"/profiles/{pid}/meetings", json=sc.meetings, headers=headers), "adding classes")
    exams = []
    for code, title, days in sc.exams:
        when = (date.today() + timedelta(days=days)).isoformat()
        exams.append(_ok(client.post(f"/profiles/{pid}/exams", headers=headers,
                                     json={"course_code": code, "title": title, "exam_date": when}),
                         "adding an exam"))
    uploads = []
    for filename, course in sc.materials:
        data = (ROOT / "data" / "sample_materials" / filename).read_bytes()
        uploads.append(_ok(client.post(f"/profiles/{pid}/documents", headers=headers,
                                       files={"file": (filename, data)}, data={"course_code": course}),
                           f"uploading {filename}"))
        log(f"    uploaded {filename}: {uploads[-1]['chunks']} chunks")
    conv = _ok(client.post(f"/profiles/{pid}/conversations", json={}, headers=headers),
               "creating conversation")

    turns, last_version = [], 0
    for i, turn in enumerate(sc.turns, 1):
        if i > 1 and delay:
            time.sleep(delay)
        log(f"    turn {i}: {turn.message[:60]}")
        r, elapsed = send_with_retry(client, f"/conversations/{conv['conversation_id']}/messages",
                                     {"content": turn.message}, headers, log)
        if r.status_code != 201:
            turns.append({"turn": i, "message": turn.message, "tests": turn.tests, "error":
                          f"{r.status_code}: {r.text}", "seconds": round(elapsed, 2),
                          "checks": [Check("request succeeded", "fail", f"{r.status_code}: {r.text}").to_dict()]})
            log(f"      ERROR {r.status_code}")
            continue
        body = r.json()
        user, reply = body["user_message"], body["assistant_message"]
        checks = evaluate_turn(turn, sc, user, reply, last_version)
        if reply["schedule_version"]:
            last_version = reply["schedule_version"]
        judged = None
        excerpts = excerpts_from_prompt(user["prompt"])
        if judge_client is not None and user["route"] == "course_question" and excerpts:
            log("      judging faithfulness...")
            judged = judge(judge_client, turn.message, excerpts, reply["content"])
            checks += judge_checks(judged)
        turns.append({"turn": i, "message": turn.message, "tests": turn.tests,
                      "expect_route": list(turn.expect_route), "seconds": round(elapsed, 2),
                      "user_message": user, "assistant_message": reply,
                      "judge": judged.to_dict() if judged else None,
                      "checks": [c.to_dict() for c in checks]})
        log("      " + " ".join(ICONS[c.status] for c in checks))

    return {"name": sc.name, "summary": sc.summary, "profile": profile, "meetings": sc.meetings,
            "exams": exams, "uploads": uploads, "turns": turns,
            "system_prompts": system_prompts_used(profile, turns)}


def evaluate_turn(turn: Turn, sc: Scenario, user: dict, reply: dict, last_version: int) -> list[Check]:
    route, text = user["route"], reply["content"]
    checks = [Check("route", "pass" if route in turn.expect_route else "fail",
                    f"{route} (expected {' or '.join(turn.expect_route)})")]
    if user.get("router") == "fallback":
        checks.append(Check("LangChain router answered", "warn", "fell back to the keyword router"))
    if reply["truncated"]:
        checks.append(Check("reply complete", "fail", "hit the output-token limit"))

    if "schedule" in turn.expect_route and route == "schedule":
        if not reply["is_schedule"]:
            checks.append(Check("reply contains a schedule", "fail", "no '## Weekly Schedule' section"))
        else:
            target = turn.target_hours if turn.target_hours is not None else sc.profile["study_hours_week"]
            checks += check_schedule(text, sc.meetings, sc.profile["max_session_minutes"], round(target * 60))
            if not turn.focus_known:
                checks.append(check_no_invented_focus(text))
            checks.append(Check("schedule version counts up",
                                "pass" if reply["schedule_version"] == last_version + 1 else "fail",
                                f"v{reply['schedule_version']} after v{last_version}"))
        if turn.refinement:
            starts = text.lstrip().lower().startswith("**what changed:**")
            checks.append(Check("starts with 'What changed'", "pass" if starts else "fail"))
        if turn.target_hours is not None:
            checks.append(check_phrases(text, (f"{turn.target_hours:g} hours", f"{turn.target_hours:g}-hour",
                                               f"{turn.target_hours:g} h"),
                                        "acknowledges the new weekly target"))
    if route == "course_question":
        checks += check_citations(text, len(reply["sources"]), turn.expect_citations)
        g = reply.get("grounding")
        if turn.expect_citations and g:
            checks.append(Check("live grounding signal", "pass" if g["status"] == "grounded" else "warn",
                                f"{g['status']} (best relevance {g['top_relevance']})"))
    if turn.expect_any:
        checks.append(check_phrases(text, turn.expect_any, "expected content"))
    if turn.expect_none:
        checks.append(check_absent(text, turn.expect_none, "forbidden content absent"))
    return checks


def system_prompts_used(profile: dict, turns: list[dict]) -> dict[str, str]:
    """The system prompt each route used for this student, rebuilt the way chat.py builds it."""
    from chat import system_prompt_for
    from database import db
    from models import ProfileModel

    routes = sorted({t["user_message"]["route"] for t in turns if "user_message" in t})
    with db.get_session() as s:
        p = s.get(ProfileModel, profile["profile_id"])
        return {route: system_prompt_for(route, p, p.meetings) for route in routes}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def _quote(text: str) -> str:
    return "\n".join("> " + line if line.strip() else ">" for line in text.splitlines())


def _details(summary: str, body: str) -> str:
    return f"<details>\n<summary>{summary}</summary>\n\n```text\n{body}\n```\n\n</details>"


def scenario_markdown(res: dict) -> str:
    from prompt_builder import TIME_OF_DAY, YEAR_LABELS

    p = res["profile"]
    time_label, window = TIME_OF_DAY.get(p["preferred_time"], ("?", "?"))
    out = [f"# Evaluation: {res['name']}", "", res["summary"], "",
           "| Major | Year | Hours/week | Sessions | Preferred time |", "| --- | --- | --- | --- | --- |",
           f"| {p['major']} | {YEAR_LABELS.get(p['year'], p['year'])} | {p['study_hours_week']} | "
           f"{p.get('session_length', 'medium')}, up to {p['max_session_minutes']} min | {time_label} ({window}) |", ""]
    if res["meetings"]:
        out += ["**Classes:** " + "; ".join(f"{m['course_code']} {m['meeting_day']} "
                                            f"{m['start_time']}-{m['end_time']}" for m in res["meetings"]), ""]
    if res.get("exams"):
        out += ["**Exams:** " + "; ".join(f"{e['course_code']} {e['title'] or 'exam'} on {e['exam_date']}"
                                          for e in res["exams"]), ""]
    if res["uploads"]:
        out += ["**Uploaded materials:** " + "; ".join(f"{u['filename']} ({u['course_code']}, "
                                                       f"{u['chunks']} chunks)" for u in res["uploads"]), ""]
    else:
        out += ["**Uploaded materials:** none", ""]

    out += ["## System prompts used", ""]
    for route, prompt in res["system_prompts"].items():
        out += [_details(f"{route} system prompt", prompt), ""]

    for t in res["turns"]:
        out += [f"## Turn {t['turn']}: \"{t['message']}\"", "", f"**Tests:** {t['tests']}", ""]
        if "error" in t:
            out += [f"**Request failed:** {t['error']}", ""]
            continue
        u, a = t["user_message"], t["assistant_message"]
        tokens = f"{a['input_tokens']} / {a['output_tokens']} / {a['thinking_tokens']}"
        g = a.get("grounding")
        grounding = f"{g['status']} (best relevance {g['top_relevance']})" if g else "-"
        out += ["| Route | Router | Search query | Schedule version | Grounding | Tokens in / out / thinking | Time |",
                "| --- | --- | --- | --- | --- | --- | --- |",
                f"| {u['route']} | {u['router']} | {u['search_query'] or '-'} | "
                f"{a['schedule_version'] or '-'} | {grounding} | {tokens} | {t['seconds']} s |", "",
                "**Checks**", ""]
        out += [f"- {ICONS[c['status']]} {c['name']}" + (f": {c['detail']}" if c["detail"] else "")
                for c in t["checks"]]
        out += ["", _details("User prompt sent to the model", u["prompt"]), "", "**Reply**", "",
                _quote(a["content"]), ""]
        if a["sources"]:
            out += ["**Sources given to the model**", ""]
            out += [f"{s['n']}. {s['filename']}, p. {s['page']} (relevance {s.get('relevance')}): {s['snippet']}"
                    for s in a["sources"]]
            out.append("")
        j = t.get("judge")
        if j and not j.get("error"):
            out += [f"**LLM judge** (faithfulness: {'-' if j['faithfulness'] is None else format(j['faithfulness'], '.0%')})"
                    f" {j['summary']}", "", "| Claim | Cited | Verdict | Misattributed | Labelled general knowledge |",
                    "| --- | --- | --- | --- | --- |"]
            out += [f"| {c['claim']} | {', '.join(map(str, c['cited'])) or '-'} | {c['verdict']} | "
                    f"{'yes' if c['misattributed'] else ''} | {'yes' if c['labelled_general_knowledge'] else ''} |"
                    for c in j["claims"]]
            out.append("")
    return "\n".join(out)


def summary_markdown(results: list[dict], started: str, offline: bool, model: str) -> str:
    rows, attention = [], []
    totals = {"pass": 0, "fail": 0, "warn": 0, "review": 0}
    routes_ok = routes_all = fallbacks = 0
    seconds, tokens, faithfulness, grounding = [], [], [], {}
    for res in results:
        for t in res["turns"]:
            counts = {k: 0 for k in totals}
            for c in t["checks"]:
                counts[c["status"]] += 1
                totals[c["status"]] += 1
                if c["status"] != "pass":
                    attention.append(f"- {ICONS[c['status']]} **{res['name']}, turn {t['turn']}** "
                                     f"({t['message'][:50]}): {c['name']}"
                                     + (f": {c['detail']}" if c["detail"] else ""))
            route = t.get("user_message", {}).get("route", "error")
            route_ok = route in t.get("expect_route", [])
            routes_ok += route_ok
            routes_all += 1
            fallbacks += t.get("user_message", {}).get("router") == "fallback"
            seconds.append(t["seconds"])
            a = t.get("assistant_message")
            j = t.get("judge")
            if j and j.get("faithfulness") is not None:
                faithfulness.append(j["faithfulness"])
            if a and a.get("grounding"):
                status = a["grounding"]["status"]
                grounding[status] = grounding.get(status, 0) + 1
            if a and a["output_tokens"] is not None:
                tokens.append((a["input_tokens"] or 0) + (a["output_tokens"] or 0) + (a["thinking_tokens"] or 0))
            status = "❌" if counts["fail"] else "⚠️" if counts["warn"] else "🔎" if counts["review"] else "✅"
            rows.append(f"| {res['name']} | {t['turn']} | {t['message'][:55]} | {route} {'✅' if route_ok else '❌'} | "
                        f"{counts['pass']} / {counts['fail']} / {counts['warn']} / {counts['review']} | {status} |")

    avg = lambda xs: (sum(xs) / len(xs)) if xs else 0  # noqa: E731
    out = [f"# Evaluation summary ({started})", "",
           f"Model: {model}{' (OFFLINE: fake model, keyword router, fake embeddings)' if offline else ''}", "",
           f"- Students: {len(results)}, turns: {routes_all}",
           f"- Routing accuracy: {routes_ok}/{routes_all}" + (f" (LangChain router fell back {fallbacks}×)"
                                                              if fallbacks else ""),
           f"- Checks: {totals['pass']} passed, {totals['fail']} failed, {totals['warn']} warnings, "
           f"{totals['review']} for human review",
           f"- Average time per message: {avg(seconds):.1f} s; average tokens per reply "
           f"(in + out + thinking): {avg(tokens):.0f}",
           "- Live grounding signals on course answers: "
           + (", ".join(f"{k} {v}" for k, v in sorted(grounding.items())) or "none"),
           "- LLM judge faithfulness (share of cited claims supported): "
           + (f"{avg(faithfulness):.0%} average over {len(faithfulness)} answers" if faithfulness else "not run"),
           "",
           "| Student | Turn | Message | Route | Checks pass / fail / warn / review | |",
           "| --- | --- | --- | --- | --- | --- |", *rows, "",
           "## Needs attention", "", *(attention or ["Nothing: every check passed."]), "",
           "Legend: ✅ pass · ❌ fail (hard rule or clear error) · ⚠️ warning (soft rule) · "
           "🔎 needs a human to read the reply.", "",
           "Full transcripts with prompts and replies: " + ", ".join(f"[{r['name']}]({r['name']}.md)"
                                                                     for r in results)]
    return "\n".join(out)


# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", action="append", help="run only this student (repeatable)")
    ap.add_argument("--offline", action="store_true", help="fake model: test the harness without API calls")
    ap.add_argument("--delay", type=float, default=None,
                    help="seconds between messages, to stay under rate limits (default 3; 0 offline)")
    ap.add_argument("--out", type=Path, default=EVAL_DIR / "results", help="results folder")
    ap.add_argument("--no-judge", action="store_true",
                    help="skip the LLM faithfulness judge on course answers (saves one call each)")
    ap.add_argument("--keep-data", type=Path, default=None,
                    help="keep the eval database/vector store in this folder (default: temporary)")
    args = ap.parse_args(argv)

    chosen = [s for s in SCENARIOS if not args.scenario or s.name in args.scenario]
    if not chosen:
        ap.error(f"unknown scenario; choose from {[s.name for s in SCENARIOS]}")
    delay = args.delay if args.delay is not None else (0 if args.offline else 3)

    data_dir = args.keep_data or Path(tempfile.mkdtemp(prefix="studybot-eval-"))
    prepare_environment(data_dir)
    client = build_client(args.offline)
    judge_client = None
    if not args.offline and not args.no_judge:
        from judge import make_client

        judge_client = make_client()

    started = datetime.now().strftime("%Y-%m-%d %H:%M")
    out_dir = args.out / (datetime.now().strftime("%Y%m%d-%H%M%S") + ("-offline" if args.offline else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Writing results to {out_dir}")

    results = []
    try:
        for sc in chosen:
            print(f"  {sc.name}: {sc.summary}")
            results.append(run_scenario(client, sc, delay, print, judge_client))
    finally:
        model = "offline-fake" if args.offline else os.getenv("GEMINI_MODEL", "?")
        for res in results:
            (out_dir / f"{res['name']}.md").write_text(scenario_markdown(res), encoding="utf-8")
        (out_dir / "summary.md").write_text(summary_markdown(results, started, args.offline, model),
                                            encoding="utf-8")
        (out_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False),
                                              encoding="utf-8")
        if args.keep_data is None:
            shutil.rmtree(data_dir, ignore_errors=True)

    failed = sum(c["status"] == "fail" for r in results for t in r["turns"] for c in t["checks"])
    print(f"Done: {out_dir / 'summary.md'}" + (f" ({failed} failed checks)" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
