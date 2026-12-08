"""The FastAPI app: loads .env, sets up CORS and error handling, and mounts the routers.

Run: uvicorn main:api --reload --port 9999

Each router owns one area of the API:
    auth.py           login, logout, the current student
    profiles.py       sign-up, profile and class-meeting endpoints
    exams.py          exam dates
    documents.py      course-material uploads (RAG)
    conversations.py  conversations and chat messages
"""
import logging
import os

from dotenv import load_dotenv

load_dotenv()  # must run before 'database' is imported (it reads APP_DB_PATH)

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import auth
import conversations
import documents
import exams
import profiles
from llm import LLMError

api = FastAPI(title="Study Assistant API")

api.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")],
    allow_methods=["*"],
    allow_headers=["*"],
)

api.include_router(auth.router)
api.include_router(profiles.router)
api.include_router(exams.router)
api.include_router(documents.router)
api.include_router(conversations.router)


@api.exception_handler(LLMError)
def _llm_error(request: Request, exc: LLMError) -> JSONResponse:
    """Any AI failure (bad config, rate limit, outage, safety block), wherever it is
    raised, becomes its status code plus a friendly message. Details go to the log only."""
    logging.getLogger("llm").warning("%s %s -> %r", request.method, request.url.path, exc)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.user_message})
