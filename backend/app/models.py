"""Minimal persistence model for MVP1 (mirrors a slice of the full schema in
the architecture doc, simplified for the local build)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class NotesJob(Base):
    __tablename__ = "notes_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    filename: Mapped[str] = mapped_column(String(512))
    storage_key: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(32), default="queued")  # queued|running|partial|done|failed
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    concepts: Mapped[list["Concept"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="Concept.order_index"
    )


class Concept(Base):
    __tablename__ = "concepts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("notes_jobs.id"))
    title: Mapped[str] = mapped_column(String(512))
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    block: Mapped[dict] = mapped_column(JSON, default=dict)  # the 7-part learning block

    job: Mapped["NotesJob"] = relationship(back_populates="concepts")
