"""Persistent progress for the local, single-worker transcription queue."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from sqlalchemy import delete, select

from database_models import Project, TranscriptionJob, TranscriptionPart
from worker_limits import available_mb, threads

RATE = 16000
WINDOW = 300 * RATE
LOOKAHEAD = 25 * RATE
MISMATCH = "Video, model, kamus atau pengaturan berubah. Mulai transkripsi dari awal."


class Paused(Exception):
    pass


def model_size():
    return os.getenv("WHISPER_MODEL_SIZE", "small").strip() or "small"


def signature(project, mode, terms):
    video = Path(project.video_path)
    stat = video.stat()
    # Bump the version when the decoder, VAD or window policy changes.
    values = [1, project.id, video.name, stat.st_size, stat.st_mtime_ns,
              project.video_duration_seconds, mode, terms, model_size()]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def discard(db, project):
    if project.transcription_progress is not None:
        db.execute(delete(TranscriptionPart).filter_by(project_id=project.id))
        project.transcription_progress = None
        db.flush()


def recover_interrupted(db, exclude=None):
    work = select(Project).filter_by(status="transcribing")
    if exclude is not None:
        work = work.where(Project.id.not_in(exclude))
    for project in db.scalars(work):
        job = project.transcription_progress
        if job:
            job.pause_requested = False
            project.status = "transcription_paused"
        else:
            project.status = "transcription_failed"
            project.transcription_error = "Proses terputus. Jalankan ulang transkripsi."


def read_window(path, start):
    """Seek to the active window, including enough context for the last VAD region."""
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-threads", str(threads.get()),
         "-filter_threads", str(threads.get()), "-ss", str(start / RATE), "-i", path,
         "-map", "0:a:0", "-t", str((WINDOW + LOOKAHEAD) / RATE),
         "-af", f"aresample={RATE}:async=1:first_pts=0",
         "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"],
        capture_output=True, timeout=180,
    )
    if result.returncode:
        raise RuntimeError("Audio video tidak dapat dibaca. Periksa FFmpeg dan trek audio.")
    return np.frombuffer(result.stdout, dtype="<i2").astype(np.float32) / 32768


class Checkpoint:
    def __init__(self, db, project, mode, terms):
        self.db = db
        self.project_id = project.id
        self.job = job = project.transcription_progress
        if job.mode != mode or job.signature != signature(project, mode, terms):
            raise RuntimeError(MISMATCH)
        self.path = project.video_path
        self.video_duration = project.video_duration_seconds or 0
        self.long = self.video_duration > 600
        self.start = job.window_start
        self.skip = job.window_done
        self.digest = job.window_hash
        self.stats = deepcopy(job.stats)
        self.rows = []
        parts = db.scalars(select(TranscriptionPart).filter_by(project_id=project.id)
                           .order_by(TranscriptionPart.ordinal))
        count = 0
        for part in parts:
            if part.ordinal != count:
                raise RuntimeError("Checkpoint tidak lengkap. Mulai transkripsi dari awal.")
            self.rows.extend(part.segments)
            count += 1
        if count != job.completed:
            raise RuntimeError("Checkpoint tidak lengkap. Mulai transkripsi dari awal.")
        self.completed = count
        self.commit_or_pause()

    def commit_or_pause(self):
        # Save the completed work and read a concurrent pause request in the
        # same transaction. Release the connection before the next inference.
        self.db.flush()
        self.db.refresh(self.job, ["pause_requested"])
        pause = self.job.pause_requested
        self.db.commit()
        if pause:
            raise Paused
        if available_mb() < 256:
            raise Paused("RAM tersedia kurang dari 256 MiB. Kosongkan RAM lalu lanjutkan transkripsi.")

    def window(self, audio, spans):
        digest = hashlib.sha256(audio)
        digest.update(json.dumps(spans, sort_keys=True).encode())
        if self.digest and self.digest != digest.hexdigest():
            raise RuntimeError(MISMATCH)
        self.digest = digest.hexdigest()
        # A codec can return slightly less than the requested lookahead, even
        # when there are hours left. Only the core window defines completion.
        self.last = not self.long or len(audio) <= WINDOW
        self.limit = len(audio) if self.last else WINDOW
        # Carry a crossing utterance to its end. The next read starts after it.
        self.advance = self.limit
        if self.skip > len(spans):
            raise RuntimeError(MISMATCH)

    def save(self, end, segments, stats):
        self.db.add(TranscriptionPart(project_id=self.project_id,
                                      ordinal=self.completed, segments=segments))
        self.completed += 1
        self.job.completed = self.completed
        self.job.window_done += 1
        self.job.window_hash = self.digest
        self.job.processed = self.start + end
        self.job.stats = deepcopy(stats)
        self.commit_or_pause()

    def advance_window(self):
        self.start += self.advance
        self.skip = 0
        self.digest = None
        self.job.window_start = self.job.processed = self.start
        self.job.window_done = 0
        self.job.window_hash = None
        self.commit_or_pause()
