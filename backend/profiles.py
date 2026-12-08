"""Profile and class-meeting endpoints: sign-up, the student's profile, and their weekly
class timetable (which schedules are built around).

Mounted in main.py with `api.include_router(profiles.router)`.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import ensure_owner, get_current_profile, hash_password, require_own_profile
from database import get_db
from knowledge_base import KnowledgeBase, get_knowledge_base
from models import CourseMeetingModel, ProfileModel
from schemas import (
    CourseMeeting,
    CourseMeetingCreate,
    CourseMeetingUpdate,
    Profile,
    ProfileCreate,
    ProfileUpdate,
)

router = APIRouter(tags=["profiles"])


def _raise_if_overlap(label: str, day: str, start: str, end: str, others) -> None:
    """409 if (day, start, end) overlaps any meeting in `others` on the same day.

    Back-to-back is fine (one ends at 13:45, the next starts at 13:45).
    Times are zero-padded "HH:MM", so string comparison orders them correctly.
    """
    for o in others:
        if o.meeting_day == day and start < o.end_time and end > o.start_time:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"{label} ({day} {start}–{end}) overlaps "
                f"{o.course_code} ({o.meeting_day} {o.start_time}–{o.end_time})",
            )


# --- Profiles ---
# There is no endpoint that lists every profile: students log in with POST /auth/login
# and read their own profile with GET /auth/me or GET /profiles/{id}.

@router.get("/profiles/{profile_id}", response_model=Profile)
def get_profile(profile: ProfileModel = Depends(require_own_profile)):
    return profile


@router.post("/profiles", response_model=Profile, status_code=status.HTTP_201_CREATED)
def create_profile(profile: ProfileCreate, db: Session = Depends(get_db)):
    """Sign up (no login needed). Then log in with POST /auth/login."""
    new_profile = ProfileModel(**profile.model_dump(exclude={"password"}),
                               password_hash=hash_password(profile.password))
    db.add(new_profile)
    try:
        db.commit()
    except IntegrityError:  # the username is UNIQUE
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    db.refresh(new_profile)
    return new_profile


@router.patch("/profiles/{profile_id}", response_model=Profile)
def update_profile(profile_update: ProfileUpdate,
                   profile: ProfileModel = Depends(require_own_profile),
                   db: Session = Depends(get_db)):
    # Only the fields the client sent. Explicit nulls are already rejected by ProfileUpdate.
    for key, value in profile_update.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    db.refresh(profile)
    return profile


@router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile: ProfileModel = Depends(require_own_profile),
                   db: Session = Depends(get_db),
                   kb: KnowledgeBase = Depends(get_knowledge_base)):
    """Delete the account and everything in it (the database cascades to classes, exams,
    conversations, documents and logins)."""
    if profile.documents:  # remove their course-material chunks from the vector store too
        kb.delete_profile(profile.profile_id)
    db.delete(profile)
    db.commit()


# --- Class meetings ---

@router.post("/profiles/{profile_id}/meetings", response_model=List[CourseMeeting],
             status_code=status.HTTP_201_CREATED)
def create_course_meetings(meetings: List[CourseMeetingCreate],
                           profile: ProfileModel = Depends(require_own_profile),
                           db: Session = Depends(get_db)):
    profile_id = profile.profile_id
    existing = db.scalars(
        select(CourseMeetingModel).where(CourseMeetingModel.profile_id == profile_id)
    ).all()

    db_meetings: list[CourseMeetingModel] = []
    for m in meetings:
        # compare against stored meetings and against earlier ones in this batch
        _raise_if_overlap(m.course_code, m.meeting_day, m.start_time, m.end_time,
                          [*existing, *db_meetings])
        db_meetings.append(CourseMeetingModel(profile_id=profile_id, **m.model_dump()))
    db.add_all(db_meetings)
    db.commit()
    for m in db_meetings:
        db.refresh(m)
    return db_meetings


@router.get("/profiles/{profile_id}/meetings", response_model=List[CourseMeeting])
def get_profile_meetings(profile: ProfileModel = Depends(require_own_profile),
                         db: Session = Depends(get_db)):
    statement = select(CourseMeetingModel).where(
        CourseMeetingModel.profile_id == profile.profile_id)
    return db.scalars(statement).all()


@router.patch("/meetings/{meeting_id}", response_model=CourseMeeting)
def update_course_meeting(meeting_id: int, update: CourseMeetingUpdate,
                          db: Session = Depends(get_db),
                          current: ProfileModel = Depends(get_current_profile)):
    meeting = ensure_owner(db.get(CourseMeetingModel, meeting_id), current, "Meeting")
    changes = update.model_dump(exclude_unset=True)

    new_start = changes.get("start_time", meeting.start_time)
    new_end = changes.get("end_time", meeting.end_time)
    if new_end <= new_start:
        raise HTTPException(422, "end_time must be after start_time")

    # Only re-check overlaps if the slot is moving; editing a name or code
    # shouldn't be blocked by an old conflict that was already in the data.
    if {"meeting_day", "start_time", "end_time"} & changes.keys():
        others = db.scalars(
            select(CourseMeetingModel).where(
                CourseMeetingModel.profile_id == meeting.profile_id,
                CourseMeetingModel.meeting_id != meeting.meeting_id,
            )
        ).all()
        _raise_if_overlap(
            changes.get("course_code", meeting.course_code),
            changes.get("meeting_day", meeting.meeting_day),
            new_start, new_end, others,
        )

    for key, value in changes.items():
        setattr(meeting, key, value)
    db.commit()
    db.refresh(meeting)
    return meeting


@router.delete("/meetings/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course_meeting(meeting_id: int, db: Session = Depends(get_db),
                          current: ProfileModel = Depends(get_current_profile)):
    meeting = ensure_owner(db.get(CourseMeetingModel, meeting_id), current, "Meeting")
    db.delete(meeting)
    db.commit()
