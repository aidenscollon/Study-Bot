import os
import tempfile
from pathlib import Path

# Must be set BEFORE database.py is imported so tests never touch data/app.db.
os.environ["APP_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")
# Cheapest bcrypt setting, so each test's sign-up and login takes milliseconds, not ~0.5 s.
os.environ["BCRYPT_ROUNDS"] = "4"

import pytest
from fastapi.testclient import TestClient

from langchain_core.embeddings import DeterministicFakeEmbedding

from database import db
from knowledge_base import KnowledgeBase, get_knowledge_base
from main import api
from models import Base
from routing import KeywordRouter, get_router

PROFILE = {
    "username": "aiden",
    "major": "data science",
    "year": 4,
    "study_hours_week": 15,
    "max_session_minutes": 90,
    "preferred_time": 3,
}

PASSWORD = "correct-horse-42"

# What POST /profiles (sign-up) takes: the profile fields plus a password.
SIGNUP = {**PROFILE, "password": PASSWORD}

MEETING = {
    "course_code": "CIS 4626",
    "course_name": "Intro to Deep Learning and LLMs",
    "meeting_day": "Tue",
    "start_time": "12:30",
    "end_time": "13:45",
}


@pytest.fixture(autouse=True)
def fresh_db():
    """Empty tables before every test so tests can't affect each other."""
    Base.metadata.drop_all(db.engine)
    Base.metadata.create_all(db.engine)


@pytest.fixture(autouse=True)
def offline_ai(tmp_path):
    """Keep every test offline, even when .env holds a real Gemini key (main.py loads it):
    the keyword router instead of the LangChain one, and a knowledge base with fake,
    deterministic embeddings in a fresh temp folder. Yields that knowledge base."""
    kb = KnowledgeBase(DeterministicFakeEmbedding(size=64), tmp_path / "chroma")
    api.dependency_overrides[get_router] = KeywordRouter
    api.dependency_overrides[get_knowledge_base] = lambda: kb
    yield kb
    api.dependency_overrides.pop(get_router, None)
    api.dependency_overrides.pop(get_knowledge_base, None)


@pytest.fixture()
def client():
    return TestClient(api)


def register(client, username="aiden", **overrides) -> dict:
    """Sign up a student through the API; returns the profile JSON. Does not log in."""
    r = client.post("/profiles", json={**SIGNUP, "username": username, **overrides})
    assert r.status_code == 201, r.text
    return r.json()


def login(client, username="aiden", password=PASSWORD) -> dict:
    """Log in; returns the Authorization header to send with requests."""
    r = client.post("/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def make_user(client, username) -> tuple[dict, dict]:
    """A second student: (profile, auth headers). Pass headers=... to act as them;
    the client's own default headers stay logged in as the main test student."""
    profile = register(client, username)
    return profile, login(client, username)


@pytest.fixture()
def profile(client):
    """An existing profile, as returned by the API, with `client` logged in as it:
    every request the client makes sends this student's bearer token."""
    created = register(client)
    client.headers.update(login(client))
    return created

def make_pdf(pages: list[str]) -> bytes:
    """A minimal valid PDF with one line of text per page ("" = a blank page).
    Lets the tests exercise real PDF extraction without a PDF-writing library."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    font = 3 + 2 * len(pages)
    for i, text in enumerate(pages):
        objs.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                     f"/Resources << /Font << /F1 {font} 0 R >> >> /Contents {4 + 2 * i} 0 R >>").encode())
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
        objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out
