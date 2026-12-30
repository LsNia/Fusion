"""Every read and write is scoped to the current account and original game."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import catalog
from .auth import CurrentUser, Db
from .models import Record
from .schemas import RecordInput, RecordPatch, RecordView
from .security import require_same_origin

router = APIRouter(prefix="/records", tags=["records"], dependencies=[Depends(require_same_origin)])


def owned_record(db: Session, owner: str, record_id: str) -> Record:
    if len(record_id) != 32 or not record_id.isascii() or not record_id.isalnum():
        raise HTTPException(404, "Record not found.")
    record = db.scalar(select(Record).where(Record.id == record_id, Record.user_id == owner))
    if record is None:
        raise HTTPException(404, "Record not found.")
    return record


def save(db: Session, record: Record) -> Record:
    if record.kind in ("build", "plan"):
        field, limit = ("skills", 8) if record.kind == "build" else ("owned", 1000)
        fields = {field, "mode"} if record.kind == "plan" else {field}
        if field not in record.payload or not set(record.payload) <= fields:
            raise HTTPException(422, f"Expected a list of {field}.")
        values = record.payload[field]
        if len(values) > limit or len(set(values)) != len(values):
            raise HTTPException(422, f"Supply up to {limit} distinct entries for {field}.")
    elif record.payload:
        raise HTTPException(422, "This record type has no extra fields.")

    with db.no_autoflush:
        catalog.validate_record(db, record.game, record.kind, record.entity, record.payload)
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This record already exists.") from None
    return record


@router.get("", response_model=list[RecordView])
def records(user: CurrentUser, db: Db):
    return db.scalars(
        select(Record)
        .where(Record.user_id == user.id)
        .order_by(
            Record.game,
            Record.kind,
            Record.entity,
            Record.title,
        )
    ).all()


@router.post("", response_model=RecordView, status_code=201)
def create(data: RecordInput, user: CurrentUser, db: Db):
    return save(db, Record(user_id=user.id, **data.model_dump()))


@router.patch("/{record_id}", response_model=RecordView)
def edit(record_id: str, data: RecordPatch, user: CurrentUser, db: Db):
    record = owned_record(db, user.id, record_id)
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    return save(db, record)


@router.delete("/{record_id}", status_code=204)
def remove(record_id: str, user: CurrentUser, db: Db) -> None:
    db.delete(owned_record(db, user.id, record_id))
    db.commit()
