from __future__ import annotations

import gc
import json
import os
import threading
from collections import Counter
from pathlib import Path

# Keep CPU inference single-file and sequential on modest RAM machines.
_TRANSCRIPTION_LOCK = threading.Lock()

SAMPLE_RATE = 16_000
CHUNK_SECONDS = 30


def transcribe_project(project_id: str) -> None:
    """Transcribe bilingual audio using automatic language detection per audio chunk."""
    from main import Project, SessionLocal

    with _TRANSCRIPTION_LOCK:
        db = SessionLocal()
        model = None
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
            from faster_whisper.audio import decode_audio

            # Defaults remain conservative for an 8 GB RAM / CPU-only computer.
            model_size = os.getenv("WHISPER_MODEL_SIZE", "base").strip() or "base"
            model = WhisperModel(
                model_size,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                num_workers=1,
            )

            # Decode once, then redetect language for each 30-second window.
            # This avoids forcing Indonesian on English portions of bilingual videos.
            audio = decode_audio(project.video_path, sampling_rate=SAMPLE_RATE)
            chunk_samples = CHUNK_SECONDS * SAMPLE_RATE
            transcript_segments = []
            language_counts: Counter[str] = Counter()
            probability_sum = 0.0
            probability_count = 0
            segment_id = 0

            for chunk_start_sample in range(0, len(audio), chunk_samples):
                chunk = audio[chunk_start_sample:chunk_start_sample + chunk_samples]
                if len(chunk) == 0:
                    continue

                chunk_start_seconds = chunk_start_sample / SAMPLE_RATE
                segments, info = model.transcribe(
                    chunk,
                    language=None,
                    beam_size=5,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 500},
                    word_timestamps=False,
                    condition_on_previous_text=False,
                    compression_ratio_threshold=2.4,
                    log_prob_threshold=-1.0,
                    no_speech_threshold=0.6,
                )

                chunk_segments = []
                for segment in segments:
                    text = segment.text.strip()
                    if not text:
                        continue
                    chunk_segments.append({
                        "id": segment_id,
                        "start": round(chunk_start_seconds + float(segment.start), 3),
                        "end": round(chunk_start_seconds + float(segment.end), 3),
                        "text": text,
                        "language": info.language,
                    })
                    segment_id += 1

                # Count only windows where speech was actually returned.
                if chunk_segments:
                    detected_language = info.language or "unknown"
                    language_counts[detected_language] += 1
                    probability_sum += float(info.language_probability or 0.0)
                    probability_count += 1
                    transcript_segments.extend(chunk_segments)

            if not transcript_segments:
                raise RuntimeError("Tidak ada ucapan yang berhasil dikenali dari video.")

            detected_languages = sorted(language_counts)
            overall_language = (
                detected_languages[0]
                if len(detected_languages) == 1
                else "mixed"
            )
            average_probability = (
                probability_sum / probability_count if probability_count else 0.0
            )

            transcript_path = Path(project.video_path).parent / "transcript.json"
            transcript_path.write_text(
                json.dumps(
                    {
                        "language": overall_language,
                        "detected_languages": detected_languages,
                        "language_chunk_counts": dict(language_counts),
                        "language_probability": round(average_probability, 4),
                        "duration": round(len(audio) / SAMPLE_RATE, 3),
                        "segments": transcript_segments,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            project.transcript_path = str(transcript_path)
            project.transcription_language = overall_language
            project.status = "transcribed"
            project.transcription_error = None
            db.commit()

        except Exception as exc:
            db.rollback()
            failed = db.get(Project, project_id)
            if failed is not None:
                failed.status = "transcription_failed"
                failed.transcription_error = str(exc)[:1000]
                db.commit()
            gc.collect()
        finally:
            if model is not None:
                del model
            gc.collect()
            db.close()
