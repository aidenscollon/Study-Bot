from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import declarative_base, relationship

def _utcnow() -> datetime: 
    return datetime.now(timezone.utc)

Base = declarative_base() 

class ProfileModel(Base):
    __tablename__ = 'profiles'
    __table_args__ = {"sqlite_autoincrement" : True}

    profile_id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, nullable=False, unique=True, index=True)
    major = Column(String, nullable=False)
    year = Column(Integer, nullable=False)
    study_hours_week = Column(Integer, nullable=False)
    max_session_minutes = Column(Integer, nullable=False)  # the longest single session
    session_length = Column(String, nullable=False, default="medium")  # "short" | "medium" | "long"
    preferred_time = Column(Integer, nullable=False)
    # bcrypt hash. Default "!" is never a valid hash, so a profile created without a
    # password (e.g. by a script via database.insert_profile) simply cannot log in.
    # "!" is not a valid bcrypt hash, so no password matches it: a profile created outside
    # the API (e.g. database.insert_profile in tests) cannot log in.
    password_hash = Column(String, nullable=False, default="!")

    meetings = relationship(
        "CourseMeetingModel",
        back_populates="profile",
        cascade="all, delete-orphan"
    )

    conversations = relationship( 
        "ConversationModel",
        back_populates="profile",
        cascade="all, delete-orphan"
    )

    documents = relationship(
        "DocumentModel",
        back_populates="profile",
        cascade="all, delete-orphan"
    )
    sessions = relationship(
        "AuthSessionModel",
        back_populates="profile",
        cascade="all, delete-orphan"
    )
    exams = relationship(
        "ExamModel",
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="ExamModel.exam_date",
    )

class CourseMeetingModel(Base):
    __tablename__ = 'course_meetings'
    __table_args__ = {"sqlite_autoincrement": True}


    meeting_id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.profile_id", ondelete="CASCADE"), nullable=False)
    course_code = Column(String, nullable=False)
    course_name = Column(String, nullable=True)
    meeting_day = Column(String, nullable=False)
    start_time = Column(String, nullable=False)
    end_time = Column(String, nullable=False)

    profile = relationship(
        "ProfileModel", 
        back_populates="meetings"
    )
    
class ExamModel(Base):
    """An upcoming exam (or other dated assessment). Schedules weight study time toward it."""
    __tablename__ = "exams"
    __table_args__ = {"sqlite_autoincrement": True}

    exam_id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.profile_id", ondelete="CASCADE"),
                        nullable=False, index=True)
    course_code = Column(String, nullable=False)
    title = Column(String, nullable=True)  # e.g. "Midterm 2"; optional
    exam_date = Column(Date, nullable=False)

    profile = relationship("ProfileModel", back_populates="exams")


class ConversationModel(Base):
    """One chat thread. A student can have many (e.g. one per week or per topic)."""
    __tablename__ = "conversations"
    __table_args__ = {"sqlite_autoincrement": True}

    conversation_id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.profile_id", ondelete="CASCADE"),
                        nullable=False, index=True)
    title = Column(String, nullable=True)  # set from the first request if not given
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    updated_at = Column(DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)

    profile = relationship("ProfileModel", back_populates="conversations")
    messages = relationship(
        "MessageModel",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="MessageModel.message_id",
    )


class MessageModel(Base):
    """One turn. User and assistant turns are separate rows and always come in pairs:
    a pair is only saved after the LLM call succeeds, so history always alternates."""
    __tablename__ = "messages"
    __table_args__ = {"sqlite_autoincrement": True}

    message_id = Column(Integer, primary_key=True, autoincrement=True)
    conversation_id = Column(Integer, ForeignKey("conversations.conversation_id", ondelete="CASCADE"),
                             nullable=False, index=True)
    role = Column(String, nullable=False)        # "user" | "assistant"
    content = Column(Text, nullable=False)       # what the UI shows: the student's text / the reply
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    # user turns only
    route = Column(String, nullable=True)        # "schedule" | "course_question" | "study_advice"
    router = Column(String, nullable=True)       # who decided: "langchain" | "keyword" | "fallback"
    search_query = Column(Text, nullable=True)   # what the course materials were searched for
    prompt = Column(Text, nullable=True)         # the full user prompt sent (for the report/demo)

    # assistant turns only
    is_schedule = Column(Boolean, nullable=False, default=False)
    schedule_version = Column(Integer, nullable=True)  # 1, 2, 3... for replies containing a schedule
    model = Column(String, nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    thinking_tokens = Column(Integer, nullable=True)
    truncated = Column(Boolean, nullable=False, default=False)
    sources = Column(Text, nullable=True)        # JSON list of the excerpts given to the model (RAG)

    conversation = relationship("ConversationModel", back_populates="messages")


class DocumentModel(Base):
    """A course-material file a student uploaded. Its text lives in the vector store
    (knowledge_base.py) as chunks tagged with this document_id; this row is the index."""
    __tablename__ = "documents"
    __table_args__ = {"sqlite_autoincrement": True}

    document_id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.profile_id", ondelete="CASCADE"),
                        nullable=False, index=True)
    filename = Column(String, nullable=False)
    course_code = Column(String, nullable=True)
    pages = Column(Integer, nullable=False)
    chunks = Column(Integer, nullable=False)
    characters = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utcnow)

    profile = relationship("ProfileModel", back_populates="documents")


class AuthSessionModel(Base):
    """One login. Only a SHA-256 hash of the bearer token is stored (see auth.py)."""
    __tablename__ = "auth_sessions"
    __table_args__ = {"sqlite_autoincrement": True}

    session_id = Column(Integer, primary_key=True, autoincrement=True)
    profile_id = Column(Integer, ForeignKey("profiles.profile_id", ondelete="CASCADE"),
                        nullable=False, index=True)
    token_hash = Column(String, nullable=False, unique=True, index=True)
    created_at = Column(DateTime, nullable=False, default=_utcnow)
    expires_at = Column(DateTime, nullable=False)

    profile = relationship("ProfileModel", back_populates="sessions")
