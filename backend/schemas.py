import json
from enum import IntEnum
from typing import Annotated, Any, Literal, Optional
from datetime import date, datetime, timezone
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator, model_validator


# ============================ PROFILES ============================

class PreferredTimeOfDay(IntEnum):
    MORNING = 1
    AFTERNOON = 2
    EVENING = 3 
    NIGHT = 4

# How long most sessions should be. The ranges are in prompt_builder.SESSION_LENGTHS.
SessionLength = Literal["short", "medium", "long"]

class Year(IntEnum):
    FRESHMAN = 1
    SOPHOMORE = 2
    JUNIOR = 3
    SENIOR = 4
    GRADUATE = 5 

class ProfileBase(BaseModel):
    username: str = Field(..., 
                          min_length=1, 
                          max_length=50,
                          description='Profile username')
    major: str = Field(..., 
                       min_length=1,
                       max_length=100, 
                       description='User major')
    year: Year = Field(..., description='Year of student (1 = Freshman, ..., 5 = Graduate)')
    study_hours_week: int = Field(..., 
                                ge=0,
                                le=168,
                                description='Preferred number of study hours per week')
    max_session_minutes: int = Field(...,
                                     ge=5,
                                     le=600,
                                     description='The longest a single study session may be, in minutes')
    session_length: SessionLength = Field('medium',
                                          description='Preferred session length: short, medium or long '
                                                      '(see prompt_builder.SESSION_LENGTHS)')
    preferred_time: PreferredTimeOfDay = Field(..., description='Preferred time to study (1 = Morning, 2 = Afternoon, 3 = Evening, 4 = Night)')

    model_config = ConfigDict(from_attributes=True, 
                              use_enum_values=True,
                              str_strip_whitespace=True)

Password = Annotated[
    str,
    # Never trim a password: "  secret" and "secret" are different passwords.
    StringConstraints(strip_whitespace=False),
    Field(min_length=8, max_length=72, description="8 to 72 characters"),
]


class ProfileCreate(ProfileBase):
    """Sign-up: the profile fields plus a password (hashed, never stored or returned)."""
    password: Password

    @field_validator("password")
    @classmethod
    def _fits_bcrypt(cls, value: str) -> str:
        # bcrypt only accepts 72 *bytes*; accented letters and emoji take 2-4 bytes each.
        if len(value.encode("utf-8")) > 72:
            raise ValueError("password is too long (max 72 bytes)")
        return value


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    profile_id: int
    expires_at: "UTCDateTime"

class Profile(ProfileBase):
    profile_id: int = Field(..., description='Unique identifier of a profile')

class ProfileUpdate(BaseModel):
    username: Optional[str] = Field(None,
                                    min_length=1,
                                    max_length=50, 
                                    description='Profile username')
    major: Optional[str] = Field(None, 
                                min_length=1,
                                max_length=100,
                                description='User major')
    year: Optional[Year] = Field(None, description='Year of student (Freshman, Sophomore, Junior, Senior, Graduate)')
    study_hours_week: Optional[int] = Field(None, 
                                            ge=0,
                                            le=168,
                                            description='Preferred number of study hours per week')
    max_session_minutes: Optional[int] = Field(None,
                                               ge=5,
                                               le=600,
                                               description='The longest a single study session may be, in minutes')
    session_length: Optional[SessionLength] = Field(None, description='short, medium or long')
    preferred_time: Optional[PreferredTimeOfDay] = Field(None, description='Preferred time to study (Morning, Afternoon, Evening, Night)')
    
    model_config = ConfigDict(from_attributes=True,
                              use_enum_values=True,
                              str_strip_whitespace=True)

    @model_validator(mode="after")
    def no_explicit_nulls(self):
        # Every profile field is required, so an explicit null is a client error (422),
        # not something to ignore silently. Leaving a field out still means "unchanged".
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self

# ============================ EXAMS ============================

class ExamCreate(BaseModel):
    course_code: str = Field(..., min_length=1, max_length=20, examples=["CIS 4626"])
    title: Optional[str] = Field(None, max_length=100, examples=["Midterm 2"],
                                 description="What it is, e.g. 'Midterm 2' or 'Final project due'")
    exam_date: date = Field(..., description="YYYY-MM-DD")

    model_config = ConfigDict(str_strip_whitespace=True)

    @field_validator("title")
    @classmethod
    def _blank_title_is_none(cls, value: Optional[str]) -> Optional[str]:
        return value or None


class Exam(ExamCreate):
    exam_id: int
    profile_id: int

    model_config = ConfigDict(from_attributes=True)


# ============================ COURSE MEETINGS ============================

_DAY_ALIASES = {
    "mon": "Mon", "monday": "Mon",
    "tue": "Tue", "tues": "Tue", "tuesday": "Tue",
    "wed": "Wed", "wednesday": "Wed",
    "thu": "Thu", "thur": "Thu", "thurs": "Thu", "thursday": "Thu",
    "fri": "Fri", "friday": "Fri",
    "sat": "Sat", "saturday": "Sat",
    "sun": "Sun", "sunday": "Sun",
}


def _normalize_day(value: Any) -> Any:
    """Accept 'mon', 'MON', 'Monday', ' monday ' etc. and store the canonical 'Mon'.
    Anything unrecognized is passed through so the Literal check rejects it with a 422."""
    if isinstance(value, str):
        return _DAY_ALIASES.get(value.strip().lower(), value)
    return value


Day = Annotated[
    Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    BeforeValidator(_normalize_day),
]
TimeStr = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["10:00"])]


class CourseMeetingBase(BaseModel):
    course_code: str = Field(..., 
                            min_length=1, 
                            max_length=20,
                            description="Course code")
    course_name: Optional[str] = Field(None, 
                                       max_length=100, 
                                       description="Full name of the course")
    meeting_day: Day = Field(..., description="Day of the week (Mon, Tue...)")
    start_time: TimeStr = Field(..., description="Start time 24h HH:MM (ex: 10:00)")
    end_time: TimeStr = Field(..., description="End time 24h HH:MM (ex: 13:30)")

    model_config = ConfigDict(from_attributes=True,
                              str_strip_whitespace=True)

    @model_validator(mode="after")
    def end_after_start(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self 
    
class CourseMeetingCreate(CourseMeetingBase):
    pass

class CourseMeetingUpdate(BaseModel):
    course_code: Optional[str] = Field(None, min_length=1, max_length=20)
    course_name: Optional[str] = Field(None, max_length=100)  # null clears it
    meeting_day: Optional[Day] = None
    start_time: Optional[TimeStr] = None
    end_time: Optional[TimeStr] = None

    model_config = ConfigDict(str_strip_whitespace=True)

    @model_validator(mode="after")
    def check_update(self):
        # An explicit null is only allowed for the optional course_name.
        for name in ("course_code", "meeting_day", "start_time", "end_time"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        # If both times are sent, check them against each other here;
        # if only one is sent, the endpoint checks it against the stored value.
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self

class CourseMeeting(CourseMeetingBase):
    meeting_id: int = Field(..., description="Unique identifier for the meeting")
    profile_id: int = Field(..., description="Foreign key linking to the profile")

# ============================ CONVERSATIONS ============================
Route = Literal["schedule", "course_question", "study_advice"]

def _as_utc(value: datetime) -> datetime:
    """SQLite drops the time zone, so stored times come back naive. They are UTC
    (models._utcnow), so say so; otherwise the API sends "01:27:44" with no zone and
    a browser shows it in local time, hours off."""
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


UTCDateTime = Annotated[datetime, AfterValidator(_as_utc)]

class ConversationCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=100,
                                 description="Optional; defaults to the first request")

    model_config = ConfigDict(str_strip_whitespace=True)


class ConversationUpdate(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)

    model_config = ConfigDict(str_strip_whitespace=True)


class Conversation(BaseModel):
    conversation_id: int
    profile_id: int
    title: Optional[str]
    created_at: UTCDateTime
    updated_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    message_id: int
    conversation_id: int
    role: Literal["user", "assistant"]
    content: str = Field(..., description="Text to display: the student's request or the reply (Markdown)")
    created_at: UTCDateTime
    # user turns
    route: Optional[Route] = Field(None, description="Which pipeline handled the request")
    router: Optional[Literal["langchain", "keyword", "fallback"]] = Field(
        None, description="Which router chose the route (fallback = LangChain router failed)")
    search_query: Optional[str] = Field(
        None, description="What the course materials were searched for (course questions)")
    prompt: Optional[str] = Field(None, description="The full user prompt that was sent to the model")
    # assistant turns
    is_schedule: bool = False
    schedule_version: Optional[int] = Field(None, description="1, 2, 3... for replies that contain a schedule")
    model: Optional[str] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    thinking_tokens: Optional[int] = None
    truncated: bool = False
    grounding: Optional["GroundingOut"] = Field(
        None, description="Course questions: is the reply backed by the student's materials?")
    sources: list["Source"] = Field(
        default_factory=list, description="Course-material excerpts the reply could cite as [Source N]")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("sources", mode="before")
    @classmethod
    def _sources_from_json(cls, value: Any) -> Any:
        # Stored as a JSON string in the messages table.
        if value is None:
            return []
        return json.loads(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def _add_grounding(self):
        # Computed from the stored reply and sources, so it needs no database column.
        if self.role == "assistant" and self.grounding is None:
            from grounding import assess

            result = assess(self.content, self.sources)
            if result is not None:
                self.grounding = GroundingOut(**result.__dict__)
        return self


class Source(BaseModel):
    n: int = Field(..., description="The N in [Source N] as cited in the reply")
    document_id: int
    filename: str
    page: Optional[int] = None
    course_code: Optional[str] = None
    snippet: str = Field(..., description="The start of the excerpt, for display")
    relevance: Optional[float] = Field(
        None, description="Cosine similarity of the excerpt to the search query (1.0 = same meaning)")


class GroundingOut(BaseModel):
    """Live signals for course-question replies (see grounding.py)."""
    status: Literal["grounded", "weak_retrieval", "uncited", "invalid_citations"]
    note: str = Field(..., description="A sentence the front end can show the student")
    cited: list[int] = Field(default_factory=list, description="Source numbers the reply cites")
    invalid_citations: list[int] = Field(default_factory=list,
                                         description="Cited numbers that match no source")
    top_relevance: Optional[float] = Field(None, description="Relevance of the best excerpt")
    threshold: float = Field(..., description="Below this, retrieval counts as weak")


Message.model_rebuild()


class ConversationDetail(Conversation):
    messages: list[Message]


class MessageCreate(BaseModel):
    # The real limit (2000 after normalization) is enforced by sanitize_request;
    # this cap just stops absurd payloads before any work is done.
    content: str = Field(..., min_length=1, max_length=10_000)


class TurnResponse(BaseModel):
    user_message: Message
    assistant_message: Message


# ============================ DOCUMENTS (course materials for RAG) ============================

class Document(BaseModel):
    document_id: int
    profile_id: int
    filename: str
    course_code: Optional[str] = None
    pages: int = Field(..., description="Pages with extractable text")
    chunks: int = Field(..., description="Chunks stored in the vector database")
    characters: int
    created_at: UTCDateTime

    model_config = ConfigDict(from_attributes=True)


Token.model_rebuild()


class SystemPrompt(BaseModel):
    """The system prompt a route uses, built from the profile as it is now."""
    route: Route
    template: str = Field(..., description="The prompts/*.md file it is built from")
    prompt: str
