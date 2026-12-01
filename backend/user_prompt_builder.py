"""Builds the per-turn user prompt: the student's request plus relevant profile context.

The system prompt (prompt_builder.py) holds the standing rules and the full profile.
The user prompt is rebuilt for every turn and adds:
  - a short block of the profile fields that matter for THIS request
  - a worked example (first schedule request only)
  - the request itself, delimited and sanitized
  - brief reply instructions (checklist trigger, format directive, injection guard)
"""
import re
from typing import Any, Literal

from prompt_builder import NOT_SPECIFIED, PROMPTS_DIR, profile_values, render_template

MAX_REQUEST_CHARS = 2000

RequestKind = Literal["schedule", "general"]

# Words that suggest the student wants a schedule created or changed.
_SCHEDULE_WORDS = re.compile(
    r"\b(schedules?|scheduling|reschedule|plans?|planning|timetable|calendar|sessions?|"
    r"hours?|weekly|week|move|shift|swap|add|remove|drop|shorter|longer|earlier|later|"
    r"morning|afternoon|evening|night|weekend|midterms?|exams?|finals?)\b",
    re.IGNORECASE,
)

# Stops the student's text from closing the <student_request> block early.
_REQUEST_TAG = re.compile(r"</?\s*student_request\s*>", re.IGNORECASE)


def sanitize_request(text: str) -> str:
    """Normalize the student's text. Raises ValueError if empty or too long."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _REQUEST_TAG.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("Request is empty")
    if len(text) > MAX_REQUEST_CHARS:
        raise ValueError(f"Request is too long (max {MAX_REQUEST_CHARS} characters)")
    return text


def classify_request(text: str) -> RequestKind:
    """'schedule' if the request looks like planning/changing a schedule, else 'general'.

    This only decides which profile fields to attach. The model still sees the full
    profile in the system prompt, so a wrong guess costs little.
    """
    return "schedule" if _SCHEDULE_WORDS.search(text) else "general"


def build_context_block(kind: RequestKind, values: dict[str, str]) -> str:
    """The profile fields relevant to this kind of request."""
    if kind == "schedule":
        hours, minutes = values["study_hours_week"], values["session_minutes"]
        target = "- Weekly target: " + (f"{hours} hours" if hours != NOT_SPECIFIED else NOT_SPECIFIED)
        if values["sessions_per_week"].isdigit():
            target += f" (about {values['sessions_per_week']} sessions)"
        session = "- Preferred session length: " + (
            f"{minutes} minutes" if minutes != NOT_SPECIFIED else NOT_SPECIFIED)
        lines = [
            target,
            session,
            f"- Preferred time of day: {values['preferred_time_label']} "
            f"({values['preferred_time_window']})",
        ]
    else:
        lines = [
            f"- Major: {values['major']}",
            f"- Academic year: {values['year_label']}",
        ]
    return f"Relevant profile details for {values['username']}:\n" + "\n".join(lines)


def _read(filename: str) -> str:
    # Read on every call so edits to the .md files apply without a restart.
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8")


def build_user_prompt(request_text: str, profile: Any, schedule_versions: int = 0) -> str:
    """Compose this turn's user prompt.

    schedule_versions: how many schedules the assistant has already produced in this
    conversation. 0 -> first-plan prompt (with the worked example); >=1 -> follow-up
    prompt (the earlier plan in the history acts as the example).
    """
    if schedule_versions < 0:
        raise ValueError("schedule_versions cannot be negative")

    request = sanitize_request(request_text)
    kind = classify_request(request)

    values = profile_values(profile, [])  # meetings live in the system prompt
    values.update(
        student_request=request,
        context_block=build_context_block(kind, values),
        current_version=str(schedule_versions),
        next_version=str(schedule_versions + 1),
        few_shot_example=_read("few_shot_example.md").strip(),
    )

    template = "user_prompt_follow_up.md" if schedule_versions > 0 else "user_prompt_initial.md"
    return render_template(_read(template), values)