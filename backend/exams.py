"""Exam endpoints: the dated exams (and other deadlines) schedules plan toward.

Mounted in main.py with `api.include_router(exams.router)`. The schedule system prompt
lists the upcoming ones, with days-until computed in code (prompt_builder.format_exams).
"""
from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import ensure_owner, get_current_profile, require_own_profile
from database import get_db
from models import ExamModel, ProfileModel
from schemas import Exam, ExamCreate

router = APIRouter(tags=["exams"])


@router.post("/profiles/{profile_id}/exams", response_model=Exam,
             status_code=status.HTTP_201_CREATED)
def create_exam(exam: ExamCreate, profile: ProfileModel = Depends(require_own_profile),
                db: Session = Depends(get_db)):
    row = ExamModel(profile_id=profile.profile_id, **exam.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get("/profiles/{profile_id}/exams", response_model=List[Exam])
def list_exams(profile: ProfileModel = Depends(require_own_profile),
               db: Session = Depends(get_db)):
    """All of this student's exams, soonest first (past ones included, so they can be deleted)."""
    return db.scalars(
        select(ExamModel)
        .where(ExamModel.profile_id == profile.profile_id)
        .order_by(ExamModel.exam_date, ExamModel.exam_id)
    ).all()


@router.delete("/exams/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam(exam_id: int, db: Session = Depends(get_db),
                current: ProfileModel = Depends(get_current_profile)):
    exam = ensure_owner(db.get(ExamModel, exam_id), current, "Exam")
    db.delete(exam)
    db.commit()
