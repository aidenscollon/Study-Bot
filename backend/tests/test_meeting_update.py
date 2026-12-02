import pytest

from conftest import MEETING


@pytest.fixture()
def meeting(client, profile):
    r = client.post(f"/profiles/{profile['profile_id']}/meetings", json=[MEETING])
    assert r.status_code == 201
    return r.json()[0]


def _patch(client, meeting, **body):
    return client.patch(f"/meetings/{meeting['meeting_id']}", json=body)


def test_fix_typo_in_end_time(client, profile):
    """The real case: a Friday class entered as 14:30-14:45 instead of 14:30-15:45."""
    bad = {**MEETING, "meeting_day": "Fri", "start_time": "14:30", "end_time": "14:45"}
    m = client.post(f"/profiles/{profile['profile_id']}/meetings", json=[bad]).json()[0]
    r = _patch(client, m, end_time="15:45")
    assert r.status_code == 200
    assert r.json()["end_time"] == "15:45" and r.json()["start_time"] == "14:30"


def test_patch_persists(client, profile, meeting):
    _patch(client, meeting, meeting_day="Wed")
    listed = client.get(f"/profiles/{profile['profile_id']}/meetings").json()
    assert listed[0]["meeting_day"] == "Wed"


def test_partial_update_leaves_other_fields_alone(client, meeting):
    r = _patch(client, meeting, course_code="CIS 9999")
    body = r.json()
    assert body["course_code"] == "CIS 9999"
    assert body["course_name"] == MEETING["course_name"]
    assert body["start_time"] == MEETING["start_time"]
    assert body["profile_id"] == meeting["profile_id"]


def test_empty_body_changes_nothing(client, meeting):
    r = _patch(client, meeting)
    assert r.status_code == 200 and r.json() == meeting


def test_null_clears_optional_course_name(client, meeting):
    r = _patch(client, meeting, course_name=None)
    assert r.status_code == 200 and r.json()["course_name"] is None


@pytest.mark.parametrize("field", ["course_code", "meeting_day", "start_time", "end_time"])
def test_null_for_required_field_is_422(client, meeting, field):
    assert _patch(client, meeting, **{field: None}).status_code == 422


def test_only_end_time_before_stored_start_is_422(client, meeting):
    # stored start is 12:30, so an end of 12:00 would be invalid
    assert _patch(client, meeting, end_time="12:00").status_code == 422


def test_only_start_time_after_stored_end_is_422(client, meeting):
    # stored end is 13:45
    assert _patch(client, meeting, start_time="14:00").status_code == 422


def test_both_times_inverted_is_422(client, meeting):
    assert _patch(client, meeting, start_time="15:00", end_time="14:00").status_code == 422


def test_moving_both_times_together_is_ok(client, meeting):
    r = _patch(client, meeting, start_time="16:00", end_time="17:15")
    assert r.status_code == 200
    assert (r.json()["start_time"], r.json()["end_time"]) == ("16:00", "17:15")


@pytest.mark.parametrize(
    "bad",
    [{"start_time": "8:00"}, {"end_time": "25:00"}, {"meeting_day": "Funday"}, {"course_code": ""}],
)
def test_invalid_values_are_422(client, meeting, bad):
    assert _patch(client, meeting, **bad).status_code == 422


def test_failed_patch_does_not_modify_the_meeting(client, profile, meeting):
    _patch(client, meeting, end_time="12:00")
    stored = client.get(f"/profiles/{profile['profile_id']}/meetings").json()[0]
    assert stored["end_time"] == MEETING["end_time"]


def test_patch_missing_meeting_is_404(client, profile):
    assert client.patch("/meetings/999", json={"meeting_day": "Mon"}).status_code == 404