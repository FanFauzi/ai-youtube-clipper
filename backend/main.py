from __future__ import annotations

import base64
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, Json
from sqlalchemy import create_engine, delete, inspect, select, update
from sqlalchemy.orm import Session, sessionmaker

import adaptive_vocabulary as dictionary
import auto_clips
import batch_render
import clip_effects
import clip_quality
import clip_timing
import dialogue_review as review
import highlights
import job_queue as queue
import link_import
import quick_clips
import reference_style
import range_import
import social
import subtitles
import transcription_checkpoint as checkpoints
import upload_prep
import vertical
import video_links
from database_models import Base, HighlightSelection, Project, QueueLimits, TranscriptionJob, WorkItem
from video_service import save_upload

# OAuth client settings are read when needed, including edits made after startup.
for key, value in dotenv_values(social.oauth.ENV_FILE, encoding="utf-8-sig").items():
    if value is not None and key not in social.oauth.CLIENT_KEYS:
        os.environ.setdefault(key, value)

APP_NAME = os.getenv("APP_NAME", "AI YouTube Video Clipper")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./database/app.db")
FRONTEND_ORIGIN = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")

if DATABASE_URL.startswith("sqlite:///./"):
    db_file = Path(DATABASE_URL.removeprefix("sqlite:///./"))
    db_file.parent.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


Base.metadata.create_all(bind=engine)

# Additive SQLite migration so existing local project databases keep their records.
if engine.dialect.name == "sqlite":
    existing_columns = {column["name"] for column in inspect(engine).get_columns("projects")}
    migrations = {
        "video_path": "VARCHAR(2048)",
        "video_filename": "VARCHAR(255)",
        "video_duration_seconds": "INTEGER",
        "video_size_bytes": "INTEGER",
        "transcript_path": "VARCHAR(2048)",
        "transcription_language": "VARCHAR(20)",
        "transcription_error": "VARCHAR(1000)",
        "dictionary_enabled": "BOOLEAN NOT NULL DEFAULT 1",
    }
    with engine.begin() as connection:
        for column_name, column_type in migrations.items():
            if column_name not in existing_columns:
                connection.exec_driver_sql(
                    f"ALTER TABLE projects ADD COLUMN {column_name} {column_type}"
                )


class LinkRequest(BaseModel):
    source_url: HttpUrl | None = None
    automatic: auto_clips.Settings | None = None
    quick: quick_clips.Choice | None = None


class ProjectCreate(LinkRequest):
    title: str = Field(default="", max_length=120)
    import_video: bool = Field(default=False, strict=True)


class StreamerAnchor(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)


class DictionarySetting(BaseModel):
    enabled: bool


class HighlightChoice(BaseModel):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    clip_ids: list[str] = Field(max_length=quick_clips.MAX_RESULTS)


class ProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    mode: str
    percent: int
    completed: int
    pause_requested: bool


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    source_url: str | None
    status: str
    video_filename: str | None
    video_duration_seconds: int | None
    video_size_bytes: int | None
    ranges_only: bool = False
    transcription_language: str | None
    transcription_error: str | None
    transcription_progress: ProgressRead | None
    dictionary_enabled: bool
    created_at: datetime
    updated_at: datetime


@asynccontextmanager
async def lifespan(app):
    with queue.worker(SessionLocal), social.worker(SessionLocal):
        yield


app = FastAPI(
    lifespan=lifespan,
    title=APP_NAME,
    description="Local-first workspace for creating short clips from authorized video files.",
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN, "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Clip-Quality", "X-Canvas-Status"],
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app.include_router(social.router(get_db, FRONTEND_ORIGIN))


@app.get("/")
def home():
    return {"message": f"{APP_NAME} API is running", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}


class ResourceSettings(BaseModel):
    threads: int = Field(ge=1, le=4)
    reserve_mb: int = Field(ge=256, le=16384)


@app.get("/api/v1/queue")
def queue_status(db: Session = Depends(get_db)):
    return queue.snapshot(db)


@app.put("/api/v1/queue/limits")
def change_limits(settings: ResourceSettings, db: Session = Depends(get_db)):
    db.merge(QueueLimits(id=1, **settings.model_dump()))
    db.commit()
    queue.wake()
    return settings


@app.delete("/api/v1/queue/{item_id}", status_code=204)
def cancel_pending(item_id: int, db: Session = Depends(get_db)):
    queue.cancel(db, item_id)


@app.post("/api/v1/queue/{item_id}/retry", status_code=202)
def retry_render(item_id: int, db: Session = Depends(get_db)):
    item = db.get(WorkItem, item_id)
    if not item:
        raise HTTPException(404, "Pekerjaan tidak ditemukan.")
    if item.kind != "render" or item.state != "failed":
        raise HTTPException(409, "Hanya render yang gagal yang dapat diulang.")
    if db.scalar(select(WorkItem.id).filter_by(project_id=item.project_id)
                 .where(WorkItem.kind != "render", WorkItem.state.in_(queue.ACTIVE))):
        raise HTTPException(409, "Tunggu pemrosesan sumber selesai.")
    saved_highlight(db, item.project_id, item.options["clip_id"], item.options["revision"])
    queue.retry_render(db, item_id)
    return {"id": item_id}


def _render_file(db, item_id, version="best"):
    item = db.get(WorkItem, item_id)
    if not item or item.kind != "render" or item.state != "done":
        raise HTTPException(404, "MP4 belum tersedia.")
    project = db.get(Project, item.project_id)
    if not project or not project.video_path:
        raise HTTPException(404, "Proyek klip tidak ditemukan.")
    path = queue.download_path(project.video_path, item, version)
    if not path.is_file():
        raise HTTPException(404, "File hasil render tidak ditemukan.")
    return item, project, path


@app.get("/api/v1/queue/{item_id}/upload")
def prepare_upload(item_id: int, db: Session = Depends(get_db)):
    item, project, path = _render_file(db, item_id)
    return upload_prep.prepare(
        project.title, path.with_suffix(".srt"), item.options.get("upload_draft"),
        source=project.source_url, clip_id=queue.export_id(item))


@app.put("/api/v1/queue/{item_id}/upload")
def save_upload_draft(item_id: int, draft: upload_prep.UploadDraft, db: Session = Depends(get_db)):
    item, _, _ = _render_file(db, item_id)
    item.options = dict(item.options, upload_draft=draft.model_dump())
    db.commit()
    return draft


@app.get("/api/v1/queue/{item_id}/video")
def download_render(item_id: int, version: Literal["best", "original"] = "best", db: Session = Depends(get_db)):
    item, _, path = _render_file(db, item_id, version)
    suffix = "-awal" if version == "original" else ""
    name = f"highlight-{queue.export_id(item, version)}-{item.id}{suffix}.mp4"
    return FileResponse(path, media_type="video/mp4", filename=name,
                        headers={"Cache-Control": "private, no-store"})


@app.get("/api/v1/queue/{item_id}/subtitles.srt")
def download_clip_subtitles(item_id: int, version: Literal["best", "original"] = "best",
                            db: Session = Depends(get_db)):
    item, _, video = _render_file(db, item_id, version)
    path = video.with_suffix(".srt")
    if not path.is_file():
        raise HTTPException(404, "File subtitle tidak ditemukan.")
    suffix = "-awal" if version == "original" else ""
    name = f"highlight-{queue.export_id(item, version)}-{item.id}{suffix}.srt"
    return FileResponse(path, media_type="application/x-subrip", filename=name,
                        headers={"Cache-Control": "private, no-store"})


@app.get("/api/v1/projects", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    return list(db.scalars(select(Project).order_by(Project.created_at.desc())).all())


@app.post("/api/v1/moments/preview")
def preview_moments(payload: quick_clips.Search, db: Session = Depends(get_db)):
    result = quick_clips.preview(payload)
    result["local"] = link_import.existing(db, result["url"])
    return result


@app.post("/api/v1/moments/timing")
def edit_timing(payload: clip_timing.Edit):
    return quick_clips.edit_timing(payload)


@app.post("/api/v1/moments/local/{project_id}/audio")
def inspect_boundaries(project_id: str, payload: clip_timing.Request, db: Session = Depends(get_db)):
    entry, clip = quick_clips.timing_entry(payload)
    path = link_import.local_source(db.get(Project, project_id), entry[1][0])
    if not path:
        raise HTTPException(404, "Salinan lokal tidak tersedia.")
    db.close()
    return clip_timing.analyze(path, clip)


@app.get("/api/v1/moments/local/{project_id}/video")
def local_moment_video(project_id: str, video_id: str, db: Session = Depends(get_db)):
    url, _, _ = video_links.parse(f"https://www.youtube.com/watch?v={video_id}")
    path = link_import.local_source(db.get(Project, project_id), url)
    if not path:
        raise HTTPException(404, "Salinan lokal tidak tersedia. Periksa tautan waktu.")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "private, no-store",
                                                              "X-Content-Type-Options": "nosniff"})


@app.post("/api/v1/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if payload.quick and not payload.import_video:
        raise HTTPException(422, "Aktifkan impor untuk merender pilihan.")
    url = str(payload.source_url or "")
    title = payload.title.strip()
    if payload.import_video:
        _, _, suggested = video_links.parse(url)
        title = title or suggested
    project = Project(
        title=title,
        source_url=url if url and not payload.import_video else None,
    )
    if not project.title:
        raise HTTPException(status_code=422, detail="Judul proyek tidak boleh kosong.")
    db.add(project)
    if payload.import_video:
        db.flush()
        link_import.enqueue(db, project, url, payload.automatic.model_dump(exclude_none=True) if payload.automatic else None,
                            name_from_video=not payload.title.strip(), quick=payload.quick)
        background_tasks.add_task(queue.wake)
    db.commit()
    db.refresh(project)
    return project


@app.post("/api/v1/projects/{project_id}/import", status_code=202)
def import_project_video(project_id: str, payload: LinkRequest, background_tasks: BackgroundTasks,
                         db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Proyek tidak ditemukan.")
    link = str(payload.source_url or project.source_url or "")
    job_id = link_import.enqueue(db, project, link, payload.automatic.model_dump(exclude_none=True) if payload.automatic else None,
                                 quick=payload.quick)
    db.commit()
    background_tasks.add_task(queue.wake)
    return {"id": job_id}


@app.post("/api/v1/projects/{project_id}/video", response_model=ProjectRead)
async def upload_project_video(
    project_id: str,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    auto_clips_count: int = Query(0, ge=0, le=batch_render.MAX_RENDER),
    captions: Json[subtitles.Options] | None = Form(None),
    render_plan: Json[batch_render.Plan] | None = Form(None),
    layout: Literal["portrait", "gaming"] = "portrait",
    refine: bool = True,
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")

    if project.status == "transcribing":
        raise HTTPException(status_code=409, detail="Tunggu transkripsi selesai sebelum mengganti video.")
    queue.assert_unlocked(db, project_id)
    if render_plan:
        try:
            render_plan.check_count(auto_clips_count)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    saved_path, original_name, duration, size = await save_upload(file, project_id)
    old_path = Path(project.video_path) if project.video_path else None
    parts = list(old_path.parent.glob(old_path.stem[:-1] + "[0-9].mp4")) if project.ranges_only else []
    old_exports = queue.clear_project(db, project)
    project.moment_analysis = None
    checkpoints.discard(db, project)
    project.video_path = str(saved_path)
    project.transcript_path = None
    project.transcription_language = None
    project.transcription_error = None
    project.video_filename = original_name
    project.video_duration_seconds = round(duration)
    project.video_size_bytes = size
    project.status = "video_uploaded"
    db.execute(delete(HighlightSelection).filter_by(project_id=project_id))
    if auto_clips_count:
        db.flush()
        config = auto_clips.Settings(count=auto_clips_count, layout=layout, refine=refine,
                                     captions=captions, render_plan=render_plan)
        schedule_transcription(db, project, automatic=config.model_dump())
        background_tasks.add_task(queue.wake)
    db.commit()
    db.refresh(project)

    if old_path and old_path != saved_path:
        old_path.unlink(missing_ok=True)
        for part in parts:
            part.unlink(missing_ok=True)
    if old_path:
        for export in old_exports:
            export.unlink(missing_ok=True)
        for filename in ("transcript.json", "transcript.json.tmp", "transcript_streamer.json", *review.REVIEW_FILES):
            (old_path.parent / filename).unlink(missing_ok=True)
    return project


@app.post("/api/v1/projects/{project_id}/transcribe", response_model=ProjectRead, status_code=status.HTTP_202_ACCEPTED)
def start_transcription(
    project_id: str,
    background_tasks: BackgroundTasks,
    anchor: StreamerAnchor | None = None,
    language_mode: Literal["adaptive", "dual"] | None = None,
    resume: bool = False,
    db: Session = Depends(get_db),
):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    range_import.require_full(project)
    if not project.video_path or not Path(project.video_path).is_file():
        raise HTTPException(status_code=409, detail="Upload video terlebih dahulu sebelum transkripsi.")
    if project.status == "transcribing":
        raise HTTPException(status_code=409, detail="Transkripsi proyek ini sedang berjalan.")

    queue.assert_unlocked(db, project_id)
    from transcription_service import focus_interpreter

    if anchor is not None:
        if anchor.start >= anchor.end or (
            project.video_duration_seconds is not None and anchor.end > project.video_duration_seconds + 0.5
        ):
            raise HTTPException(status_code=422, detail="Periksa waktu mulai dan akhir contoh suara.")
        if not focus_interpreter().is_file():
            raise HTTPException(status_code=503, detail="Siapkan .venv-diarization untuk Fokus streamer.")

    schedule_transcription(db, project, anchor=anchor, language_mode=language_mode, resume=resume)
    db.commit()
    db.refresh(project)
    background_tasks.add_task(queue.wake)
    return project


def schedule_transcription(db, project, *, anchor=None, language_mode=None, resume=False, automatic=None):
    project_id = project.id
    learned_terms = dictionary.hints(db, project)
    job = project.transcription_progress
    if resume:
        if anchor or not job or project.status not in ("transcription_paused", "transcription_failed"):
            raise HTTPException(409, "Tidak ada transkripsi yang dapat dilanjutkan.")
        language_mode = language_mode or job.mode
        if job.signature != checkpoints.signature(project, language_mode, learned_terms):
            raise HTTPException(409, checkpoints.MISMATCH)
    language_mode = language_mode or "adaptive"
    claimed = db.execute(update(Project).where(Project.id == project_id, Project.status == project.status)
                         .values(status="transcribing"))
    if not claimed.rowcount:
        raise HTTPException(409, "Status proyek berubah. Muat ulang proyek.")
    if resume:
        job.pause_requested = False
        automatic = auto_clips.pending_settings(db, project_id)
    else:
        checkpoints.discard(db, project)
        if anchor is None:
            project.transcription_progress = TranscriptionJob(
                mode=language_mode, signature=checkpoints.signature(project, language_mode, learned_terms),
                total_samples=(project.video_duration_seconds or 0) * checkpoints.RATE,
            )
    project.transcription_error = None
    interval = (anchor.start, anchor.end) if anchor is not None else None
    return queue.enqueue(db, project, "focus" if interval else "transcribe",
                         dict(anchor=interval, terms=learned_terms, automatic=automatic,
                              mode="dual" if interval else language_mode),
                         project.video_duration_seconds)


@app.post("/api/v1/projects/{project_id}/auto-clips", status_code=202)
def create_automatic_clips(project_id: str, config: auto_clips.Settings, background_tasks: BackgroundTasks,
                           db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Proyek tidak ditemukan.")
    queue.assert_unlocked(db, project_id)
    range_import.require_full(project)
    if not project.video_path or not Path(project.video_path).is_file():
        raise HTTPException(409, "Upload video terlebih dahulu.")
    if project.status == "transcribed":
        data, revision = highlight_source(project)
        item_id = queue.enqueue(db, project, "select", dict(automatic=config.model_dump(), revision=revision),
                                data["duration"])
    elif project.status == "video_uploaded":
        item_id = schedule_transcription(db, project, automatic=config.model_dump())
    else:
        raise HTTPException(409, "Selesaikan atau lanjutkan transkripsi terlebih dahulu.")
    db.commit()
    background_tasks.add_task(queue.wake)
    return {"id": item_id}


@app.post("/api/v1/projects/{project_id}/transcribe/pause", status_code=202)
def pause_transcription(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "Proyek tidak ditemukan.")
    if project.status != "transcribing" or not project.transcription_progress:
        raise HTTPException(409, "Tidak ada transkripsi standar yang sedang berjalan.")
    pending = db.scalar(select(WorkItem.id).filter_by(project_id=project_id, state="waiting", kind="transcribe"))
    if pending:
        queue.cancel(db, pending)
        return {"pause_requested": True}
    project.transcription_progress.pause_requested = True
    db.commit()
    return {"pause_requested": True}


@app.get("/api/v1/projects/{project_id}/transcript")
def get_project_transcript(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    if not project.transcript_path or not Path(project.transcript_path).is_file():
        raise HTTPException(status_code=404, detail="Transkrip belum tersedia.")
    return json.loads(Path(project.transcript_path).read_text(encoding="utf-8"))


def highlight_source(project, expected=None):
    data, revision = review.snapshot(project, media_only=True)
    if project.status != "transcribed" or not project.transcript_path or "duration" not in data:
        raise HTTPException(409, "Selesaikan transkripsi terlebih dahulu.")
    if expected is not None and expected != revision:
        raise HTTPException(409, "Video atau transkrip berubah. Buka ulang daftar highlight.")
    data.pop("_ranked", None)
    data.pop("_channels", None)
    analysis = project.moment_analysis
    if analysis and analysis.revision == revision:
        data["_ranked"] = analysis.clips
        data["_channels"] = analysis.channels
    return data, revision


@app.get("/api/v1/projects/{project_id}/highlights")
def get_highlights(project_id: str, db: Session = Depends(get_db)):
    data, revision = highlight_source(db.get(Project, project_id))
    clips = highlights.candidates(data)
    selection = db.get(HighlightSelection, project_id)
    saved = set(selection.clip_ids) if selection and selection.revision == revision else set()
    return dict(revision=revision, clips=clips, duration=data["duration"], ranges_only=bool(clips and "part" in clips[0]),
                partial=data.get("partial", False), channels=data.get("_channels"),
                method="multimodal" if any(c["potential"].get("channels") for c in clips) else "rules",
                selected=[c["id"] for c in clips if c["id"] in saved])


@app.post("/api/v1/projects/{project_id}/highlights/analyze", status_code=202)
def analyze_highlights(project_id: str, revision: str, background_tasks: BackgroundTasks,
                       db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    data, _ = highlight_source(project, revision)
    range_import.require_full(project)
    queue.assert_unlocked(db, project_id)
    item_id = queue.enqueue(db, project, "select", dict(analysis_only=True, revision=revision),
                            data["duration"])
    db.commit()
    background_tasks.add_task(queue.wake)
    return {"id": item_id}


@app.post("/api/v1/projects/{project_id}/highlights/rank")
def rank_highlights(project_id: str, revision: str, db: Session = Depends(get_db)):
    with review.exclusive():
        data, _ = highlight_source(db.get(Project, project_id), revision)
        clips = highlights.candidates(data)
        db.close()  # Release the connection while Ollama runs.
        ranked, method = highlights.rank(clips)
        highlight_source(db.get(Project, project_id), revision)
        return dict(clips=ranked, method=method)


@app.put("/api/v1/projects/{project_id}/highlights")
def save_highlights(project_id: str, choice: HighlightChoice, db: Session = Depends(get_db)):
    with review.exclusive():
        queue.assert_unlocked(db, project_id)
        data, revision = highlight_source(db.get(Project, project_id), choice.revision)
        allowed = {c["id"] for c in highlights.candidates(data)}
        if len(set(choice.clip_ids)) != len(choice.clip_ids) or not set(choice.clip_ids) <= allowed:
            raise HTTPException(422, "Pilih masing-masing highlight dari daftar satu kali saja.")
        db.merge(HighlightSelection(project_id=project_id, revision=revision, clip_ids=choice.clip_ids))
        db.commit()
        return dict(selected=choice.clip_ids)


@app.get("/api/v1/projects/{project_id}/highlights/video")
def highlight_video(project_id: str, revision: str, db: Session = Depends(get_db), clip_id: str | None = None):
    project = db.get(Project, project_id)
    data, _ = highlight_source(project, revision)
    clip = next((c for c in data.get("_ranked", []) if c["id"] == clip_id), {})
    return FileResponse(range_import.media_path(project, clip), headers={"Cache-Control": "private, no-store",
                                                     "X-Content-Type-Options": "nosniff"})


def saved_highlight(db, project_id, clip_id, revision):
    project = db.get(Project, project_id)
    data, current = highlight_source(project, revision)
    selection = db.get(HighlightSelection, project_id)
    if not selection or selection.revision != current or clip_id not in selection.clip_ids:
        raise HTTPException(409, "Simpan pilihan highlight ini terlebih dahulu.")
    if "_ranked" in data:
        # A batch may have 30 cached candidates. Only expand this clip's transcript.
        data["_ranked"] = [c for c in data["_ranked"] if c["id"] == clip_id]
    clip = next((c for c in highlights.candidates(data) if c["id"] == clip_id), None)
    if clip is None:
        raise HTTPException(409, "Highlight berubah. Pilih ulang cuplikan.")
    return range_import.media_path(project, clip), data, clip


@app.post("/api/v1/projects/{project_id}/highlights/{clip_id}/vertical/queue", status_code=202)
def queue_render(project_id: str, clip_id: str, revision: str, settings: vertical.Settings,
                 background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if db.scalar(select(WorkItem.id).filter_by(project_id=project_id, kind="select")
                 .where(WorkItem.state.in_(queue.ACTIVE))):
        raise HTTPException(409, "Tunggu pemilihan klip otomatis selesai.")
    path, _, clip = saved_highlight(db, project_id, clip_id, revision)
    settings.check_duration(clip)
    clip_effects.require_track(path, settings.effects)
    options = dict(clip_id=clip_id, revision=revision, settings=settings.model_dump())
    active = select(WorkItem).filter_by(project_id=project_id, kind="render").where(
        WorkItem.state.in_(queue.ACTIVE))
    if any(all(item.options.get(key) == value for key, value in options.items()) for item in db.scalars(active)):
        raise HTTPException(409, "Render dengan pengaturan ini sudah ada di antrean.")
    item_id = queue.enqueue(db, db.get(Project, project_id), "render", options, clip["end"] - clip["start"])
    db.commit()
    background_tasks.add_task(queue.wake)
    return {"id": item_id}


@app.post("/api/v1/projects/{project_id}/highlights/{clip_id}/vertical/reference")
def read_reference(project_id: str, clip_id: str, revision: str, file: UploadFile = File(...),
                   db: Session = Depends(get_db)):
    with review.exclusive():
        saved_highlight(db, project_id, clip_id, revision)
        if db.scalar(select(WorkItem.id).where(WorkItem.state.in_(queue.ACTIVE))):
            raise HTTPException(409, "Tunggu antrean selesai sebelum menganalisis referensi.")
        if queue.available_mb() < queue.limits(db).reserve_mb:
            raise HTTPException(409, "RAM belum cukup. Coba lagi atau gunakan preset tersimpan.")
        rows = db.execute(select(Project.video_path, WorkItem.id, WorkItem.options)
                          .join(WorkItem, WorkItem.project_id == Project.id)
                          .where(WorkItem.kind == "render", WorkItem.state == "done",
                                 Project.video_path.is_not(None))
                          .order_by(WorkItem.id.desc()).limit(100)).all()
        db.close()
        return reference_style.analyze(file, ((queue.export_path(video, job), options.get("settings"))
                                              for video, job, options in rows))


@app.post("/api/v1/projects/{project_id}/highlights/{clip_id}/vertical/music")
def upload_music(project_id: str, clip_id: str, revision: str, file: UploadFile = File(...),
                 db: Session = Depends(get_db)):
    with review.exclusive():
        path, _, _ = saved_highlight(db, project_id, clip_id, revision)
        return clip_effects.save_track(path, file)


@app.post("/api/v1/projects/{project_id}/highlights/{clip_id}/vertical/{action}")
def vertical_highlight(project_id: str, clip_id: str, action: Literal["preview", "render", "sample"],
                       revision: str, settings: vertical.Settings, at: float = 0,
                       db: Session = Depends(get_db)):
    with review.exclusive():
        if action != "preview" and db.scalar(select(WorkItem.id).where(WorkItem.state.in_(queue.ACTIVE))):
            raise HTTPException(409, "Gunakan antrean render selama pemrosesan berjalan.")
        path, data, clip = saved_highlight(db, project_id, clip_id, revision)
        limits = queue.limits(db)
        if action != "preview" and queue.available_mb() < limits.reserve_mb:
            raise HTTPException(409, "RAM belum cukup. Gunakan antrean render.")
        db.close()
        report = {}

        def evaluate_output(file, camera, cues, *, effective=settings):
            report.update(clip_quality.evaluate(file, clip, data["segments"], cues, effective, camera))

        token = queue.threads.set(limits.threads)
        try:
            camera, output = vertical.produce(path, revision, clip, data["segments"], settings,
                                              preview_at=at if action == "preview" else None,
                                              sample_at=at if action == "sample" else None,
                                              graphics_report=report if action == "preview" else None,
                                              on_export=evaluate_output if action == "render" else None)
        finally:
            queue.threads.reset(token)
        saved_highlight(db, project_id, clip_id, revision)
    if action == "sample":
        headers = {"Cache-Control": "private, no-store"}
        if camera is not None and camera.canvas_status:
            headers["X-Canvas-Status"] = camera.canvas_status
        return Response(content=output, media_type="video/mp4", headers=headers)
    if action == "preview":
        return dict(image=base64.b64encode(output).decode("ascii"), kind=camera.kind,
                    caption_action=camera.caption_action, streamer=bool(camera.streamer), canvas_status=camera.canvas_status,
                    **({"graphics": report} if settings.graphics else {}),
                    position=camera.at(at), zoom=round(camera.zoom, 2))
    return Response(content=output, media_type="video/mp4", headers={
        "X-Clip-Quality": json.dumps(report, separators=(",", ":")),
        "Content-Disposition": f'attachment; filename="highlight-{clip_id}-{settings.layout}.mp4"',
        "Cache-Control": "private, no-store",
    })


@app.get("/api/v1/projects/{project_id}/highlights/{clip_id}/subtitles.{extension}")
def highlight_subtitles(project_id: str, clip_id: str, extension: Literal["srt", "vtt"],
                        revision: str, timeline: Literal["clip", "source"] = "clip",
                        db: Session = Depends(get_db)):
    _, data, clip = saved_highlight(db, project_id, clip_id, revision)
    items = subtitles.cues(data["segments"], clip)
    if not items:
        raise HTTPException(409, "Tidak ada teks dalam rentang ini.")
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    if timeline == "clip":
        headers["Content-Disposition"] = f'attachment; filename="highlight-{clip_id}.{extension}"'
    content = subtitles.render(items, extension,
                               offset_ms=round((clip["start"] if timeline == "clip" else clip.get("media_origin", 0))*1000))
    media = "text/vtt" if extension == "vtt" else "application/x-subrip; charset=utf-8"
    return Response(content=content, media_type=media, headers=headers)


@app.get("/api/v1/projects/{project_id}/dialogue/ranges")
def dialogue_ranges(project_id: str, db: Session = Depends(get_db)):
    with review.exclusive():
        project = db.get(Project, project_id)
        range_import.require_full(project)
        data, _ = review.snapshot(project)
        return review.ranges(review.read_audio(project), data["segments"])


@app.post("/api/v1/projects/{project_id}/dialogue/preview")
def preview_dialogue(project_id: str, selection: review.Selection, db: Session = Depends(get_db)):
    with review.exclusive():
        project = db.get(Project, project_id)
        if project is None:
            raise HTTPException(404, "Proyek tidak ditemukan.")
        range_import.require_full(project)
        hints = dictionary.hints(db, project, selection.profile, selection.terms)
        return review.preview(project, selection, hints=hints)


@app.post("/api/v1/projects/{project_id}/dialogue/save", response_model=ProjectRead)
def save_dialogue(project_id: str, change: review.Correction, db: Session = Depends(get_db)):
    with review.exclusive():
        queue.assert_unlocked(db, project_id)
        project = db.get(Project, project_id)
        range_import.require_full(project)
        data = review.corrected(project, change)
        db.refresh(project)
        original, revision = review.snapshot(project)
        if review.token(revision, change) != change.revision:
            raise HTTPException(409, "Proyek berubah. Muat pratinjau baru.")
        previous = next((s["text"] for s in original["segments"] if s["id"] == change.segment_id), "")
        dictionary.learn(db, project, change, previous)
        checkpoints.discard(db, project)
        # Write the inactive copy. A failed write or commit leaves the current JSON intact.
        folder = Path(project.video_path).parent
        path = next(folder / name for name in review.REVIEW_FILES
                    if str(folder / name) != project.transcript_path)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        project.transcript_path = str(path)
        project.transcription_language = data["language"]
        project.status = "transcribed"
        project.transcription_error = None
        db.commit()
        db.refresh(project)
        return project


@app.get("/api/v1/projects/{project_id}/vocabulary")
def list_vocabulary(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Proyek tidak ditemukan.")
    entries = dictionary.entries(db, project_id)
    return dict(entries=entries, hints=dictionary.choose(entries) if project.dictionary_enabled else "")


@app.put("/api/v1/projects/{project_id}/vocabulary", response_model=ProjectRead)
def toggle_vocabulary(project_id: str, setting: DictionarySetting, db: Session = Depends(get_db)):
    with review.exclusive():
        project = db.get(Project, project_id)
        if project is None:
            raise HTTPException(404, "Proyek tidak ditemukan.")
        project.dictionary_enabled = setting.enabled
        db.commit()
        db.refresh(project)
        return project


@app.delete("/api/v1/projects/{project_id}/vocabulary/{profile}/{key}", status_code=204)
def remove_term(project_id: str, profile: str, key: str, db: Session = Depends(get_db)):
    with review.exclusive():
        if not dictionary.forget(db, project_id, profile, key):
            raise HTTPException(404, "Istilah tidak ditemukan di proyek ini.")
        db.commit()


@app.get("/api/v1/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    return project


@app.delete("/api/v1/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Proyek tidak ditemukan.")
    if project.status == "transcribing":
        raise HTTPException(status_code=409, detail="Tunggu transkripsi selesai sebelum menghapus proyek.")
    queue.clear_project(db, project)
    if project.video_path:
        import shutil
        shutil.rmtree(Path(project.video_path).parent, ignore_errors=True)
    dictionary.forget(db, project_id)
    checkpoints.discard(db, project)
    db.execute(delete(HighlightSelection).filter_by(project_id=project_id))
    db.delete(project)
    db.commit()
    return None
