"""Authentication (sign-up, login, tokens) and authorization (only your own data)."""
from datetime import timedelta

import bcrypt
import pytest

import auth
from conftest import MEETING, PASSWORD, PROFILE, SIGNUP, login, make_user, register
from database import db
from main import api
from models import AuthSessionModel, ProfileModel


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# --- sign-up and passwords -------------------------------------------------------

def test_password_is_stored_only_as_a_bcrypt_hash(client):
    register(client)
    with db.get_session() as s:
        stored = s.query(ProfileModel).one().password_hash
    assert stored != PASSWORD and stored.startswith("$2")
    assert bcrypt.checkpw(PASSWORD.encode(), stored.encode())


@pytest.mark.parametrize("password", ["short", "", "x" * 73, "é" * 37])  # é = 2 bytes -> 74 bytes
def test_bad_passwords_are_422(client, password):
    assert client.post("/profiles", json={**SIGNUP, "password": password}).status_code == 422


def test_password_is_required_to_sign_up(client):
    assert client.post("/profiles", json=PROFILE).status_code == 422


def test_password_whitespace_is_kept(client):
    register(client, password="  spaced out  ")
    assert client.post("/auth/login", data={"username": "aiden", "password": "  spaced out  "}).status_code == 200
    assert client.post("/auth/login", data={"username": "aiden", "password": "spaced out"}).status_code == 401


# --- login / logout / me -----------------------------------------------------------

def test_login_returns_a_bearer_token(client):
    created = register(client)
    r = client.post("/auth/login", data={"username": "aiden", "password": PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and len(body["access_token"]) >= 40
    assert body["profile_id"] == created["profile_id"] and body["expires_at"].endswith("Z")
    assert client.get("/auth/me", headers=bearer(body["access_token"])).json()["username"] == "aiden"


@pytest.mark.parametrize("username, password", [("aiden", "wrong-password"), ("nobody", PASSWORD),
                                                ("Aiden", PASSWORD)])
def test_wrong_credentials_are_401_with_the_same_message(client, username, password):
    register(client)
    r = client.post("/auth/login", data={"username": username, "password": password})
    assert r.status_code == 401
    assert r.json()["detail"] == "Incorrect username or password"  # doesn't reveal which was wrong


def test_token_is_stored_only_as_a_hash(client):
    register(client)
    token = login(client)["Authorization"].split()[1]
    with db.get_session() as s:
        stored = s.query(AuthSessionModel).one().token_hash
    assert token not in stored and len(stored) == 64


def test_logout_revokes_only_that_token(client):
    register(client)
    phone, laptop = login(client), login(client)
    assert client.post("/auth/logout", headers=phone).status_code == 204
    assert client.get("/auth/me", headers=phone).status_code == 401
    assert client.get("/auth/me", headers=laptop).status_code == 200


@pytest.mark.parametrize("headers", [{}, bearer("not-a-real-token"), {"Authorization": "Basic abc"}])
def test_missing_or_bad_token_is_401(client, headers):
    register(client)
    r = client.get("/auth/me", headers=headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_401(client, monkeypatch):
    register(client)
    headers = login(client)
    real_now = auth._utcnow
    monkeypatch.setattr(auth, "_utcnow", lambda: real_now() + timedelta(hours=auth.DEFAULT_TOKEN_TTL_HOURS + 1))
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_token_lifetime_comes_from_env(client, monkeypatch):
    monkeypatch.setenv("AUTH_TOKEN_TTL_HOURS", "1")
    register(client)
    headers = login(client)
    real_now = auth._utcnow
    monkeypatch.setattr(auth, "_utcnow", lambda: real_now() + timedelta(hours=2))
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_expired_sessions_are_cleaned_up_at_next_login(client, monkeypatch):
    register(client)
    login(client)
    real_now = auth._utcnow
    monkeypatch.setattr(auth, "_utcnow", lambda: real_now() + timedelta(days=30))
    login(client)
    with db.get_session() as s:
        assert s.query(AuthSessionModel).count() == 1


def test_profile_created_outside_the_api_cannot_log_in(client):
    db.insert_profile(PROFILE)  # dev helper: no password -> unusable hash "!"
    r = client.post("/auth/login", data={"username": "aiden", "password": "!"})
    assert r.status_code == 401


# --- every protected endpoint ------------------------------------------------------
# (method, path, json body). {pid}, {mid}, {cid}, {did}, {eid} are filled from a second student's
# real data, so "as another student" tests hit things that exist but aren't yours.

EXAM = {"course_code": "CIS 4626", "title": "Midterm", "exam_date": "2026-12-10"}

ENDPOINTS = [
    ("GET", "/auth/me", None),
    ("POST", "/auth/logout", None),
    ("GET", "/profiles/{pid}", None),
    ("PATCH", "/profiles/{pid}", {"major": "hacked"}),
    ("DELETE", "/profiles/{pid}", None),
    ("POST", "/profiles/{pid}/meetings", [MEETING]),
    ("GET", "/profiles/{pid}/meetings", None),
    ("PATCH", "/meetings/{mid}", {"course_code": "HACKED"}),
    ("DELETE", "/meetings/{mid}", None),
    ("POST", "/profiles/{pid}/conversations", None),
    ("GET", "/profiles/{pid}/conversations", None),
    ("GET", "/conversations/{cid}", None),
    ("PATCH", "/conversations/{cid}", {"title": "hacked"}),
    ("DELETE", "/conversations/{cid}", None),
    ("POST", "/conversations/{cid}/messages", {"content": "hi"}),
    ("GET", "/profiles/{pid}/documents", None),
    ("DELETE", "/documents/{did}", None),
    ("GET", "/profiles/{pid}/system-prompt", None),
    ("POST", "/profiles/{pid}/exams", EXAM),
    ("GET", "/profiles/{pid}/exams", None),
    ("DELETE", "/exams/{eid}", None),
]


@pytest.fixture()
def victim(client):
    """A second student, 'sean', with one of everything."""
    profile, headers = make_user(client, "sean")
    pid = profile["profile_id"]
    mid = client.post(f"/profiles/{pid}/meetings", json=[MEETING], headers=headers).json()[0]["meeting_id"]
    cid = client.post(f"/profiles/{pid}/conversations", headers=headers).json()["conversation_id"]
    did = client.post(f"/profiles/{pid}/documents", headers=headers,
                      files={"file": ("notes.txt", b"Sean's private notes.")}).json()["document_id"]
    eid = client.post(f"/profiles/{pid}/exams", json=EXAM, headers=headers).json()["exam_id"]
    return {"pid": pid, "mid": mid, "cid": cid, "did": did, "eid": eid, "headers": headers}


def call(client, method, path, body, ids, headers=None):
    return client.request(method, path.format(**ids), json=body, headers=headers)


def test_every_endpoint_except_signup_and_login_requires_a_token(client, victim):
    anonymous = {"Authorization": ""}
    for method, path, body in ENDPOINTS:
        r = call(client, method, path, body, victim, headers=anonymous)
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"
    r = client.post(f"/profiles/{victim['pid']}/documents", headers=anonymous,
                    files={"file": ("x.txt", b"x")})
    assert r.status_code == 401


def test_endpoint_list_covers_the_whole_api():
    """If someone adds an endpoint, this fails until it is added to ENDPOINTS above."""
    public = {("POST", "/profiles"), ("POST", "/auth/login")}
    listed = {(m, p) for m, p, _ in ENDPOINTS} | {("POST", "/profiles/{pid}/documents")}
    actual = set()
    for path, ops in api.openapi()["paths"].items():
        normalized = (path.replace("{profile_id}", "{pid}").replace("{meeting_id}", "{mid}")
                      .replace("{conversation_id}", "{cid}").replace("{document_id}", "{did}")
                      .replace("{exam_id}", "{eid}"))
        actual |= {(m.upper(), normalized) for m in ops}
    assert actual - public == listed


def test_another_students_data_is_off_limits(client, profile, victim):
    """Logged in as 'aiden', try every endpoint on 'sean''s real ids."""
    for method, path, body in ENDPOINTS:
        if path.startswith("/auth"):
            continue
        r = call(client, method, path, body, victim)
        expected = 403 if path.startswith("/profiles/{pid}") else 404
        assert r.status_code == expected, f"{method} {path} -> {r.status_code}"
    r = client.post(f"/profiles/{victim['pid']}/documents", files={"file": ("x.txt", b"x")})
    assert r.status_code == 403

    # ...and nothing of sean's changed
    h = victim["headers"]
    assert client.get(f"/profiles/{victim['pid']}", headers=h).json()["major"] == "data science"
    assert client.get(f"/profiles/{victim['pid']}/meetings", headers=h).json()[0]["course_code"] == "CIS 4626"
    assert client.get(f"/conversations/{victim['cid']}", headers=h).json()["title"] is None
    assert len(client.get(f"/profiles/{victim['pid']}/documents", headers=h).json()) == 1


def test_deleting_a_profile_ends_its_sessions(client, profile):
    second_device = login(client)
    client.delete(f"/profiles/{profile['profile_id']}")
    assert client.get("/auth/me", headers=second_device).status_code == 401
    with db.get_session() as s:
        assert s.query(AuthSessionModel).count() == 0
