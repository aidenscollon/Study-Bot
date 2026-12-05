from datetime import date, timedelta

from sqlalchemy import create_engine, text

from conftest import make_user
from database import Database

EXAM = {"course_code": "CIS 4626", "title": "Midterm 2", "exam_date": "2026-12-10"}


def test_add_list_soonest_first_and_delete(client, profile):
    pid = profile["profile_id"]
    later = client.post(f"/profiles/{pid}/exams", json=EXAM)
    assert later.status_code == 201
    assert later.json() | {"exam_id": 0} == {**EXAM, "exam_id": 0, "profile_id": pid}
    sooner = client.post(f"/profiles/{pid}/exams",
                         json={"course_code": "MATH 3080", "exam_date": "2026-12-08"}).json()
    assert sooner["title"] is None

    listed = client.get(f"/profiles/{pid}/exams").json()
    assert [e["course_code"] for e in listed] == ["MATH 3080", "CIS 4626"]

    assert client.delete(f"/exams/{sooner['exam_id']}").status_code == 204
    assert [e["exam_id"] for e in client.get(f"/profiles/{pid}/exams").json()] == [later.json()["exam_id"]]


def test_blank_title_is_stored_as_none_and_bad_input_is_422(client, profile):
    pid = profile["profile_id"]
    assert client.post(f"/profiles/{pid}/exams", json={**EXAM, "title": "  "}).json()["title"] is None
    for bad in ({"exam_date": "next friday"}, {"exam_date": "2026-02-30"}, {"course_code": ""}):
        assert client.post(f"/profiles/{pid}/exams", json={**EXAM, **bad}).status_code == 422


def test_cannot_delete_another_students_exam(client, profile):
    other, headers = make_user(client, "sean")
    eid = client.post(f"/profiles/{other['profile_id']}/exams", json=EXAM, headers=headers).json()["exam_id"]
    assert client.delete(f"/exams/{eid}").status_code == 404
    assert len(client.get(f"/profiles/{other['profile_id']}/exams", headers=headers).json()) == 1


def test_schedule_system_prompt_lists_upcoming_exams(client, profile):
    pid = profile["profile_id"]
    soon = (date.today() + timedelta(days=30)).isoformat()
    client.post(f"/profiles/{pid}/exams", json={**EXAM, "exam_date": soon})
    client.post(f"/profiles/{pid}/exams", json={**EXAM, "title": "Quiz", "exam_date": "2000-01-03"})  # past
    prompt = client.get(f"/profiles/{pid}/system-prompt", params={"route": "schedule"}).json()["prompt"]
    assert f"{soon} (in " in prompt and "CIS 4626 Midterm 2" in prompt
    assert "Quiz" not in prompt


def test_deleting_a_profile_deletes_its_exams(client, profile):
    pid = profile["profile_id"]
    client.post(f"/profiles/{pid}/exams", json=EXAM)
    client.delete(f"/profiles/{pid}")
    other, headers = make_user(client, "sean")
    assert client.get(f"/profiles/{other['profile_id']}/exams", headers=headers).json() == []


def test_old_database_is_migrated_on_start(tmp_path):
    """A database made before this change: session_minutes, no session_length, no exams."""
    path = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{path}")
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE profiles (profile_id INTEGER PRIMARY KEY AUTOINCREMENT, username VARCHAR NOT NULL, "
            "major VARCHAR NOT NULL, year INTEGER NOT NULL, study_hours_week INTEGER NOT NULL, "
            "session_minutes INTEGER NOT NULL, preferred_time INTEGER NOT NULL, password_hash VARCHAR NOT NULL)"))
        conn.execute(text("INSERT INTO profiles VALUES (1, 'kay', 'Chemistry', 2, 18, 240, 1, '!')"))
    engine.dispose()

    Database(path)   # migrates
    Database(path)   # and running it again changes nothing

    with create_engine(f"sqlite:///{path}").connect() as conn:
        row = conn.execute(text("SELECT max_session_minutes, session_length FROM profiles")).one()
        assert tuple(row) == (240, "medium")  # the old length becomes the maximum
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "exams" in tables
