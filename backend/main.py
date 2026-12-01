# Run: uvicorn main:api --reload --port 9999
import os
from typing import List

from dotenv import load_dotenv

load_dotenv()  # must run before 'database' is imported (it reads APP_DB_PATH)

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import CourseMeetingModel, ProfileModel
from schemas import (
    CourseMeeting,
    CourseMeetingCreate,
    CourseMeetingUpdate, 
    Profile,
    ProfileCreate,
    ProfileUpdate,
)

api = FastAPI(title="Study Assistant API")

api.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")],
    allow_methods=["*"],
    allow_headers=["*"],
)

# GET, POST, PUT, DELETE
# POST create new element
# PUT update existing element 

def _get_profile_or_404(db: Session, 
                        profile_id: int) -> ProfileModel:
    profile = db.get(ProfileModel, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return profile

@api.get('/profiles', 
         response_model=List[Profile])
def get_profiles(db: Session = Depends(get_db)):
    return db.scalars(select(ProfileModel))

@api.get("/profiles/by-username/{username}",
         response_model=Profile)
def get_profile_by_username(username: str,
                            db: Session = Depends(get_db)):
    profile = db.scalar(select(ProfileModel).where(ProfileModel.username == username))
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found")
    return profile

@api.get("/profiles/{profile_id}", 
         response_model=Profile)
def get_profile(profile_id: int, db: Session = Depends(get_db)):
    return _get_profile_or_404(db, profile_id)



@api.post('/profiles', 
          response_model=Profile,
          status_code=status.HTTP_201_CREATED)
def create_profile(profile: ProfileCreate, db: Session = Depends(get_db)):
    new_profile = ProfileModel(**profile.model_dump()) 
    db.add(new_profile)
    try: 
        db.commit() 
    except IntegrityError: # existing profile will be caught by UNIQUE constraint
        db.rollback() 
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Username already taken")
    db.refresh(new_profile)
    return new_profile
    

@api.patch('/profiles/{profile_id}', 
           response_model=Profile)
def update_profile(profile_id: int, 
                   profile_update: ProfileUpdate, 
                   db: Session = Depends(get_db)):
    profile = _get_profile_or_404(db, profile_id)

    # exclude_none: an explicit null must not wipe a field the API requires
    for key, value in profile_update.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(profile, key, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")
    db.refresh(profile)
    return profile
    

@api.delete('/profiles/{profile_id}',
            status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: int, 
                   db: Session = Depends(get_db)):
    db.delete(_get_profile_or_404(db, profile_id))

    db.commit() 

@api.post('/profiles/{profile_id}/meetings', 
          response_model=List[CourseMeeting],
          status_code=status.HTTP_201_CREATED)
def create_course_meetings(profile_id: int, 
                           meetings: List[CourseMeetingCreate], 
                           db: Session = Depends(get_db)):
    _get_profile_or_404(db, profile_id)

    db_meetings = [
        CourseMeetingModel(profile_id=profile_id, **m.model_dump()) for m in meetings
    ]
    db.add_all(db_meetings)
    db.commit()
    for m in db_meetings:
        db.refresh(m)
    return db_meetings

@api.patch("/meetings/{meeting_id}", response_model=CourseMeeting)
def update_course_meeting(
    meeting_id: int, update: CourseMeetingUpdate, db: Session = Depends(get_db)
):
    meeting = db.get(CourseMeetingModel, meeting_id)
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")

    changes = update.model_dump(exclude_unset=True)

    new_start = changes.get("start_time", meeting.start_time)
    new_end = changes.get("end_time", meeting.end_time)
    if new_end <= new_start:
        raise HTTPException(422, "end_time must be after start_time")

    for key, value in changes.items():
        setattr(meeting, key, value)
    db.commit()
    db.refresh(meeting)
    return meeting


@api.get('/profiles/{profile_id}/meetings', 
         response_model=List[CourseMeeting])
def get_profile_meetings(profile_id: int, db: Session = Depends(get_db)):
    
    _get_profile_or_404(db, profile_id)
    statement = select(CourseMeetingModel).where(CourseMeetingModel.profile_id == profile_id)

    return db.scalars(statement).all()


@api.get('/meetings', 
         response_model=List[CourseMeeting])
def get_all_meetings(db: Session = Depends(get_db)):
    return db.scalars(select(CourseMeetingModel)).all()


@api.delete('/meetings/{meeting_id}',
            status_code=status.HTTP_204_NO_CONTENT)
def delete_course_meeting(meeting_id: int, db: Session = Depends(get_db)):
    meeting = db.get(CourseMeetingModel, meeting_id)

    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found")

    db.delete(meeting)
    db.commit()
