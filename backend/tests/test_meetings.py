import pytest
from sqlalchemy import text

from conftest import MEETING, PROFILE, make_user
from database import db
from models import CourseMeetingModel


def _post(client, pid, *meetings):
    return client.post(f"/profiles/{pid}/meetings", json=list(meetings))


def test_create_and_list_meetings(client, profile):
    pid = profile["profile_id"]
    r = _post(client, pid, MEETING, {**MEETING, "meeting_day": "Thu"})
    assert r.status_code == 201
    assert [m["meeting_day"] for m in r.json()] == ["Tue", "Thu"]
    assert all(m["profile_id"] == pid for m in r.json())

    listed = client.get(f"/profiles/{pid}/meetings").json()
    assert len(listed) == 2


def test_meetings_for_another_profile_are_403(client, profile):
    other, _ = make_user(client, "sean")
    for pid in (other["profile_id"], 999):
        assert _post(client, pid, MEETING).status_code == 403
        assert client.get(f"/profiles/{pid}/meetings").status_code == 403


@pytest.mark.parametrize(
    "bad",
    [
        {"start_time": "25:99"},
        {"start_time": "nonsense"},
        {"start_time": "8:00"},                          # must be zero-padded
        {"start_time": "14:00", "end_time": "13:00"},    # ends before it starts
        {"start_time": "10:00", "end_time": "10:00"},    # zero length
        {"meeting_day": "Funday"},
    ],
)
def test_invalid_meetings_are_422(client, profile, bad):
    assert _post(client, profile["profile_id"], {**MEETING, **bad}).status_code == 422


def test_one_bad_meeting_rejects_whole_batch(client, profile):
    pid = profile["profile_id"]
    r = _post(client, pid, MEETING, {**MEETING, "start_time": "nope"})
    assert r.status_code == 422
    assert client.get(f"/profiles/{pid}/meetings").json() == []


def test_delete_meeting(client, profile):
    m = _post(client, profile["profile_id"], MEETING).json()[0]
    assert client.delete(f"/meetings/{m['meeting_id']}").status_code == 204
    assert client.delete(f"/meetings/{m['meeting_id']}").status_code == 404


def test_deleting_profile_deletes_its_meetings(client, profile):
    pid = profile["profile_id"]
    _post(client, pid, MEETING)
    client.delete(f"/profiles/{pid}")
    with db.get_session() as s:
        assert s.query(CourseMeetingModel).count() == 0


# ---- database.py regressions ------------------------------------------------

def test_insert_course_meetings_helper_works():
    """Regression: used to raise TypeError (append() with keyword args)."""
    pid = db.insert_profile(PROFILE)
    db.insert_course_meetings(pid, [MEETING])
    with db.get_session() as s:
        assert s.execute(text("SELECT COUNT(*) FROM course_meetings")).scalar() == 1


def test_foreign_keys_enforced_on_every_connection():
    for _ in range(3):
        with db.engine.connect() as conn:
            assert conn.execute(text("PRAGMA foreign_keys")).scalar() == 1


def test_bulk_clear_cascades_at_db_level():
    """A bulk delete skips the ORM cascade, so this only passes with FK pragma on."""
    pid = db.insert_profile(PROFILE)
    db.insert_course_meetings(pid, [MEETING])
    db._clear_profile_database()
    with db.get_session() as s:
        assert s.execute(text("SELECT COUNT(*) FROM course_meetings")).scalar() == 0
        assert s.execute(text("SELECT COUNT(*) FROM profiles")).scalar() == 0


def test_clear_helpers_reset_ids():
    db.insert_profile(PROFILE)
    db._clear_profile_database()
    assert db.insert_profile(PROFILE) == 1