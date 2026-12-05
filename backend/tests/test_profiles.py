import pytest

from conftest import PASSWORD, PROFILE, SIGNUP, login, make_user, register


def test_create_profile_returns_201_and_id(client):
    r = client.post("/profiles", json=SIGNUP)
    assert r.status_code == 201
    body = r.json()
    assert body["profile_id"] >= 1
    assert body["username"] == "aiden"
    assert body["year"] == 4 and body["preferred_time"] == 3
    assert "password" not in body and "password_hash" not in body


def test_duplicate_username_is_409(client, profile):
    assert client.post("/profiles", json=SIGNUP).status_code == 409


def test_get_own_profile_by_id_and_me(client, profile):
    pid = profile["profile_id"]
    assert client.get(f"/profiles/{pid}").json()["username"] == "aiden"
    assert client.get("/auth/me").json()["profile_id"] == pid


def test_other_or_missing_profile_is_403(client, profile):
    other, _ = make_user(client, "sean")
    assert client.get(f"/profiles/{other['profile_id']}").status_code == 403
    assert client.get("/profiles/999").status_code == 403


def test_list_everyone_endpoints_are_gone(client, profile):
    # Removed with login: they exposed every student's data.
    assert client.get("/profiles").status_code == 405           # only POST (sign-up) remains
    assert client.get("/profiles/by-username/aiden").status_code == 404


def test_patch_updates_only_given_fields(client, profile):
    r = client.patch(f"/profiles/{profile['profile_id']}", json={"major": "statistics"})
    assert r.status_code == 200
    assert r.json()["major"] == "statistics"
    assert r.json()["study_hours_week"] == PROFILE["study_hours_week"]


def test_patch_to_taken_username_is_409(client, profile):
    register(client, "sean")
    r = client.patch(f"/profiles/{profile['profile_id']}", json={"username": "sean"})
    assert r.status_code == 409


def test_patch_null_is_rejected(client, profile):
    r = client.patch(f"/profiles/{profile['profile_id']}", json={"major": None})
    assert r.status_code == 422
    # and the stored value is untouched
    assert client.get(f"/profiles/{profile['profile_id']}").json()["major"] == "data science"


@pytest.mark.parametrize(
    "bad",
    [
        {"year": 9},
        {"preferred_time": 0},
        {"study_hours_week": -1},
        {"study_hours_week": 500},
        {"max_session_minutes": 0},
        {"session_length": "very long"},
        {"username": ""},
    ],
)
def test_invalid_profile_fields_are_422(client, bad):
    assert client.post("/profiles", json={**SIGNUP, **bad}).status_code == 422


def test_delete_profile(client, profile):
    pid = profile["profile_id"]
    assert client.delete(f"/profiles/{pid}").status_code == 204
    # the account and its login sessions are gone
    assert client.get(f"/profiles/{pid}").status_code == 401
    assert client.post("/auth/login", data={"username": "aiden", "password": PASSWORD}).status_code == 401

def test_session_length_defaults_to_medium_and_can_be_changed(client, profile):
    assert profile["session_length"] == "medium" and profile["max_session_minutes"] == 90
    pid = profile["profile_id"]
    r = client.patch(f"/profiles/{pid}", json={"session_length": "short", "max_session_minutes": 45})
    assert r.status_code == 200
    assert (r.json()["session_length"], r.json()["max_session_minutes"]) == ("short", 45)
