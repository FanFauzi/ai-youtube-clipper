"""Local project and vocabulary records. Importing this module never opens a database."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    video_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    video_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    video_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transcript_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    transcription_language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    transcription_error: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    dictionary_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class HighlightSelection(Base):
    __tablename__ = "highlight_selections"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    clip_ids: Mapped[list[str]] = mapped_column(JSON)


class LearnedTerm(Base):
    """One vote per source interval, independent of how often a caption is saved."""

    __tablename__ = "learned_terms"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    video_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    start_ms: Mapped[int] = mapped_column(primary_key=True)
    end_ms: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(72), primary_key=True)
    spelling: Mapped[str] = mapped_column(String(24))
    profile: Mapped[str] = mapped_column(String(2))
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),
                                              default=lambda: datetime.now(timezone.utc))
