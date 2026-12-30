"""Account tables. A session is one browser sign-in, not the entire user."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def new_id() -> str:
    return uuid4().hex


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(50))
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LoginSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    access_hash: Mapped[str] = mapped_column(String(64), unique=True)
    refresh_hash: Mapped[str] = mapped_column(String(64), unique=True)
    access_expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    refresh_expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Record(Base):
    __tablename__ = "records"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('owned','favorite','pin','goal','plan','build')", name="ck_records_kind"
        ),
        Index(
            "uq_records_marker",
            "user_id",
            "game",
            "kind",
            "entity",
            unique=True,
            sqlite_where=text("kind NOT IN ('build','plan')"),
            postgresql_where=text("kind NOT IN ('build','plan')"),
        ),
        Index(
            "uq_records_named",
            "user_id",
            "game",
            "kind",
            "entity",
            "title",
            unique=True,
            sqlite_where=text("kind IN ('build','plan')"),
            postgresql_where=text("kind IN ('build','plan')"),
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    game: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(12))
    entity: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(100), default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    pinned: Mapped[bool] = mapped_column(default=False)
