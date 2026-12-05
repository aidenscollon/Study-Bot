"""SQLite access layer: engine/session setup plus a few dev helpers."""
import os
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from models import Base, CourseMeetingModel, ProfileModel

BASE_DIR = Path(__file__).resolve().parent

class Database(): 
    def __init__(self, db_path: str | Path | None = None) -> None:

        if db_path is None:
            db_path = os.getenv("APP_DB_PATH") or BASE_DIR / "data" / "app.db"
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
        )

        @event.listens_for(self.engine, "connect")
        def _enable_foreign_keys(dbapi_conn, _record) -> None:
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        self.SessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=self.engine
        )

        self.init_db()

    # def init_db(self) -> None:
    #     """Create tables that don't exist yet (never alters existing ones)."""
    #     Base.metadata.create_all(bind=self.engine)

    def init_db(self):
        Base.metadata.create_all(bind=self.engine)  # creates missing tables (e.g. exams)
        self._migrate()

        with self.engine.connect() as conn: 
            conn.execute(text("PRAGMA foreign_keys = ON; "))

    def _migrate(self) -> None:
        """Bring a database made by an older version up to date. create_all() adds missing
        tables but never changes existing ones, so column changes are applied here.
        Each step checks first, so this is safe to run on every start."""
        with self.engine.begin() as conn:
            columns = {row[1] for row in conn.execute(text("PRAGMA table_info(profiles)"))}
            # "Session length (minutes)" became "longest session": the old value is kept
            # as the new maximum.
            if "session_minutes" in columns and "max_session_minutes" not in columns:
                conn.execute(text(
                    "ALTER TABLE profiles RENAME COLUMN session_minutes TO max_session_minutes"))
            if "session_length" not in columns:
                conn.execute(text(
                    "ALTER TABLE profiles ADD COLUMN session_length VARCHAR NOT NULL DEFAULT 'medium'"))

    def get_session(self):
        return self.SessionLocal()

    def insert_profile(self, profile_data: dict):
        with self.get_session() as session: 
            db_profile = ProfileModel(**profile_data)
            session.add(db_profile)
            session.commit() 
            session.refresh(db_profile)
            return db_profile.profile_id 

    
    def insert_course_meetings(self, profile_id: int, courses: list[dict]) -> None:
        with self.get_session() as session:
            session.add_all(
                CourseMeetingModel(profile_id=profile_id, **course) for course in courses
            )
            session.commit()

    def display_all_profiles(self):
        with self.get_session() as session: 
            profiles = session.query(ProfileModel).all() 
            for p in profiles: 
                print((
                    p.profile_id, p.username, p.major,
                    p.year, p.study_hours_week,
                    p.max_session_minutes, p.session_length, p.preferred_time
                ))

    def display_all_meetings(self):
        with self.get_session() as session: 
            meetings = session.query(CourseMeetingModel).all() 
            for m in meetings:
                print((
                    m.meeting_id, m.profile_id, m.course_code,
                    m.course_name, m.meeting_day, m.start_time, m.end_time
                ))

    def _clear_profile_database(self):
        with self.get_session() as session: 
            session.query(ProfileModel).delete() 
            session.execute(text("DELETE FROM sqlite_sequence WHERE name='profiles';"))
            session.commit() 

    def _clear_meetings_database(self):
        with self.get_session() as session:
            session.query(CourseMeetingModel).delete() 
            session.commit() 
            session.execute(text("DELETE FROM sqlite_sequence WHERE name='course_meetings';"))
            session.commit() 

db = Database()

def get_db() -> Iterator[Session]:
    session = db.get_session()
    try:
        yield session
    finally:
        session.close()