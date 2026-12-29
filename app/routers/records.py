"""CRUD endpoints and filtering for notices, tasks, and notes."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.record import Record, utc_now
from app.schemas.record import RecordCreate, RecordRead, RecordStatus, RecordType, RecordUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/records", tags=["records"])


def _get_record_or_404(db: Session, record_id: int) -> Record:
    """Fetch a record by ID or raise HTTP 404."""
    record = db.get(Record, record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Record {record_id} not found",
        )
    return record


@router.get("", response_model=list[RecordRead])
def list_records(
    record_type: RecordType | None = Query(default=None, alias="type"),
    record_status: RecordStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Record]:
    """Return all records, optionally filtered by type and/or status."""
    stmt = select(Record)
    if record_type is not None:
        stmt = stmt.where(Record.type == record_type)
    if record_status is not None:
        stmt = stmt.where(Record.status == record_status)
    stmt = stmt.order_by(Record.id.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


@router.get("/{record_id}", response_model=RecordRead)
def get_record(record_id: int, db: Session = Depends(get_db)) -> Record:
    """Return a single record by ID."""
    return _get_record_or_404(db, record_id)


@router.post("", response_model=RecordRead, status_code=status.HTTP_201_CREATED)
def create_record(payload: RecordCreate, db: Session = Depends(get_db)) -> Record:
    """Create and persist a new notice, task, or note."""
    now = utc_now()
    record = Record(
        type=payload.type,
        title=payload.title,
        content=payload.content,
        due_date=payload.due_date,
        status=payload.status or "pending",
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    logger.info("Created record id=%s type=%s status=%s", record.id, record.type, record.status)
    return record


@router.put("/{record_id}", response_model=RecordRead)
def update_record(
    record_id: int,
    payload: RecordUpdate,
    db: Session = Depends(get_db),
) -> Record:
    """Update an existing record by ID."""
    record = _get_record_or_404(db, record_id)
    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(record, field_name, value)
    record.updated_at = utc_now()
    db.commit()
    db.refresh(record)
    logger.info("Updated record id=%s fields=%s", record.id, sorted(updates.keys()))
    return record


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_record(record_id: int, db: Session = Depends(get_db)) -> Response:
    """Delete an existing record by ID."""
    record = _get_record_or_404(db, record_id)
    db.delete(record)
    db.commit()
    logger.info("Deleted record id=%s", record_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
