import pytest

from conftest import PROFILE


def test_create_profile_returns_201_and_id(client):
    r = client.post("/profiles", json=PROFILE)
    assert r.status_code == 201
    body = r.json()
    assert body["profile_id"] >= 1
    assert body["username"] == "aiden"
    assert body["year"] == 4 and body["preferred_time"] == 3


def test_duplicate_username_is_409(client, profile):
    assert client.post("/profiles", json=PROFILE).status_code == 409


def test_get_by_id_and_by_username(client, profile):
    pid = profile["profile_id"]
    r = client.get("/profiles/by-username/aiden")
    print(r.status_code, r.json())
    assert r.json()["profile_id"] == pid
    assert client.get(f"/profiles/{pid}").json()["username"] == "aiden"
    assert client.get("/profiles/by-username/aiden").json()["profile_id"] == pid


def test_get_missing_profile_is_404(client):
    assert client.get("/profiles/999").status_code == 404
    assert client.get("/profiles/by-username/nobody").status_code == 404


def test_list_profiles(client, profile):
    assert [p["username"] for p in client.get("/profiles").json()] == ["aiden"]


def test_patch_updates_only_given_fields(client, profile):
    r = client.patch(f"/profiles/{profile['profile_id']}", json={"major": "statistics"})
    assert r.status_code == 200
    assert r.json()["major"] == "statistics"
    assert r.json()["study_hours_week"] == PROFILE["study_hours_week"]


def test_patch_to_taken_username_is_409(client, profile):
    other = client.post("/profiles", json={**PROFILE, "username": "sean"}).json()
    r = client.patch(f"/profiles/{other['profile_id']}", json={"username": "aiden"})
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
        {"session_minutes": 0},
        {"username": ""},
    ],
)
def test_invalid_profile_fields_are_422(client, bad):
    assert client.post("/profiles", json={**PROFILE, **bad}).status_code == 422


def test_delete_profile(client, profile):
    pid = profile["profile_id"]
    assert client.delete(f"/profiles/{pid}").status_code == 204
    assert client.get(f"/profiles/{pid}").status_code == 404
    assert client.delete(f"/profiles/{pid}").status_code == 404