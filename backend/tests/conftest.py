import os
import tempfile
from pathlib import Path

# Must be set BEFORE database.py is imported so tests never touch data/app.db.
os.environ["APP_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "test.db")

import pytest
from fastapi.testclient import TestClient

from database import db
from main import api
from models import Base

PROFILE = {
    "username": "aiden",
    "major": "data science",
    "year": 4,
    "study_hours_week": 15,
    "session_minutes": 90,
    "preferred_time": 3,
}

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


@pytest.fixture()
def client():
    return TestClient(api)


@pytest.fixture()
def profile(client):
    """An existing profile, as returned by the API."""
    r = client.post("/profiles", json=PROFILE)
    assert r.status_code == 201
    return r.json()