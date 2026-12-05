"""Builds the system prompt: static rules (prompts/system_prompt.md) + one student's data.

The template uses {{placeholder}} tokens instead of str.format() so the braces in
any future JSON examples inside the prompt don't need escaping. Rendering is strict:
an unknown placeholder raises KeyError, so typos fail in tests, not in front of users.
"""
import math
import re
from datetime import date
from pathlib import Path
from typing import Any, Iterable

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
SYSTEM_PROMPT_FILE = "system_prompt.md"

NOT_SPECIFIED = "not specified"

# Keys match schemas.Year / schemas.PreferredTimeOfDay (stored as ints in the DB).
YEAR_LABELS = {
    1: "Freshman (1st year)",
    2: "Sophomore (2nd year)",
    3: "Junior (3rd year)",
    4: "Senior (4th year)",
    5: "Graduate student",
}

# Design assumption: what "morning", "evening", etc. mean. Documented in docs/prompt-design.md.
TIME_OF_DAY = {
    1: ("Morning", "06:00–12:00"),
    2: ("Afternoon", "12:00–17:00"),
    3: ("Evening", "17:00–21:00"),
    4: ("Night", "21:00–24:00"),
}

# Design assumption: what "short", "medium" and "long" sessions mean, in minutes. The
# student's maximum caps the range. Keep in sync with frontend/src/profile/options.ts.
SESSION_LENGTHS = {
    "short": ("Short", 25, 45),
    "medium": ("Medium", 45, 90),
    "long": ("Long", 90, 150),
}
DEFAULT_SESSION_LENGTH = "medium"

DAY_ORDER = {d: i for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def _to_int(value: Any) -> int | None:
    return None if value is None else int(value)


def plural(n: int, word: str) -> str:
    """'1 session', '3 sessions'."""
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def session_range(length: str | None, max_minutes: int | None) -> tuple[int, int]:
    """(shortest, longest) usual session length in minutes for a preference, capped by
    the student's maximum. E.g. ("medium", 60) -> (45, 60); ("long", 60) -> (60, 60)."""
    _, low, high = SESSION_LENGTHS.get(length or DEFAULT_SESSION_LENGTH,
                                       SESSION_LENGTHS[DEFAULT_SESSION_LENGTH])
    if max_minutes:
        high = min(high, max_minutes)
        low = min(low, high)
    return low, high


def sessions_per_week(hours: int | None, low: int, high: int) -> tuple[int, int] | None:
    """(fewest, most) sessions that reach the weekly target with sessions of low..high
    minutes. None if the target is missing; (0, 0) for a target of 0 hours."""
    if hours is None:
        return None
    if hours == 0:
        return (0, 0)
    total = hours * 60
    return max(1, math.ceil(total / high)), max(1, math.ceil(total / low))


def _days_until(days: int) -> str:
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    return f"in {days} days"


def upcoming_exams(exams: Iterable[Any], today: date) -> list[Any]:
    """Exams from today on, soonest first. Past exams are left out of the prompt."""
    return sorted((e for e in exams if e.exam_date >= today), key=lambda e: e.exam_date)


def format_exams(exams: Iterable[Any], today: date) -> str:
    """One bullet per upcoming exam, with the weekday and days-until worked out here
    (date arithmetic is another thing LLMs get wrong)."""
    rows = upcoming_exams(exams, today)
    if not rows:
        return "- No upcoming exams on file."
    lines = []
    for e in rows:
        d = e.exam_date
        title = f" {e.title}" if e.title else " exam"
        lines.append(f"- {DAY_NAMES[d.weekday()]} {d.isoformat()} ({_days_until((d - today).days)}): "
                     f"{e.course_code}{title}")
    return "\n".join(lines)

def format_meetings(meetings: Iterable[Any]) -> str:
    """One bullet per class meeting, sorted by weekday then start time."""
    rows = sorted(
        meetings, key=lambda m: (DAY_ORDER.get(m.meeting_day, 99), m.start_time)
    )
    if not rows:
        return ("- No class meetings on file. Assume all waking hours are free, "
                "and say that you are assuming this.")
    lines = []
    for m in rows:
        name = f" ({m.course_name})" if m.course_name else ""
        lines.append(f"- {m.meeting_day} {m.start_time}–{m.end_time}: {m.course_code}{name}")
    return "\n".join(lines)


def format_courses(meetings: Iterable[Any]) -> str:
    """'CIS 4626 (Intro to Deep Learning), MATH 3080' -- each course once, in code order."""
    names: dict[str, str | None] = {}
    for m in meetings:
        names.setdefault(m.course_code, None)
        if m.course_name and not names[m.course_code]:
            names[m.course_code] = m.course_name
    if not names:
        return "none on file"
    return ", ".join(f"{code} ({name})" if name else code for code, name in sorted(names.items()))


def profile_values(profile: Any, meetings: Iterable[Any], today: date | None = None) -> dict[str, str]:
    """Placeholder -> text. Works with ORM models, Pydantic models, or any object with the fields.

    Exams are read from profile.exams when the object has them (the ORM relationship).
    today: for the exam dates; defaults to the server's date (tests pass a fixed one)."""
    meetings = list(meetings)  # used twice below; a generator would be empty the second time
    today = today or date.today()
    year = _to_int(profile.year)
    pref = _to_int(profile.preferred_time)
    hours = _to_int(profile.study_hours_week)
    max_minutes = _to_int(profile.max_session_minutes)
    length = getattr(profile, "session_length", None) or DEFAULT_SESSION_LENGTH

    label, window = TIME_OF_DAY.get(pref, (NOT_SPECIFIED, "no stated window"))

    # Do the arithmetic in code: LLMs are unreliable at it.
    length_label, _, usual_high = SESSION_LENGTHS.get(length, SESSION_LENGTHS[DEFAULT_SESSION_LENGTH])
    low, high = session_range(length, max_minutes)
    session_range_text = f"{low} minutes" if low == high else f"{low}–{high} minutes"
    if max_minutes is not None and max_minutes < usual_high:
        session_range_text += " (capped by the maximum)"

    sessions = sessions_per_week(hours, low, high)
    if sessions is None:
        sessions_note = "number of sessions per week unknown"
    elif sessions == (0, 0):
        sessions_note = "no weekly study target set"
    else:
        fewest, most = sessions
        count = plural(fewest, "session") if fewest == most else f"{fewest}–{most} sessions"
        sessions_note = f"about {count} per week to reach the target"

    return {
        "username": profile.username or NOT_SPECIFIED,
        "major": profile.major or NOT_SPECIFIED,
        "year_label": YEAR_LABELS.get(year, NOT_SPECIFIED),
        "study_hours_week": str(hours) if hours is not None else NOT_SPECIFIED,
        "max_session_minutes": str(max_minutes) if max_minutes is not None else NOT_SPECIFIED,
        "session_length_label": length_label,
        "session_range": session_range_text,
        "sessions_note": sessions_note,
        "preferred_time_label": label,
        "preferred_time_window": window,
        "meetings_block": format_meetings(meetings),
        "courses_list": format_courses(meetings),
        "today": f"{DAY_NAMES[today.weekday()]} {today.isoformat()}",
        "exams_block": format_exams(getattr(profile, "exams", None) or [], today),
    }


def render_template(template: str, values: dict[str, str]) -> str:
    def _sub(match: re.Match) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"Unknown placeholder in template: {match.group(0)}")
        return values[key]

    return _PLACEHOLDER.sub(_sub, template)


def load_system_prompt_template(filename: str = SYSTEM_PROMPT_FILE) -> str:
    # Read on every call (not cached) so edits to the .md file apply without a restart.
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8")


def build_system_prompt(profile: Any, meetings: Iterable[Any],
                        template: str = SYSTEM_PROMPT_FILE, today: date | None = None) -> str:
    """The full system prompt for this student. Rebuilt every turn so profile edits apply at once.

    template: which prompts/*.md file to use. The schedule prompt is the default; the
    tutor and study-advice routes pass their own (see chat.SYSTEM_PROMPTS)."""
    return render_template(load_system_prompt_template(template),
                           profile_values(profile, list(meetings), today))