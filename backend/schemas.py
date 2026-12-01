from enum import IntEnum
from typing import Annotated, Any, Literal, Optional

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

class PreferredTimeOfDay(IntEnum):
    MORNING = 1
    AFTERNOON = 2
    EVENING = 3 
    NIGHT = 4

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
    session_minutes: int = Field(..., 
                                 ge=5,
                                 le=600,
                                 description='Preferred number of minutes per study session')
    preferred_time: PreferredTimeOfDay = Field(..., description='Preferred time to study (1 = Morning, 2 = Afternoon, 3 = Evening, 4 = Night)')

    model_config = ConfigDict(from_attributes=True, 
                              use_enum_values=True,
                              str_strip_whitespace=True)

class ProfileCreate(ProfileBase):
    pass 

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
    session_minutes: Optional[int] = Field(None, 
                                           ge=5,
                                           le=600,
                                           description='Preferred number of minutes per study session')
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
