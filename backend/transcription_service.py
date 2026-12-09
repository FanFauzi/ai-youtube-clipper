from __future__ import annotations

import gc
import json
import threading
from pathlib import Path

from sqlalchemy.orm import Session

from main import Project, SessionLocal

# Keep CPU inference single-file and sequential on modest RAM machines.
_TRANSCRIPTION_LOCK = threading.Lock()


def transcribe_project(project_id: str) -> None:
    """Run local Whisper transcription and persist timestamped segments as JSON."""
    with _TRANSCRIPTION_LOCK:
        db: Session = SessionLocal()
        try:
            project = db.get(Project, project_id)
            if project is None:
                return
            if not project.video_path or not Path(project.video_path).is_file():
                project.status = "transcription_failed"
                project.transcription_error = "File video proyek tidak ditemukan."
                db.commit()
                return

            project.status = "transcribing"
            project.transcription_error = None
            db.commit()

            from faster_whisper import WhisperModel

            model = WhisperModel(
                "base",
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                num_workers=1,
            )
            segments, info = model.transcribe(
                project.video_path,
                beam_size=1,
                vad_filter=True,
                word_timestamps=False,
            )

            transcript_segments = []
            for index, segment in enumerate(segments):
                text = segment.text.strip()
                if not text:
                    continue
                transcript_segments.append({
                    "id": index,
                    "start": round(float(segment.start), 3),
                    "end": round(float(segment.end), 3),
                    "text": text,
                })

            if not transcript_segments:
                raise RuntimeError("Tidak ada ucapan yang berhasil dikenali dari video.")

            transcript_path = Path(project.video_path).parent / "transcript.json"
            transcript_path.write_text(
                json.dumps(
                    {
                        "language": info.language,
                        "language_probability": round(float(info.language_probability), 4),
                        "duration": round(float(info.duration), 3),
                        "segments": transcript_segments,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            project.transcript_path = str(transcript_path)
            project.transcription_language = info.language
            project.status = "transcribed"
            project.transcription_error = None
            db.commit()

            del model
            gc.collect()
        except Exception as exc:
            db.rollback()
            failed = db.get(Project, project_id)
            if failed is not None:
                failed.status = "transcription_failed"
                failed.transcription_error = str(exc)[:1000]
                db.commit()
            gc.collect()
        finally:
            db.close()
