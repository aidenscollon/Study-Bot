"""Builds the system prompt: static rules (prompts/system_prompt.md) + one student's data.

The template uses {{placeholder}} tokens instead of str.format() so the braces in
any future JSON examples inside the prompt don't need escaping. Rendering is strict:
an unknown placeholder raises KeyError, so typos fail in tests, not in front of users.
"""
import re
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

DAY_ORDER = {d: i for i, d in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])}

_PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")


def _to_int(value: Any) -> int | None:
    return None if value is None else int(value)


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


def profile_values(profile: Any, meetings: Iterable[Any]) -> dict[str, str]:
    """Placeholder -> text. Works with ORM models, Pydantic models, or any object with the fields."""
    year = _to_int(profile.year)
    pref = _to_int(profile.preferred_time)
    hours = _to_int(profile.study_hours_week)
    minutes = _to_int(profile.session_minutes)

    label, window = TIME_OF_DAY.get(pref, (NOT_SPECIFIED, "no stated window"))

    # Do the arithmetic in code: LLMs are unreliable at it.
    if hours is not None and minutes:
        sessions = str(max(1, round((hours * 60) / minutes)))
    else:
        sessions = "an unknown number of"

    return {
        "username": profile.username or NOT_SPECIFIED,
        "major": profile.major or NOT_SPECIFIED,
        "year_label": YEAR_LABELS.get(year, NOT_SPECIFIED),
        "study_hours_week": str(hours) if hours is not None else NOT_SPECIFIED,
        "session_minutes": str(minutes) if minutes is not None else NOT_SPECIFIED,
        "sessions_per_week": sessions,
        "preferred_time_label": label,
        "preferred_time_window": window,
        "meetings_block": format_meetings(meetings),
    }


def render_template(template: str, values: dict[str, str]) -> str:
    def _sub(match: re.Match) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"Unknown placeholder in template: {match.group(0)}")
        return values[key]

    return _PLACEHOLDER.sub(_sub, template)


def load_system_prompt_template() -> str:
    # Read on every call (not cached) so edits to the .md file apply without a restart.
    return (PROMPTS_DIR / SYSTEM_PROMPT_FILE).read_text(encoding="utf-8")


def build_system_prompt(profile: Any, meetings: Iterable[Any]) -> str:
    """The full system prompt for this student. Rebuilt every turn so profile edits apply at once."""
    return render_template(load_system_prompt_template(), profile_values(profile, list(meetings)))