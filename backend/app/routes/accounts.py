"""Signing in, passwords, and who has an account."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import __version__
from ..config import settings
from ..db import get_db
from ..models import User, UserSession
from ..profiles import get_profile
from ..schemas import ChangePassword, NewPassword, NewUser, SignIn, UserChange
from ..security import (
    check_new_password,
    client_address,
    current_admin,
    current_user,
    end_session,
    hash_password,
    rate_limits,
    require_app_request,
    start_session,
    verify_password,
)
from ..sources.usda import foods_state

router = APIRouter(prefix="/api", tags=["accounts"])


def describe_user(user: User) -> dict[str, Any]:
    return {"id": user.id, "username": user.username, "is_admin": user.is_admin}


def find_user(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.lower()))


@router.get("/session")
def session(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """What the app needs to know when it opens, whether or not someone is signed in."""
    try:
        user = current_user(request, db)
    except HTTPException:
        user = None
    result: dict[str, Any] = {
        "setup_needed": not db.scalar(select(func.count(User.id))),
        "version": __version__,
        "released": settings.released,
        "user": None,
    }
    if user:
        profile = get_profile(db, user)
        db.commit()
        result |= {
            "user": describe_user(user),
            "welcomed": profile.welcomed,
            "units": profile.units,
            "foods": foods_state(db),
            "mealie": settings.mealie_configured,
        }
    return result


@router.post("/setup", status_code=201)
def set_up(body: SignIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Make the first account, which is an admin. Only works while there are none."""
    require_app_request(request)
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(409, "This server is already set up. Sign in instead.")
    check_new_password(body.password)
    user = User(username=body.username, password_hash=hash_password(body.password), is_admin=True)
    db.add(user)
    db.flush()
    start_session(db, request, response, user)
    db.commit()
    return describe_user(user)


@router.post("/sign-in")
def sign_in(body: SignIn, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    require_app_request(request)
    limiter = rate_limits["sign_in"]
    limiter.check(client_address(request))
    user = find_user(db, body.username)
    if not verify_password(body.password, user.password_hash if user else None):
        limiter.record(client_address(request))
        raise HTTPException(401, "That username and password don't match.")
    start_session(db, request, response, user)
    db.commit()
    return describe_user(user)


@router.post("/sign-out", status_code=204)
def sign_out(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    require_app_request(request)
    end_session(db, request, response)
    db.commit()


@router.post("/password", status_code=204)
def change_password(
    body: ChangePassword, request: Request, response: Response,
    user: User = Depends(current_user), db: Session = Depends(get_db),
) -> None:
    """Change your own password. Signs you out everywhere else."""
    limiter = rate_limits["sign_in"]
    limiter.check(client_address(request))
    if not verify_password(body.current_password, user.password_hash):
        limiter.record(client_address(request))
        raise HTTPException(422, "Your current password isn't right.")
    check_new_password(body.password)
    set_password(db, user, body.password)
    start_session(db, request, response, user)
    db.commit()


def set_password(db: Session, user: User, password: str) -> None:
    user.password_hash = hash_password(password)
    for row in db.scalars(select(UserSession).where(UserSession.user_id == user.id)):
        db.delete(row)
    db.flush()


# --- For admins ---

@router.get("/users")
def list_users(_: User = Depends(current_admin), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [describe_user(user) for user in db.scalars(select(User).order_by(func.lower(User.username)))]


@router.post("/users", status_code=201)
def add_user(body: NewUser, _: User = Depends(current_admin), db: Session = Depends(get_db)) -> dict[str, Any]:
    if find_user(db, body.username):
        raise HTTPException(409, f"There's already an account named {body.username}.")
    check_new_password(body.password)
    user = User(username=body.username, password_hash=hash_password(body.password), is_admin=body.is_admin)
    db.add(user)
    db.commit()
    return describe_user(user)


def other_user(user_id: int, admin: User = Depends(current_admin), db: Session = Depends(get_db)) -> User:
    """The account an admin is changing. Never their own, so there's always an admin left."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "That account doesn't exist anymore.")
    if user.id == admin.id:
        raise HTTPException(409, "You can't do that to your own account. Ask another admin.")
    return user


@router.patch("/users/{user_id}")
def change_user(
    body: UserChange, user: User = Depends(other_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    user.is_admin = body.is_admin
    db.commit()
    return describe_user(user)


@router.post("/users/{user_id}/password", status_code=204)
def reset_password(body: NewPassword, user: User = Depends(other_user), db: Session = Depends(get_db)) -> None:
    """Give someone a new password, for when they've forgotten theirs. Signs them out everywhere."""
    check_new_password(body.password)
    set_password(db, user, body.password)
    db.commit()


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user: User = Depends(other_user), db: Session = Depends(get_db)) -> None:
    """Delete an account with its diary. Foods and recipes it added stay, because others may use them."""
    db.delete(user)
    db.commit()
