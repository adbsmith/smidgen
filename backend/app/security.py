"""Passwords, sign-in sessions, API tokens, and limits on guessing them."""
import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Optional

import bcrypt
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db, utcnow
from .models import ApiToken, User, UserSession

SESSION_COOKIE = "smidgen_session"
SESSION_LENGTH = timedelta(days=90)

# bcrypt only uses a password's first 72 bytes, so longer ones are refused
# rather than silently cut
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72


def check_new_password(password: str) -> None:
    """Raise an error that says what's wrong, if a password can't be used."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise HTTPException(422, f"Use at least {MIN_PASSWORD_LENGTH} characters for the password.")
    if len(password.encode()) > MAX_PASSWORD_BYTES:
        raise HTTPException(422, "That password is too long. Use 72 characters or fewer.")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode("ascii")


# Checked when a username doesn't exist, so that takes as long as a wrong
# password and doesn't give away which usernames are real
_UNUSED_HASH = hash_password(secrets.token_urlsafe(16))


def verify_password(password: str, password_hash: Optional[str]) -> bool:
    matches = bcrypt.checkpw(password.encode()[:MAX_PASSWORD_BYTES], (password_hash or _UNUSED_HASH).encode("ascii"))
    return matches and password_hash is not None


def hash_token(token: str) -> str:
    """Tokens are long and random, so a fast hash is enough to keep them safe."""
    return hashlib.sha256(token.encode()).hexdigest()


# --- Sign-in sessions ---

def start_session(db: Session, request: Request, response: Response, user: User) -> None:
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=hash_token(token), user_id=user.id, expires_at=utcnow() + SESSION_LENGTH))
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LENGTH.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.force_https or request.url.scheme == "https",
        path="/",
    )


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        session = db.get(UserSession, hash_token(token))
        if session:
            db.delete(session)
    response.delete_cookie(SESSION_COOKIE, path="/")


def require_app_request(request: Request) -> None:
    """
    Refuse changes that another website tries to make with someone's cookie.

    The front end sends this header with every change. A page on another site
    can't: browsers ask this server for permission first, and it never gives it.
    That's why it doesn't matter what the header says.
    """
    changes_something = request.method not in ("GET", "HEAD", "OPTIONS")
    if changes_something and not request.headers.get("X-Requested-With"):
        raise HTTPException(403, "This request didn't come from the app.")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """The signed-in person, or a 401 error."""
    require_app_request(request)
    token = request.cookies.get(SESSION_COOKIE)
    session = db.get(UserSession, hash_token(token)) if token else None
    if session is None:
        raise HTTPException(401, "Sign in to continue.")
    now = utcnow()
    if session.expires_at <= now:
        db.delete(session)
        db.commit()
        raise HTTPException(401, "You've been signed out. Sign in again to continue.")
    # Keep people who use the app signed in, without a write on every request
    if session.expires_at - now < SESSION_LENGTH - timedelta(days=1):
        session.expires_at = now + SESSION_LENGTH
        db.commit()
    return db.get(User, session.user_id)


def current_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "Only an admin can do that.")
    return user


# --- API tokens, for phones ---

def new_api_token() -> str:
    return "sm_" + secrets.token_urlsafe(32)


def token_from(request: Request) -> Optional[str]:
    """The token in the Authorization or X-API-Key header, whichever the sending app can set."""
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() == "bearer" and value.strip():
        return value.strip()
    # Some apps only let you fill in the header's value, so accept it bare too
    if scheme and not value:
        return scheme
    return request.headers.get("X-API-Key", "").strip() or None


def api_token(request: Request, db: Session = Depends(get_db)) -> ApiToken:
    """The API token a phone sent, or a 401 error."""
    limiter = rate_limits["token"]
    limiter.check(client_address(request))
    token = token_from(request)
    found = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(token))) if token else None
    if found is None:
        limiter.record(client_address(request))
        raise HTTPException(401, "That key isn't valid. Copy it again, or set up the phone again in Settings.")
    return found


# --- Limits on guessing ---

class RateLimiter:
    """Allows so many failures per client in a time window. Kept in memory, for one server process."""

    def __init__(self, attempts: int, seconds: int):
        self.attempts = attempts
        self.seconds = seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _recent(self, client: str) -> deque[float]:
        failures = self._failures[client]
        cutoff = time.monotonic() - self.seconds
        while failures and failures[0] < cutoff:
            failures.popleft()
        return failures

    def check(self, client: str) -> None:
        recent = self._recent(client)
        if not recent:
            self._failures.pop(client, None)
        elif len(recent) >= self.attempts:
            wait = max(1, int(recent[0] + self.seconds - time.monotonic()))
            minutes = -(-wait // 60)
            raise HTTPException(
                429,
                f"Too many attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
                headers={"Retry-After": str(wait)},
            )

    def record(self, client: str) -> None:
        self._recent(client).append(time.monotonic())

    def clear(self) -> None:
        self._failures.clear()


rate_limits = {
    "sign_in": RateLimiter(attempts=10, seconds=15 * 60),
    "token": RateLimiter(attempts=30, seconds=15 * 60),
    # AI apps registering themselves. Each one counts, so nobody can fill the database with them.
    "register": RateLimiter(attempts=20, seconds=60 * 60),
}


def client_address(request: Request) -> str:
    """Who's asking. Behind a reverse proxy, uvicorn works this out; see FORWARDED_ALLOW_IPS."""
    return request.client.host if request.client else "unknown"
