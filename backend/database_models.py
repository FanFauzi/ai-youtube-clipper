"""Local project and vocabulary records. Importing this module never opens a database."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    @property
    def ranges_only(self):
        from pathlib import Path
        return bool(self.video_path and Path(self.video_path).name.startswith("parts-"))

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
    transcription_progress: Mapped[TranscriptionJob | None] = relationship(
        lazy="selectin", cascade="all, delete-orphan")
    moment_analysis: Mapped[MomentAnalysis | None] = relationship(cascade="all, delete-orphan")
    dictionary_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class QueueLimits(Base):
    __tablename__ = "queue_limits"

    id: Mapped[int] = mapped_column(primary_key=True)
    threads: Mapped[int] = mapped_column(default=2)
    reserve_mb: Mapped[int] = mapped_column(default=768)


class WorkItem(Base):
    __tablename__ = "work_items"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(16), index=True, default="waiting")
    options: Mapped[dict] = mapped_column(JSON)
    seconds: Mapped[float]
    start_fraction: Mapped[float] = mapped_column(default=0.0)
    threads: Mapped[int | None]
    started: Mapped[float | None]
    finished: Mapped[float | None]
    error: Mapped[str | None] = mapped_column(String(500))


class SocialCredential(Base):
    __tablename__ = "social_credentials"

    platform: Mapped[str] = mapped_column(String(16), primary_key=True)
    encrypted: Mapped[str]


class SocialPost(Base):
    __tablename__ = "social_posts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    render_id: Mapped[int | None]  # History survives removal of the source project.
    source: Mapped[str] = mapped_column(String(250))
    signature: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict] = mapped_column(JSON)
    deliveries: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[str] = mapped_column(String(16), default="draft")
    due: Mapped[float | None]
    updated: Mapped[float]
    revision: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": revision}


class TranscriptionJob(Base):
    __tablename__ = "transcription_jobs"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(12))
    signature: Mapped[str] = mapped_column(String(64))
    total_samples: Mapped[int] = mapped_column(Integer)
    processed: Mapped[int] = mapped_column(default=0)
    completed: Mapped[int] = mapped_column(default=0)
    window_start: Mapped[int] = mapped_column(default=0)
    window_done: Mapped[int] = mapped_column(default=0)
    window_hash: Mapped[str | None] = mapped_column(String(64))
    stats: Mapped[dict] = mapped_column(JSON, default=dict)
    pause_requested: Mapped[bool] = mapped_column(default=False)

    @property
    def percent(self):
        return min(99, self.processed * 100 // max(1, self.total_samples))


class TranscriptionPart(Base):
    __tablename__ = "transcription_parts"

    project_id: Mapped[str] = mapped_column(ForeignKey("transcription_jobs.project_id"), primary_key=True)
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    segments: Mapped[list] = mapped_column(JSON)


class MomentAnalysis(Base):
    """Revision-bound selections without frames, face vectors or dialogue."""
    __tablename__ = "moment_analysis"

    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    channels: Mapped[list] = mapped_column(JSON)
    clips: Mapped[list] = mapped_column(JSON)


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
