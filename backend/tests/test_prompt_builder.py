from types import SimpleNamespace

import pytest

from prompt_builder import (
    build_system_prompt,
    format_meetings,
    load_system_prompt_template,
    render_template,
)


def make_profile(**overrides):
    base = dict(username="aiden", major="data science", year=4,
                study_hours_week=15, session_minutes=90, preferred_time=3)
    return SimpleNamespace(**{**base, **overrides})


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
    assert "about 10 sessions" in build_system_prompt(make_profile(), [])  # 15h*60/90
    assert "about 6 sessions" in build_system_prompt(
        make_profile(study_hours_week=6, session_minutes=60), [])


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
                     session_minutes=None, preferred_time=None)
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