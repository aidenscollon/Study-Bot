import pytest

from conftest import MEETING, PROFILE, make_user
from database import db

# MEETING is Tue 12:30-13:45


def _post(client, pid, *meetings):
    return client.post(f"/profiles/{pid}/meetings", json=list(meetings))


def _at(day="Tue", start="12:30", end="13:45", code="CIS 6767"):
    return {**MEETING, "course_code": code, "meeting_day": day,
            "start_time": start, "end_time": end}


def _count(client, pid):
    return len(client.get(f"/profiles/{pid}/meetings").json())


# ---- create -------------------------------------------------------------

@pytest.mark.parametrize(
    "start,end",
    [
        ("12:30", "13:45"),  # identical
        ("13:00", "14:30"),  # starts inside
        ("11:30", "13:00"),  # ends inside
        ("12:00", "14:00"),  # contains the existing one
        ("12:45", "13:15"),  # inside the existing one
    ],
)
def test_create_overlapping_meeting_is_409(client, profile, start, end):
    pid = profile["profile_id"]
    _post(client, pid, MEETING)
    r = _post(client, pid, _at(start=start, end=end))
    assert r.status_code == 409
    assert "overlaps CIS 4626" in r.json()["detail"]
    assert _count(client, pid) == 1  # nothing was saved


@pytest.mark.parametrize("start,end", [("13:45", "15:00"), ("11:00", "12:30")])
def test_back_to_back_is_allowed(client, profile, start, end):
    pid = profile["profile_id"]
    _post(client, pid, MEETING)
    assert _post(client, pid, _at(start=start, end=end)).status_code == 201


def test_same_time_on_different_day_is_allowed(client, profile):
    pid = profile["profile_id"]
    _post(client, pid, MEETING)
    assert _post(client, pid, _at(day="Thu")).status_code == 201


def test_other_profiles_meetings_dont_count(client, profile):
    other, headers = make_user(client, "sean")
    _post(client, profile["profile_id"], MEETING)
    r = client.post(f"/profiles/{other['profile_id']}/meetings", json=[MEETING], headers=headers)
    assert r.status_code == 201


def test_overlap_inside_one_batch_is_409_and_saves_nothing(client, profile):
    pid = profile["profile_id"]
    r = _post(client, pid, _at(code="A"), _at(code="B", start="13:00", end="14:00"))
    assert r.status_code == 409
    assert _count(client, pid) == 0


# ---- update -------------------------------------------------------------

@pytest.fixture()
def two_meetings(client, profile):
    """Tue 12:30-13:45 (A) and Tue 14:00-15:15 (B)."""
    a, b = _post(client, profile["profile_id"],
                 _at(code="A"), _at(code="B", start="14:00", end="15:15")).json()
    return a, b


def _patch(client, meeting, **body):
    return client.patch(f"/meetings/{meeting['meeting_id']}", json=body)


def test_extending_end_into_next_class_is_409(client, two_meetings):
    a, _ = two_meetings
    r = _patch(client, a, end_time="14:30")
    assert r.status_code == 409 and "overlaps B" in r.json()["detail"]


def test_moving_start_back_into_previous_class_is_409(client, two_meetings):
    _, b = two_meetings
    assert _patch(client, b, start_time="13:30").status_code == 409


def test_moving_to_a_day_with_a_conflict_is_409(client, profile, two_meetings):
    a, _ = two_meetings
    c = _post(client, profile["profile_id"], _at(day="Wed", code="C")).json()[0]
    assert _patch(client, c, meeting_day="Tue").status_code == 409


def test_update_that_leaves_a_gap_is_ok(client, two_meetings):
    a, _ = two_meetings
    assert _patch(client, a, end_time="13:59").status_code == 200  # 1 min before B


def test_a_meeting_does_not_conflict_with_itself(client, two_meetings):
    a, _ = two_meetings
    assert _patch(client, a, start_time="12:35", end_time="13:40").status_code == 200


def test_failed_update_changes_nothing(client, profile, two_meetings):
    a, _ = two_meetings
    _patch(client, a, end_time="14:30")
    stored = client.get(f"/profiles/{profile['profile_id']}/meetings").json()[0]
    assert stored["end_time"] == "13:45"


def test_renaming_is_not_blocked_by_an_old_conflict(client, profile):
    """Legacy data can already overlap; fixing a name should still work."""
    pid = profile["profile_id"]
    db.insert_course_meetings(pid, [_at(code="A"), _at(code="B", start="13:00", end="14:00")])
    first = client.get(f"/profiles/{pid}/meetings").json()[0]
    assert _patch(client, first, course_name="Renamed").status_code == 200