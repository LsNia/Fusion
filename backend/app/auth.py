"""Account and browser-session endpoints. Tokens never appear in JSON."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import catalog, security
from .catalog_models import Edition, Rules
from .db import get_db
from .models import LoginSession, User
from .schemas import Credentials, Profile, ProfilePatch, Registration

def throttle_account(request: Request) -> None:
    # Exempt only cookie-free refresh at this exact endpoint. All other requests,
    # including empty or invalid supplied refresh cookies, use the existing limiter.
    if (
        request.scope.get("endpoint") is refresh_session
        and request.method == "POST"
        and REFRESH not in request.cookies
    ):
        return
    security.throttle(request)


router = APIRouter(
    tags=["account"],
    dependencies=[
        Depends(security.require_same_origin),
        Depends(throttle_account),
    ],
)
Db = Annotated[Session, Depends(get_db)]
ACCESS = "velvet_access"
REFRESH = "velvet_refresh"
ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=30)
EXPECTED_USER_HEADER = "X-Velvet-Expected-User"
ACCOUNT_CHANGED = "The signed-in account has changed. Reload your session before continuing."


def require_expected_user(request: Request, actual_id: str) -> None:
    """Compare the UI's assertion only after obtaining the owner from a valid session."""
    expected = request.headers.get(EXPECTED_USER_HEADER)
    if expected is not None and expected != actual_id:
        raise HTTPException(412, ACCOUNT_CHANGED)


def current_user(request: Request, db: Db) -> User:
    token = request.cookies.get(ACCESS)
    if token:
        now = datetime.now(UTC)
        user = db.scalar(
            select(User)
            .join(LoginSession)
            .where(
                LoginSession.access_hash == security.digest(token),
                LoginSession.access_expires > now,
                LoginSession.refresh_expires > now,
            )
        )
        if user is not None:
            require_expected_user(request, user.id)
            return user
    raise HTTPException(401, "Please sign in.")


CurrentUser = Annotated[User, Depends(current_user)]


def set_tokens(response: Response, access: str, refresh: str, remaining: timedelta) -> None:
    for name, value, path, ttl in (
        (ACCESS, access, "/api", min(ACCESS_TTL, remaining)),
        (REFRESH, refresh, "/api/auth", remaining),
    ):
        response.set_cookie(
            name,
            value,
            max_age=max(0, int(ttl.total_seconds())),
            path=path,
            secure=security.COOKIE_SECURE,
            httponly=True,
            samesite="strict",
        )


def sign_in(db: Session, user: User, response: Response) -> User:
    now = datetime.now(UTC)
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.execute(delete(LoginSession).where(LoginSession.refresh_expires <= now))
    db.add(
        LoginSession(
            user_id=user.id,
            access_hash=security.digest(access),
            refresh_hash=security.digest(refresh),
            access_expires=now + ACCESS_TTL,
            refresh_expires=now + REFRESH_TTL,
        )
    )
    db.commit()
    set_tokens(response, access, refresh, REFRESH_TTL)
    return user


@router.post("/auth/register", response_model=Profile, status_code=201)
def register(data: Registration, db: Db, response: Response):
    user = User(
        email=data.email,
        password_hash=security.hash_password(data.password.get_secret_value()),
        display_name=data.display_name,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This email is already registered.") from None
    return sign_in(db, user, response)


@router.post("/auth/login", response_model=Profile)
def login(data: Credentials, db: Db, response: Response):
    security.limiter.check("login-email", security.digest(data.email), 8)
    user = db.scalar(select(User).where(User.email == data.email))
    if not security.verify_password(
        user.password_hash if user else None, data.password.get_secret_value()
    ):
        raise HTTPException(401, "Email or password is incorrect.")
    return sign_in(db, user, response)


@router.post("/auth/refresh", response_model=Profile)
def refresh_session(request: Request, db: Db, response: Response):
    previous = request.cookies.get(REFRESH)
    if not previous:
        raise HTTPException(401, "Please sign in again.")
    now = datetime.now(UTC)
    criteria = (
        LoginSession.refresh_hash == security.digest(previous),
        LoginSession.refresh_expires > now,
    )
    if request.headers.get(EXPECTED_USER_HEADER) is not None:
        owner = db.scalar(select(LoginSession.user_id).where(*criteria))
        if owner is None:
            raise HTTPException(401, "Please sign in again.")
        require_expected_user(request, owner)
        criteria += (LoginSession.user_id == owner,)
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    # A conditional update consumes the old token exactly once, even in concurrent requests.
    row = db.execute(
        update(LoginSession)
        .where(*criteria)
        .values(
            access_hash=security.digest(access),
            refresh_hash=security.digest(refresh),
            access_expires=now + ACCESS_TTL,
        )
        .returning(LoginSession.user_id, LoginSession.refresh_expires)
    ).one_or_none()
    if row is None:
        raise HTTPException(401, "Please sign in again.")
    user = db.get(User, row.user_id)
    db.commit()
    expires = row.refresh_expires
    # SQLite drops the timezone from UTC datetimes.
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    set_tokens(response, access, refresh, expires - now)
    return user


@router.post("/auth/logout", status_code=204)
def logout(request: Request, db: Db, response: Response) -> None:
    access_hash = security.digest(request.cookies.get(ACCESS, ""))
    refresh_hash = security.digest(request.cookies.get(REFRESH, ""))
    matches = or_(LoginSession.access_hash == access_hash, LoginSession.refresh_hash == refresh_hash)
    if request.headers.get(EXPECTED_USER_HEADER) is not None:
        now = datetime.now(UTC)
        owners = db.scalars(
            select(LoginSession.user_id).where(
                LoginSession.refresh_expires > now,
                or_(
                    and_(LoginSession.access_hash == access_hash, LoginSession.access_expires > now),
                    LoginSession.refresh_hash == refresh_hash,
                ),
            )
        ).all()
        if not owners:
            raise HTTPException(401, "Please sign in again.")
        # Both valid cookies must agree; the refresh may be valid even after access expiry.
        for owner in owners:
            require_expected_user(request, owner)
        matches = and_(matches, LoginSession.user_id == owners[0])
    db.execute(delete(LoginSession).where(matches))
    db.commit()
    for name, path in ((ACCESS, "/api"), (REFRESH, "/api/auth")):
        response.delete_cookie(
            name, path=path, httponly=True, secure=security.COOKIE_SECURE, samesite="strict"
        )


@router.get("/me", response_model=Profile)
def profile(user: CurrentUser):
    return user


@router.patch("/me", response_model=Profile)
def edit_profile(data: ProfilePatch, user: CurrentUser, db: Db):
    if data.display_name is not None:
        user.display_name = data.display_name
    if data.preferences is not None:
        preferences = data.preferences.model_dump(exclude_unset=True)
        if "game" in preferences:
            game = preferences["game"]
            if not catalog.edition_available(
                db.get(Edition, game), db.get(Rules, game), db
            ):
                raise HTTPException(422, "Choose an available edition.")
        user.preferences = {**user.preferences, **preferences}
    db.commit()
    return user
