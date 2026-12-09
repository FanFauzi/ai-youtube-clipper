from __future__ import annotations

import gc
import json
import os
import threading
from pathlib import Path

# Keep CPU inference single-file and sequential on modest RAM machines.
_TRANSCRIPTION_LOCK = threading.Lock()


def transcribe_project(project_id: str) -> None:
    """Run local Indonesian Whisper transcription and persist timestamped segments."""
    from main import Project, SessionLocal

    with _TRANSCRIPTION_LOCK:
        db = SessionLocal()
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

            # Defaults are intentionally modest for the target 8 GB RAM / CPU setup.
            model_size = os.getenv("WHISPER_MODEL_SIZE", "base").strip() or "base"
            language = os.getenv("WHISPER_LANGUAGE", "id").strip() or "id"
            model = WhisperModel(
                model_size,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                num_workers=1,
            )
            segments, info = model.transcribe(
                project.video_path,
                language=language,
                beam_size=3,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
                word_timestamps=False,
                condition_on_previous_text=False,
                compression_ratio_threshold=2.4,
                log_prob_threshold=-1.0,
                no_speech_threshold=0.6,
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
