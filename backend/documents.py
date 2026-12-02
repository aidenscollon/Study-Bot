"""Course-material endpoints: upload, list and delete the files RAG searches.

Mounted in main.py with `api.include_router(documents.router)`. Uploads are multipart
form data (a file plus an optional course_code), which FastAPI needs `python-multipart`
for.
"""
import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from auth import ensure_owner, get_current_profile, require_own_profile
from database import get_db
from knowledge_base import (
    MAX_UPLOAD_BYTES,
    KnowledgeBase,
    UnsupportedDocumentError,
    extract_pages,
    get_knowledge_base,
)
from models import DocumentModel, ProfileModel
from schemas import Document

log = logging.getLogger(__name__)

router = APIRouter(tags=["documents"])


@router.post("/profiles/{profile_id}/documents",
             response_model=Document,
             status_code=status.HTTP_201_CREATED)
def upload_document(profile_id: int,
                          file: UploadFile = File(..., description="PDF, .txt or .md, up to 10 MB"),
                          course_code: Optional[str] = Form(None, max_length=20,
                                                           description="e.g. CIS 4626 (optional)"),
                          db: Session = Depends(get_db),
                          _: ProfileModel = Depends(require_own_profile),  # auth before anything else
                          kb: KnowledgeBase = Depends(get_knowledge_base)):
    """Upload lecture notes, slides or a syllabus. The text is chunked, embedded and
    stored so the tutor can retrieve and cite it. 422 for an unsupported or empty file.

    A plain `def` (not async) on purpose: embedding is a slow, blocking API call, and
    FastAPI runs sync endpoints in a worker thread so other requests are not held up."""
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    filename = (file.filename or "upload").strip()
    try:
        pages = extract_pages(filename, data)
    except UnsupportedDocumentError as e:
        raise HTTPException(422, str(e))

    document = DocumentModel(
        profile_id=profile_id,
        filename=filename,
        course_code=(course_code or "").strip() or None,
        pages=len(pages),
        chunks=0,
        characters=sum(len(text) for _, text in pages),
    )
    db.add(document)
    db.flush()  # assigns document_id, which every chunk is tagged with

    try:
        document.chunks = kb.add_document(
            profile_id=profile_id, document_id=document.document_id,
            filename=filename, course_code=document.course_code, pages=pages)
    except Exception:
        # Embedding API problems are LLMErrors, turned into 429/500/503 by main.py.
        document_id = document.document_id
        db.rollback()
        try:  # don't leave half a document in the vector store
            kb.delete_document(document_id)
        except Exception:
            log.exception("Could not clean up chunks of failed upload %s", document_id)
        raise
    db.commit()
    db.refresh(document)
    return document


@router.get("/profiles/{profile_id}/documents",
            response_model=List[Document])
def list_documents(profile_id: int, db: Session = Depends(get_db),
                   _: ProfileModel = Depends(require_own_profile)):
    return db.scalars(
        select(DocumentModel)
        .where(DocumentModel.profile_id == profile_id)
        .order_by(DocumentModel.document_id)
    ).all()


@router.delete("/documents/{document_id}",
               status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int,
                    db: Session = Depends(get_db),
                    current: ProfileModel = Depends(get_current_profile),  # auth before anything else
                    kb: KnowledgeBase = Depends(get_knowledge_base)):
    document = ensure_owner(db.get(DocumentModel, document_id), current, "Document")
    kb.delete_document(document_id)  # vector store first: if this fails, the row stays
    db.delete(document)
    db.commit()
