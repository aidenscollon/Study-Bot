"""The evaluation's automatic checks must be right, or the report's numbers are wrong."""
from pathlib import Path

import pytest

from checks import check_citations, check_phrases, check_schedule, cited_numbers, parse_schedule

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
FEW_SHOT_MEETINGS = [
    {"course_code": "BIO 301", "meeting_day": d, "start_time": "09:00", "end_time": "10:15"} for d in ("Mon", "Wed")
] + [
    {"course_code": "CHEM 220", "meeting_day": d, "start_time": "13:00", "end_time": "14:15"} for d in ("Tue", "Thu")
]


def statuses(checks):
    return {c.name: c.status for c in checks}


def table(*rows, total=None):
    body = "\n".join(f"| {d} | {s} | {e} | {m} | focus |" for d, s, e, m in rows)
    text = f"## Weekly Schedule\n\n| Day | Start | End | Minutes | Focus |\n| --- | --- | --- | --- | --- |\n{body}\n"
    return text + (f"\nTotal: {total}\n" if total else "")


@pytest.mark.parametrize("example", ["few_shot_example.md", "few_shot_example_exam.md"])
def test_the_prompts_own_few_shot_examples_pass_every_rule(example):
    text = (PROMPTS / example).read_text()
    checks = check_schedule(text, FEW_SHOT_MEETINGS, session_max=90, target_minutes=360)
    assert all(c.status == "pass" for c in checks), [c for c in checks if c.status != "pass"]


def test_parses_rows_with_bold_days_and_full_day_names():
    rows = parse_schedule("| **Monday** | 9:00 | 10:00 | 60 | Review |\n| Tue | 18:00 | 19:30 | 90 | Lab |")
    assert [(r.day, r.start, r.end, r.length) for r in rows] == [
        ("Mon", "09:00", "10:00", 60), ("Tue", "18:00", "19:30", 90)]


def test_each_hard_rule_is_caught():
    meetings = [{"course_code": "CIS 4626", "meeting_day": "Tue", "start_time": "12:30", "end_time": "13:45"}]
    reply = table(("Tue", "13:50", "15:00", 70),     # inside the 15-min buffer after class
                  ("Wed", "05:00", "06:00", 60),     # before 06:00
                  ("Thu", "10:00", "12:30", 150),    # over the 120-min cap
                  ("Fri", "10:00", "11:00", 45),     # wrong Minutes column
                  total="5 h 0 min across 4 sessions.")
    s = statuses(check_schedule(reply, meetings, session_max=120, target_minutes=300))
    assert s["no clash with classes (incl. 15-min buffer)"] == "fail"
    assert s["nothing before 06:00"] == "fail"
    assert s["no session over 120 min"] == "fail"
    assert s["Minutes column matches times"] == "fail"
    assert s["'Total:' line matches the rows"] == "fail"   # rows add up to 340


def test_overlaps_fail_but_a_short_gap_is_only_a_warning():
    reply = table(("Mon", "09:00", "10:00", 60), ("Mon", "09:30", "10:30", 60), ("Mon", "10:35", "11:00", 25),
                  total="2 h 25 min across 3 sessions.")
    s = statuses(check_schedule(reply, [], session_max=60, target_minutes=145))
    assert s["sessions don't overlap each other"] == "fail"
    assert s["at least 10 min between sessions"] == "warn"


def test_missing_total_line_and_far_off_target():
    s = statuses(check_schedule(table(("Mon", "09:00", "10:00", 60)), [], session_max=60, target_minutes=600))
    assert s["'Total:' line matches the rows"] == "fail"
    assert s["total within 30 min of target"] == "warn"


def test_no_table_is_a_single_failure():
    assert statuses(check_schedule("Here is some advice.", [], 60, 300)) == {"schedule table": "fail"}


@pytest.mark.parametrize("text, expected", [
    ("as shown [Source 1].", {1}),
    ("[Source 1, Source 2] and [Source 3]", {1, 2, 3}),
    ("[Sources 1 and 2]", {1, 2}),
    ("[Source 2, 4]", {2, 4}),
    ("no citations here", set()),
])
def test_citation_parsing(text, expected):
    assert cited_numbers(text) == expected


def test_citations_must_point_to_real_sources():
    s = statuses(check_citations("A [Source 1] and B [Source 5].", n_sources=3, expect_citations=True))
    assert s == {"citations point to real sources": "fail", "cites the uploaded materials": "pass"}
    s = statuses(check_citations("No sources used.", n_sources=3, expect_citations=True))
    assert s["cites the uploaded materials"] == "fail"
    s = statuses(check_citations("Made up [Source 1].", n_sources=0, expect_citations=False))
    assert s["no citations without sources"] == "fail"


def test_phrase_check_passes_or_asks_for_review():
    assert check_phrases("Tuples are IMMUTABLE.", ["immutable"], "x").status == "pass"
    assert check_phrases("Tuples cannot change.", ["immutable"], "x").status == "review"


def test_parses_rows_without_a_focus_column():
    reply = ("| Day | Start | End | Minutes |\n| --- | --- | --- | --- |\n"
             "| Mon | 10:30 | 11:30 | 60 |\n| Tue | 08:30 | 09:45 | 75 |\n")
    rows = parse_schedule(reply)
    assert [(r.day, r.length, r.focus) for r in rows] == [("Mon", 60, ""), ("Tue", 75, "")]


def test_invented_focus_is_caught_and_open_or_missing_focus_passes():
    from checks import check_no_invented_focus
    invented = "## Weekly Schedule\n| Mon | 10:00 | 11:00 | 60 | CHEM 4331: titration curves |\n"
    assert check_no_invented_focus(invented).status == "fail"
    asked = ("| Mon | 10:00 | 11:00 | 60 | Open |\n| Tue | 10:00 | 10:45 | 45 |\n"
             "## Risk to Watch\nX.\n\nWhat do you want to cover this week?")
    assert check_no_invented_focus(asked).status == "pass"
    assert check_no_invented_focus("| Mon | 10:00 | 11:00 | 60 |\n## Risk to Watch\nX.").status == "warn"


def test_identical_session_lengths_are_flagged():
    same = table(("Mon", "10:00", "11:00", 60), ("Tue", "10:00", "11:00", 60), ("Wed", "10:00", "11:00", 60))
    check = next(c for c in check_schedule(same, [], session_max=90, target_minutes=180)
                 if c.name == "session lengths vary")
    assert check.status == "warn"
