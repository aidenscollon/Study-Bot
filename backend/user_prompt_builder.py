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

from prompt_builder import NOT_SPECIFIED, PROMPTS_DIR, profile_values, render_template, plural 

MAX_REQUEST_CHARS = 2000

RequestKind = Literal["schedule", "general"]

# A request counts as "schedule" if it has a phrase that is clearly about planning,
# OR an editing verb together with a time anchor ("move Tuesday's session to the evening").
# Single common words like "add", "week" or "exam" are NOT enough on their own: they show
# up all the time in course questions ("how do I add two matrices?").
_DAYS = (r"mon(day)?|tue(s|sday)?|wed(nesday)?|thu(rs|rsday)?|fri(day)?|"
         r"sat(urday)?|sun(day)?|weekdays?|weekends?")

_STRONG_SCHEDULE = re.compile(
    r"\b(schedul(e|es|ed|ing)|reschedul\w*|timetable|calendar|"
    r"study (plan|sessions?|time|hours|blocks?)|"
    r"(weekly|study) plan|"
    r"hours? (a|per|each|this|next) week|"
    r"(plan|organi[sz]e|map out)\b[^.?!\n]*\b(week|weekend|studying|days?))\b",
    re.IGNORECASE,
)

_EDIT_VERB = re.compile(
    r"\b(move|shift|swap|switch|drop|remove|add|cut|push|pull|shorten|lengthen|"
    r"make|change|put|start|end|skip|free up)\b",
    re.IGNORECASE,
)
_TIME_ANCHOR = re.compile(
    rf"\b({_DAYS}|mornings?|afternoons?|evenings?|nights?|sessions?|"
    r"earlier|later|shorter|longer|\d{1,2}(:\d{2})?\s*(am|pm)|\d{1,2}:\d{2})\b",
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

     This decides which profile fields to attach and whether to include the format
    example. The model still sees the full profile in the system prompt and decides the
    reply format itself, so a wrong guess costs little.
    """
    if _STRONG_SCHEDULE.search(text):
        return "schedule"
    if _EDIT_VERB.search(text) and _TIME_ANCHOR.search(text):
        return "schedule"
    return "general"


def build_context_block(kind: RequestKind, values: dict[str, str]) -> str:
    """The profile fields relevant to this kind of request."""
    if kind == "schedule":
        hours, minutes = values["study_hours_week"], values["session_minutes"]
        target = "- Weekly target: " + (f"{hours} hours" if hours != NOT_SPECIFIED else NOT_SPECIFIED)
        n = values["sessions_per_week"]
        if n.isdigit() and int(n) > 0:
            target += f" (about {plural(int(n), 'session')})"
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


def build_user_prompt(request_text: str, profile: Any, schedule_versions: int = 0,
                      kind: RequestKind | None = None) -> str:
    """Compose this turn's user prompt.

    schedule_versions: how many schedules the assistant has already produced in this
    conversation. 0 -> first-plan prompt (with the worked example); >=1 -> follow-up
    prompt (the earlier plan in the history acts as the example).
    kind: pass it when the caller has already routed the request (chat.py does, via
    routing.py); if omitted, it is classified here with the keyword heuristic.
    """
    if schedule_versions < 0:
        raise ValueError("schedule_versions cannot be negative")

    request = sanitize_request(request_text)
    if kind is None: 
        kind = classify_request(request)

    values = profile_values(profile, [])  # meetings live in the system prompt
    values.update(
        student_request=request,
        context_block=build_context_block(kind, values),
        current_version=str(schedule_versions),
        next_version=str(schedule_versions + 1),
        format_example=_format_example() if kind == "schedule" else "",
    )

    template = "user_prompt_follow_up.md" if schedule_versions > 0 else "user_prompt_initial.md"
    prompt = render_template(_read(template), values)
    # An empty section leaves a gap of blank lines; collapse it.
    return re.sub(r"\n{3,}", "\n\n", prompt)

def _format_example() -> str:
    """The worked schedule example, wrapped in its section. Schedule requests only:
    on a course question it wastes tokens and pulls the reply toward a schedule layout."""
    section = render_template(
        _read("format_example_section.md"),
        {"few_shot_example": _read("few_shot_example.md").strip()},
    )
    return section.strip()


# ---------------------------------------------------------------------------
# course_question / study_advice routes
# ---------------------------------------------------------------------------

# Stops retrieved text from closing the <course_materials> block early.
_MATERIALS_TAG = re.compile(r"</?\s*course_materials\s*>", re.IGNORECASE)

NO_UPLOADS = "the student has not uploaded any course materials yet."
SEARCH_UNAVAILABLE = "the course-material search is unavailable right now."


def build_materials_section(retrieved_context: str | None, reason: str = NO_UPLOADS) -> str:
    """The excerpts block for a course question, or a note saying why there are none."""
    if retrieved_context and retrieved_context.strip():
        return render_template(_read("course_materials_section.md"),
                               {"retrieved_context": _MATERIALS_TAG.sub("", retrieved_context).strip()})
    return render_template(_read("course_materials_none.md"), {"reason": reason})


def build_question_prompt(request_text: str, profile: Any, route: str,
                          materials_section: str = "") -> str:
    """This turn's user prompt for the course_question (tutor + RAG) and study_advice routes."""
    request = sanitize_request(request_text)
    values = profile_values(profile, [])
    values.update(
        student_request=request,
        context_block=build_context_block("general", values),
    )
    if route == "course_question":
        values["materials_section"] = materials_section or build_materials_section(None)
        template = "user_prompt_course.md"
    elif route == "study_advice":
        template = "user_prompt_advice.md"
    else:
        raise ValueError(f"build_question_prompt does not handle route {route!r}")
    return re.sub(r"\n{3,}", "\n\n", render_template(_read(template), values))
