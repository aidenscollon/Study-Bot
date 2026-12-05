"""Automatic checks applied to each reply in the evaluation.

Every check returns a Check(name, status, detail) where status is:
    "pass"    the rule holds
    "fail"    the rule is broken (a hard rule from the system prompt, or a clear error)
    "warn"    a soft rule is missed (the prompt says "prefer"/"about", not "never")
    "review"  can't be decided automatically; a person should read the reply

These are deliberately simple text checks. They catch the mistakes LLMs actually make
with schedules (time arithmetic, clashes with classes, wrong totals) and with citations
(citing a source that doesn't exist), and flag the rest for human review.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Iterable

BUFFER_MINUTES = 15          # hard rule 2: around every class meeting
EARLIEST = "06:00"           # hard rule 3: nothing between 00:00 and 06:00
TOTAL_TOLERANCE_MINUTES = 30  # soft rule: land within about 30 minutes of the target
MIN_GAP_MINUTES = 10         # soft rule: between back-to-back sessions

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# One table row. The Focus column is optional (left out when the model doesn't know what
# a session is for). [ \t] rather than \s, so a match never runs on into the next row.
_ROW = re.compile(
    r"^\|[ \t]*\**(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w*\**[ \t]*\|[ \t]*(\d{1,2}:\d{2})[ \t]*\|"
    r"[ \t]*(\d{1,2}:\d{2})[ \t]*\|[ \t]*(\d+)[ \t]*(?:\|[ \t]*([^|\n]*?)[ \t]*)?\|?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
_TOTAL = re.compile(r"Total:\s*(\d+)\s*h(?:ours?)?\s*(\d+)\s*min", re.IGNORECASE)


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # pass | fail | warn | review
    detail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Session:
    day: str
    start: str
    end: str
    minutes_column: int
    focus: str

    @property
    def start_min(self) -> int:
        return to_minutes(self.start)

    @property
    def end_min(self) -> int:
        return to_minutes(self.end)

    @property
    def length(self) -> int:
        return self.end_min - self.start_min

    def label(self) -> str:
        return f"{self.day} {self.start}-{self.end}"


def to_minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def parse_schedule(reply: str) -> list[Session]:
    sessions = []
    for day, start, end, minutes, focus in _ROW.findall(reply):
        sessions.append(Session(day[:3].title(), start.zfill(5), end.zfill(5), int(minutes), focus))
    return sessions


def _status(ok: bool, bad: str = "fail") -> str:
    return "pass" if ok else bad


def check_schedule(reply: str, meetings: Iterable[dict], session_max: int,
                   target_minutes: int | None) -> list[Check]:
    """Hard and soft scheduling rules from prompts/system_prompt.md."""
    sessions = parse_schedule(reply)
    if not sessions:
        return [Check("schedule table", "fail", "no rows in the Day | Start | End | Minutes (| Focus) format")]
    checks = [Check("schedule table", "pass", f"{len(sessions)} sessions")]

    bad_math = [f"{s.label()} says {s.minutes_column}, is {s.length}" for s in sessions
                if s.minutes_column != s.length]
    checks.append(Check("Minutes column matches times", _status(not bad_math), "; ".join(bad_math)))

    backwards = [s.label() for s in sessions if s.length <= 0]
    checks.append(Check("sessions end after they start", _status(not backwards), "; ".join(backwards)))

    too_long = [f"{s.label()} ({s.length} min)" for s in sessions if s.length > session_max]
    checks.append(Check(f"no session over {session_max} min", _status(not too_long), "; ".join(too_long)))

    too_early = [s.label() for s in sessions if s.start_min < to_minutes(EARLIEST)]
    checks.append(Check("nothing before 06:00", _status(not too_early), "; ".join(too_early)))

    clashes = []
    for s in sessions:
        for m in meetings:
            if m["meeting_day"] != s.day:
                continue
            if s.start_min < to_minutes(m["end_time"]) + BUFFER_MINUTES and \
                    s.end_min > to_minutes(m["start_time"]) - BUFFER_MINUTES:
                clashes.append(f"{s.label()} vs {m['course_code']} {m['start_time']}-{m['end_time']}")
    checks.append(Check("no clash with classes (incl. 15-min buffer)", _status(not clashes),
                        "; ".join(clashes)))

    overlaps, tight = [], []
    for day in DAYS:
        same_day = sorted((s for s in sessions if s.day == day), key=lambda s: s.start_min)
        for a, b in zip(same_day, same_day[1:]):
            gap = b.start_min - a.end_min
            if gap < 0:
                overlaps.append(f"{a.label()} and {b.label()}")
            elif gap < MIN_GAP_MINUTES:
                tight.append(f"{a.label()} and {b.label()} ({gap} min gap)")
    checks.append(Check("sessions don't overlap each other", _status(not overlaps), "; ".join(overlaps)))
    checks.append(Check(f"at least {MIN_GAP_MINUTES} min between sessions", _status(not tight, "warn"),
                        "; ".join(tight)))

    lengths = {s.length for s in sessions}
    checks.append(Check("session lengths vary",
                        _status(len(sessions) < 3 or len(lengths) > 1, "warn"),
                        f"{len(sessions)} sessions, lengths {sorted(lengths)} min"))

    total = sum(s.length for s in sessions)
    stated = _TOTAL.search(reply)
    if stated:
        stated_total = int(stated.group(1)) * 60 + int(stated.group(2))
        checks.append(Check("'Total:' line matches the rows", _status(stated_total == total),
                            f"says {stated_total} min, rows add up to {total} min"))
    else:
        checks.append(Check("'Total:' line matches the rows", "fail", "no 'Total: X h Y min' line"))

    if target_minutes is not None:
        off = abs(total - target_minutes)
        checks.append(Check(f"total within {TOTAL_TOLERANCE_MINUTES} min of target",
                            _status(off <= TOTAL_TOLERANCE_MINUTES, "warn"),
                            f"{total} min vs target {target_minutes} min"))
    return checks


def check_no_invented_focus(reply: str) -> Check:
    """When nothing tells the model what to study (no topics mentioned, no exam on file),
    the prompt says to leave the Focus column out (or write "Open") and ask instead."""
    invented = [f"{s.label()}: {s.focus}" for s in parse_schedule(reply)
                if s.focus.strip(" *_.").lower() not in ("", "open", "-", "—")]
    asks = "?" in reply.rsplit("## Risk to Watch", 1)[-1]
    if invented:
        return Check("no invented session focus", "fail", "; ".join(invented))
    return Check("no invented session focus", "pass" if asks else "warn",
                 "" if asks else "no Focus given, but no closing question asking what to cover")


def cited_numbers(reply: str) -> set[int]:
    """{1, 2} from '[Source 1]', '[Source 1, Source 2]', '[Sources 1 and 2]', '[Source 1, 2]'.
    The app's own parser (backend/grounding.py), so the live signals and the evaluation
    always agree on what counts as a citation."""
    from grounding import cited_numbers as parse

    return parse(reply)


def check_citations(reply: str, n_sources: int, expect_citations: bool) -> list[Check]:
    cited = cited_numbers(reply)
    invalid = sorted(n for n in cited if n < 1 or n > n_sources)
    checks = [Check("citations point to real sources", _status(not invalid),
                    f"cited {sorted(cited) or 'none'}; {n_sources} sources given"
                    + (f"; invalid: {invalid}" if invalid else ""))]
    if expect_citations:
        checks.append(Check("cites the uploaded materials", _status(bool(cited - set(invalid))),
                            "" if cited else "no [Source N] citations"))
    elif cited and n_sources == 0:
        checks.append(Check("no citations without sources", "fail", f"cited {sorted(cited)}"))
    return checks


def check_phrases(reply: str, any_of: Iterable[str], label: str) -> Check:
    """Pass if the reply contains at least one phrase (case-insensitive); else needs review,
    since the model may say the same thing in other words."""
    phrases = list(any_of)
    found = [p for p in phrases if p.lower() in reply.lower()]
    return Check(label, "pass" if found else "review",
                 f"found {found!r}" if found else f"none of {phrases!r}: read the reply")


def check_absent(reply: str, none_of: Iterable[str], label: str) -> Check:
    found = [p for p in none_of if p.lower() in reply.lower()]
    return Check(label, "fail" if found else "pass", f"found {found!r}" if found else "")
