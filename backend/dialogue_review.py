"""Preview one missing utterance or existing caption. Only an explicit save changes it."""

import base64
from collections import Counter
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
from typing import Literal
import wave

from fastapi import HTTPException
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dialogue_asr import RATE, speech_regions, suggest, vocabulary
from transcription_service import _TRANSCRIPTION_LOCK

MAX_SECONDS = 25
REVIEW_FILES = ("transcript_reviewed_1.json", "transcript_reviewed_2.json")


@contextmanager
def exclusive():
    if not _TRANSCRIPTION_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Pemrosesan lokal sedang berjalan. Coba lagi setelah selesai.")
    try:
        yield
    finally:
        _TRANSCRIPTION_LOCK.release()


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    segment_id: int | None = Field(default=None, ge=0)
    profile: Literal["id", "jv", "su"] = "id"
    terms: str = Field(default="", max_length=160)

    @field_validator("terms")
    @classmethod
    def validate_terms(cls, value):
        return vocabulary(value)


class Correction(Selection):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    text: str = Field(min_length=1, max_length=1200)
    draft: str = Field(default="", max_length=1200)
    learn: Literal["project", "shared", "off"] = "project"
    learn_terms: list[str] | None = Field(default=None, max_length=6)


def snapshot(project, *, media_only=False):
    if project is None:
        raise HTTPException(404, "Proyek tidak ditemukan.")
    if project.status == "transcribing":
        raise HTTPException(409, "Tunggu transkripsi selesai.")
    if not project.video_path or not Path(project.video_path).is_file():
        raise HTTPException(409, "Video tidak tersedia.")
    video = Path(project.video_path)
    stat = video.stat()
    raw = b"{}"
    if project.transcript_path:
        path = Path(project.transcript_path)
        if not path.is_file():
            raise HTTPException(409, "Transkrip proyek tidak ditemukan. Jalankan transkripsi ulang.")
        raw = path.read_bytes()
    data = json.loads(raw)
    data.setdefault("segments", [])
    key = (project.id, None if media_only else project.updated_at, video.name, stat.st_size, stat.st_mtime_ns)
    revision = hashlib.sha256(str(key).encode() + raw).hexdigest()
    return data, revision


def read_audio(project):
    from faster_whisper.audio import decode_audio

    try:
        audio = decode_audio(project.video_path, sampling_rate=RATE)
    except Exception as exc:
        raise HTTPException(422, "Tidak dapat membaca audio video ini.") from exc
    if not len(audio):
        raise HTTPException(422, "Video tidak memiliki audio.")
    return audio


def ranges(audio, segments):
    """Subtract existing captions from speech before proposing time ranges."""
    duration = round(len(audio) / RATE, 3)
    cursor, free = 0, []
    for s in sorted(segments, key=lambda row: row["start"]):
        if cursor < s["start"]:
            free.append((cursor, s["start"]))
        cursor = max(cursor, s["end"])
    if cursor < duration:
        free.append((cursor, duration))
    gaps = []
    for a, b in speech_regions(audio) if free else []:
        for left, right in free:
            start, end = max(a, left), min(b, right)
            while end - start >= 0.4:
                stop = min(end, start + 10)
                gaps.append(dict(start=round(start, 3), end=round(stop, 3)))
                start = stop
    return dict(duration=duration, gaps=gaps, segments=[
        dict(id=s["id"], start=s["start"], end=s["end"], text=s["text"]) for s in segments])


def check_selection(data, selection, duration):
    a, b = selection.start, selection.end
    if (not 0 < b - a <= MAX_SECONDS + 1e-6 or b > duration + 0.001
            or round(a, 3) != a or round(b, 3) != b):
        raise HTTPException(422, "Pilih rentang dalam video hingga 25 detik dengan presisi milidetik.")
    for s in data["segments"]:
        if selection.segment_id is not None:
            if (s["id"], s["start"], s["end"]) == (selection.segment_id, a, b):
                return s["text"]
        elif s["start"] < b and a < s["end"]:
            raise HTTPException(409, "Rentang sudah berisi teks. Pilih segmen tersebut untuk mengoreksi.")
    if selection.segment_id is not None:
        raise HTTPException(409, "Segmen berubah. Buka kembali daftar dialog.")
    return ""


def token(revision, selection):
    fields = selection.model_dump(include=set(Selection.model_fields))
    return hashlib.sha256((revision + json.dumps(fields, sort_keys=True)).encode()).hexdigest()


def preview(project, selection, *, hints=None):
    data, revision = snapshot(project)
    audio = read_audio(project)
    old = check_selection(data, selection, len(audio) / RATE)
    clip = audio[round(selection.start * RATE):round(selection.end * RATE)]
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "none"))
        output.writeframes((np.clip(clip, -1, 1) * 32767).astype("<i2").tobytes())
    terms = selection.terms if hints is None else hints
    try:
        text, reason = suggest(clip, selection.profile, terms=terms)
    except Exception:
        # Audio and manual recovery remain usable even without a cached model.
        text, reason = "", "model_error"
    return dict(revision=token(revision, selection), previous=old, draft=text, reason=reason,
                hints=terms,
                audio=base64.b64encode(buffer.getvalue()).decode("ascii"))


def corrected(project, change):
    data, revision = snapshot(project)
    if change.revision != token(revision, change):
        raise HTTPException(409, "Video atau transkrip berubah. Muat pratinjau baru.")
    duration = data.get("duration") or len(read_audio(project)) / RATE
    check_selection(data, change, duration)
    text = " ".join(change.text.split())
    if not text:
        raise HTTPException(422, "Teks dialog tidak boleh kosong.")
    segments = [s for s in data["segments"] if s["id"] != change.segment_id]
    segments.append(dict(start=change.start, end=change.end, text=text, language=change.profile,
                         reviewed=True))
    segments.sort(key=lambda s: (s["start"], s["end"]))
    for index, segment in enumerate(segments):
        segment["id"] = index
    counts = Counter(s["language"] for s in segments)
    if not project.transcript_path:
        data["partial"] = True
    data.setdefault("transcription_method", "Manually reviewed excerpts")
    data.update(segments=segments, duration=round(duration, 3), language_segment_counts=dict(counts),
                language=next(iter(counts)) if len(counts) == 1 else "mixed",
                detected_languages=sorted(counts), language_probability=None)
    return data
