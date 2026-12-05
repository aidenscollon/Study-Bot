"""Conversation endpoints: create/list/read/rename/delete threads, and send a message.

Mounted in main.py with `api.include_router(conversations.router)`.
"""
import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

import chat
from auth import ensure_owner, get_current_profile, require_own_profile
from database import get_db
from knowledge_base import KnowledgeBase, get_knowledge_base
from llm import LLMClient, LLMError, get_llm
from models import ConversationModel, ProfileModel
from routing import RequestRouter, Route, get_router
from schemas import (
    Conversation,
    ConversationCreate,
    ConversationDetail,
    ConversationUpdate,
    MessageCreate,
    TurnResponse,
    SystemPrompt,
)

log = logging.getLogger(__name__)

router = APIRouter(tags=["conversations"])


def _get_conversation_or_404(db: Session, conversation_id: int,
                             current: ProfileModel) -> ConversationModel:
    """The conversation, if it exists AND belongs to the logged-in student; else 404."""
    return ensure_owner(db.get(ConversationModel, conversation_id), current, "Conversation")


@router.post("/profiles/{profile_id}/conversations",
             response_model=Conversation,
             status_code=status.HTTP_201_CREATED)
def create_conversation(profile_id: int,
                        body: ConversationCreate | None = None,
                        db: Session = Depends(get_db),
                        _: ProfileModel = Depends(require_own_profile)):
    conversation = ConversationModel(profile_id=profile_id,
                                     title=(body.title or None) if body else None)
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/profiles/{profile_id}/conversations",
            response_model=List[Conversation])
def list_conversations(profile_id: int, db: Session = Depends(get_db),
                       _: ProfileModel = Depends(require_own_profile)):
    """Most recently active first."""
    return db.scalars(
        select(ConversationModel)
        .where(ConversationModel.profile_id == profile_id)
        .order_by(ConversationModel.updated_at.desc(), ConversationModel.conversation_id.desc())
    ).all()


@router.get("/conversations/{conversation_id}",
            response_model=ConversationDetail)
def get_conversation(conversation_id: int, db: Session = Depends(get_db),
                     current: ProfileModel = Depends(get_current_profile)):
    """The thread with all its messages, oldest first."""
    return _get_conversation_or_404(db, conversation_id, current)


@router.patch("/conversations/{conversation_id}",
              response_model=Conversation)
def rename_conversation(conversation_id: int, body: ConversationUpdate,
                        db: Session = Depends(get_db),
                        current: ProfileModel = Depends(get_current_profile)):
    conversation = _get_conversation_or_404(db, conversation_id, current)
    conversation.title = body.title
    db.commit()
    db.refresh(conversation)
    return conversation


@router.delete("/conversations/{conversation_id}",
               status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db),
                        current: ProfileModel = Depends(get_current_profile)):
    db.delete(_get_conversation_or_404(db, conversation_id, current))
    db.commit()


def _owned_conversation(conversation_id: int, db: Session = Depends(get_db),
                        current: ProfileModel = Depends(get_current_profile)) -> ConversationModel:
    return _get_conversation_or_404(db, conversation_id, current)


@router.post("/conversations/{conversation_id}/messages",
             response_model=TurnResponse,
             status_code=status.HTTP_201_CREATED)
def send_message(conversation_id: int,
                 body: MessageCreate,
                 db: Session = Depends(get_db),
                 # Before the AI dependencies on purpose: FastAPI resolves dependencies in
                 # order, so a missing login (401) or someone else's conversation (404) is
                 # rejected before any AI client is built or could fail.
                 conversation: ConversationModel = Depends(_owned_conversation),
                 llm: LLMClient = Depends(get_llm),
                 request_router: RequestRouter = Depends(get_router),
                 kb: KnowledgeBase = Depends(get_knowledge_base)):
    """Send the student's message; returns the saved request and the AI reply.

    Errors: 422 bad message or blocked by the AI's safety filter, 429 AI rate limit,
    502/503 AI failure. On any error nothing is saved, so the client can resend.
    """
    try:
        turn = chat.send_message(db, conversation, body.content, llm, request_router, kb)
    except ValueError as e:
        db.rollback()
        raise HTTPException(422, str(e))
    except LLMError as e:
        db.rollback()
        log.warning("LLM call failed for conversation %s: %r", conversation_id, e)
        raise HTTPException(e.status_code, e.user_message)
    return TurnResponse(user_message=turn.user_message, assistant_message=turn.assistant_message)


@router.get("/profiles/{profile_id}/system-prompt",
            response_model=SystemPrompt)
def get_system_prompt(route: Route, profile: ProfileModel = Depends(require_own_profile)):
    """The system prompt for a route (schedule, course_question or study_advice), built
    from the student's profile and classes as they are now, exactly as chat.py builds it.

    System prompts are rebuilt on every message rather than stored, so a message sent
    before the profile was last edited used a version with the older values. Used by the
    front end's prompt inspector (and handy for the report)."""
    return SystemPrompt(route=route, template=chat.SYSTEM_PROMPTS[route],
                        prompt=chat.system_prompt_for(route, profile, profile.meetings))
