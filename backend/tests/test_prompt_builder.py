from datetime import date
from types import SimpleNamespace

import pytest

from prompt_builder import (
    build_system_prompt,
    format_exams,
    format_meetings,
    session_range,
    load_system_prompt_template,
    render_template,
)


def make_profile(**overrides):
    base = dict(username="aiden", major="data science", year=4,
                study_hours_week=15, max_session_minutes=90, preferred_time=3)
    return SimpleNamespace(**{**base, **overrides})


def make_exam(code, when, title=None):
    return SimpleNamespace(course_code=code, exam_date=when, title=title)


def make_meeting(day, start, end, code="CIS 4626", name=None):
    return SimpleNamespace(meeting_day=day, start_time=start, end_time=end,
                           course_code=code, course_name=name)


def test_profile_data_is_personalized_into_prompt():
    prompt = build_system_prompt(make_profile(), [])
    assert "Username: aiden" in prompt
    assert "Major: data science" in prompt
    assert "Senior (4th year)" in prompt
    assert "15 hours per week" in prompt
    assert "90 minutes" in prompt
    assert "Evening (17:00–21:00)" in prompt
    print(build_system_prompt(make_profile(), []))


def test_enum_ints_become_words_not_numbers():
    prompt = build_system_prompt(make_profile(year=1, preferred_time=1), [])
    assert "Freshman" in prompt and "Morning" in prompt
    assert "Academic year: 1" not in prompt


def test_sessions_per_week_is_computed_in_code():
    # medium = 45-90 min: 15 h needs 10 sessions at 90 min, 20 at 45
    assert "about 10–20 sessions per week" in build_system_prompt(make_profile(), [])
    # a 60-minute maximum caps the range at 45-60: 6 h = 6 to 8 sessions
    assert "about 6–8 sessions per week" in build_system_prompt(
        make_profile(study_hours_week=6, max_session_minutes=60), [])


@pytest.mark.parametrize("length, maximum, expected", [
    ("short", 120, (25, 45)),
    ("medium", 120, (45, 90)),
    ("long", 120, (90, 120)),     # capped by the maximum
    ("long", 60, (60, 60)),       # maximum below the usual range
    (None, None, (45, 90)),       # missing preference -> medium
])
def test_session_range(length, maximum, expected):
    assert session_range(length, maximum) == expected


def test_session_length_preference_and_maximum_reach_the_prompt():
    p = build_system_prompt(make_profile(session_length="long", max_session_minutes=120), [])
    assert "Preferred session length: Long, most sessions 90–120 minutes (capped by the maximum)" in p
    assert "Longest allowed session: 120 minutes" in p
    assert "longer than the longest allowed session (120 minutes)" in p


def test_upcoming_exams_have_weekday_and_days_until_and_skip_past_ones():
    today = date(2026, 12, 5)  # a Saturday
    exams = [make_exam("CIS 4626", date(2026, 12, 10), "Midterm 2"),
             make_exam("MATH 3080", date(2026, 12, 6)),
             make_exam("BIO 1111", date(2026, 12, 1), "Quiz")]  # already past
    block = format_exams(exams, today)
    assert block.splitlines() == [
        "- Sun 2026-12-06 (tomorrow): MATH 3080 exam",
        "- Thu 2026-12-10 (in 5 days): CIS 4626 Midterm 2",
    ]
    assert format_exams([make_exam("X", today)], today) == "- Sat 2026-12-05 (today): X exam"
    assert format_exams([], today) == "- No upcoming exams on file."


def test_system_prompt_lists_exams_with_today():
    profile = make_profile(exams=[make_exam("CIS 4626", date(2026, 12, 10), "Midterm 2")])
    p = build_system_prompt(profile, [], today=date(2026, 12, 5))
    assert "Today is Sat 2026-12-05." in p
    assert "- Thu 2026-12-10 (in 5 days): CIS 4626 Midterm 2" in p


def test_schedule_prompt_forbids_invented_focus():
    p = build_system_prompt(make_profile(), [])
    assert "Never invent topics" in p
    assert "leave the Focus column out" in p


def test_no_placeholders_left_over():
    assert "{{" not in build_system_prompt(make_profile(), [make_meeting("Mon", "09:00", "10:15")])


def test_meetings_sorted_by_day_then_time():
    block = format_meetings([
        make_meeting("Thu", "09:00", "10:15", "B"),
        make_meeting("Mon", "14:00", "15:15", "C"),
        make_meeting("Mon", "09:00", "10:15", "A", "Intro to A"),
    ])
    lines = block.splitlines()
    assert lines[0] == "- Mon 09:00–10:15: A (Intro to A)"
    assert lines[1].startswith("- Mon 14:00") and lines[2].startswith("- Thu")


def test_meetings_appear_in_prompt():
    prompt = build_system_prompt(make_profile(), [make_meeting("Tue", "12:30", "13:45", "CIS 4626")])
    assert "- Tue 12:30–13:45: CIS 4626" in prompt


def test_empty_meetings_has_explicit_fallback():
    assert "No class meetings on file" in build_system_prompt(make_profile(), [])


def test_missing_profile_fields_do_not_crash():
    p = make_profile(major=None, year=None, study_hours_week=None,
                     max_session_minutes=None, preferred_time=None)
    prompt = build_system_prompt(p, [])
    assert "Major: not specified" in prompt
    assert "{{" not in prompt


def test_unknown_placeholder_raises():
    with pytest.raises(KeyError):
        render_template("hello {{nope}}", {})


def test_template_keeps_required_output_sections():
    template = load_system_prompt_template()
    for heading in ("## Assessment", "## Weekly Schedule", "## Rationale", "## Risk to Watch"):
        assert heading in template