"""User authentication: passwords, login tokens, and "is this yours?" checks.

How it works
  - Sign up:  POST /profiles with the profile fields plus a password. The password is
              hashed with bcrypt (salted, deliberately slow); the plain text is never stored.
  - Log in:   POST /auth/login with username + password (OAuth2 form fields, so the
              "Authorize" button in /docs works). Returns a random bearer token.
  - Use it:   send `Authorization: Bearer <token>` with every other request.
  - Log out:  POST /auth/logout revokes the token.

Tokens are random strings (secrets.token_urlsafe), not JWTs. The database stores only a
SHA-256 hash of each token, so a leaked database does not leak usable tokens, and a
token can be revoked at any time by deleting its row. Tokens expire after
AUTH_TOKEN_TTL_HOURS (default 168 = 7 days).

Authorization: every endpoint works only on the logged-in student's own data.
  - /profiles/{profile_id}/...  -> 403 if profile_id is not you (require_own_profile)
  - /meetings/{id}, /conversations/{id}, /documents/{id} -> 404 if it belongs to someone
    else, the same answer as "does not exist", so ids of other students' data leak nothing.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from database import get_db
from models import AuthSessionModel, ProfileModel
from schemas import Profile, Token

DEFAULT_TOKEN_TTL_HOURS = 168
BCRYPT_MAX_BYTES = 72  # bcrypt ignores (v5: rejects) anything longer

# Stored for profiles created outside the API (e.g. database.insert_profile in scripts):
# not a valid bcrypt hash, so no password can ever match it. Such accounts cannot log in.
UNUSABLE_PASSWORD = "!"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

router = APIRouter(prefix="/auth", tags=["auth"])


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------

def _bcrypt_rounds() -> int:
    """Work factor: each +1 doubles the time to hash (and to brute-force). 12 is the
    library default. The test suite sets BCRYPT_ROUNDS=4 so hundreds of sign-ups stay fast."""
    try:
        return min(max(int(os.getenv("BCRYPT_ROUNDS", "12")), 4), 16)
    except ValueError:
        return 12


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=_bcrypt_rounds())
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), (password_hash or "").encode("ascii"))
    except ValueError:  # unusable/garbled hash, or an over-long password
        return False


# Checked against when the username does not exist, so a wrong username takes as long
# as a wrong password and response times don't reveal which usernames are registered.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------

def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _utcnow() -> datetime:
    # Naive UTC, matching how SQLite gives DateTime values back.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _ttl() -> timedelta:
    raw = os.getenv("AUTH_TOKEN_TTL_HOURS", "").strip()
    try:
        hours = float(raw) if raw else DEFAULT_TOKEN_TTL_HOURS
    except ValueError:
        hours = DEFAULT_TOKEN_TTL_HOURS
    return timedelta(hours=max(hours, 0.01))


def issue_token(db: Session, profile: ProfileModel) -> tuple[str, datetime]:
    """Create a session; returns (token, expires_at). Also clears this student's
    expired sessions so the table doesn't grow forever."""
    now = _utcnow()
    db.execute(delete(AuthSessionModel).where(
        AuthSessionModel.profile_id == profile.profile_id,
        AuthSessionModel.expires_at <= now))
    token = secrets.token_urlsafe(32)
    expires_at = now + _ttl()
    db.add(AuthSessionModel(profile_id=profile.profile_id, token_hash=_token_hash(token),
                            created_at=now, expires_at=expires_at))
    db.commit()
    return token, expires_at


_UNAUTHORIZED = HTTPException(
    status.HTTP_401_UNAUTHORIZED,
    "Not logged in, or your session has expired. Please log in again.",
    headers={"WWW-Authenticate": "Bearer"},
)


def _session_for(db: Session, token: str) -> AuthSessionModel:
    session = db.scalar(select(AuthSessionModel).where(
        AuthSessionModel.token_hash == _token_hash(token)))
    if session is None or session.expires_at <= _utcnow():
        raise _UNAUTHORIZED
    return session


# ---------------------------------------------------------------------------
# Dependencies used by the other routers
# ---------------------------------------------------------------------------

def get_current_profile(token: str = Depends(oauth2_scheme),
                        db: Session = Depends(get_db)) -> ProfileModel:
    """The logged-in student. 401 if the token is missing, unknown or expired."""
    return _session_for(db, token).profile


def require_own_profile(profile_id: int,
                        current: ProfileModel = Depends(get_current_profile)) -> ProfileModel:
    """For /profiles/{profile_id}/... routes: the path must name the logged-in student."""
    if profile_id != current.profile_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only access your own profile")
    return current


def ensure_owner(obj, current: ProfileModel, what: str):
    """404 unless obj exists and belongs to the logged-in student."""
    if obj is None or obj.profile_id != current.profile_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} not found")
    return obj


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/login", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """Log in with username and password (form fields). Returns a bearer token."""
    profile = db.scalar(select(ProfileModel).where(ProfileModel.username == form.username.strip()))
    if profile is None:
        verify_password(form.password, _DUMMY_HASH)  # same cost as a real check
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password",
                            headers={"WWW-Authenticate": "Bearer"})
    if not verify_password(form.password, profile.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect username or password",
                            headers={"WWW-Authenticate": "Bearer"})
    token, expires_at = issue_token(db, profile)
    return Token(access_token=token, token_type="bearer",
                 profile_id=profile.profile_id, expires_at=expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    """Revoke the token used for this request."""
    db.delete(_session_for(db, token))
    db.commit()


@router.get("/me", response_model=Profile)
def me(current: ProfileModel = Depends(get_current_profile)):
    """The logged-in student's profile (e.g. to reload it after a page refresh)."""
    return current
