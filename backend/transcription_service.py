from __future__ import annotations

import gc
import json
import os
import string
import threading
from collections import Counter
from pathlib import Path

# Keep CPU inference single-file and sequential on modest RAM machines.
_TRANSCRIPTION_LOCK = threading.Lock()

SAMPLE_RATE = 16_000
CHUNK_SECONDS = 20
ALLOWED_LANGUAGES = ("id", "en")


def _transcribe_candidate(model, audio_chunk, language: str):
    """Run one forced-language candidate and return its segments and quality score."""
    segments, _info = model.transcribe(
        audio_chunk,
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

    materialized = list(segments)
    speech_segments = []
    quality_values = []

    for segment in materialized:
        text = segment.text.strip()
        # Ignore empty and punctuation-only hallucinations.
        if not text or not text.strip(string.punctuation + "。，！？、…"):
            continue

        no_speech = float(getattr(segment, "no_speech_prob", 0.0) or 0.0)
        avg_logprob = float(getattr(segment, "avg_logprob", -2.0) or -2.0)
        compression = float(getattr(segment, "compression_ratio", 0.0) or 0.0)

        if no_speech >= 0.85 or avg_logprob < -1.2 or compression > 3.0:
            continue

        speech_segments.append(segment)
        # Prefer coherent speech, while penalizing repetition-like output.
        quality_values.append(
            avg_logprob - max(0.0, compression - 2.0) * 0.25 - no_speech * 0.5
        )

    if not quality_values:
        return [], float("-inf")

    return speech_segments, sum(quality_values) / len(quality_values)


def transcribe_project(project_id: str) -> None:
    """Transcribe Indonesian/English audio by scoring both language candidates per chunk."""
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

            # CPU int8 and a single worker keep memory use suitable for an 8 GB PC.
            model_size = os.getenv("WHISPER_MODEL_SIZE", "base").strip() or "base"
            model = WhisperModel(
                model_size,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                num_workers=1,
            )

            audio = decode_audio(project.video_path, sampling_rate=SAMPLE_RATE)
            chunk_samples = CHUNK_SECONDS * SAMPLE_RATE
            total_duration = len(audio) / SAMPLE_RATE
            transcript_segments = []
            language_counts: Counter[str] = Counter()
            selected_scores = []
            segment_id = 0

            for chunk_start_sample in range(0, len(audio), chunk_samples):
                chunk = audio[chunk_start_sample:chunk_start_sample + chunk_samples]
                if len(chunk) == 0:
                    continue

                chunk_start_seconds = chunk_start_sample / SAMPLE_RATE
                chunk_duration = len(chunk) / SAMPLE_RATE
                candidates = []

                # User confirmed the source contains Indonesian and English only.
                # Score both candidates so Whisper cannot label this audio as Malayalam.
                for candidate_language in ALLOWED_LANGUAGES:
                    candidate_segments, candidate_score = _transcribe_candidate(
                        model, chunk, candidate_language
                    )
                    candidates.append(
                        (candidate_score, candidate_language, candidate_segments)
                    )

                best_score, best_language, best_segments = max(
                    candidates, key=lambda item: item[0]
                )
                if not best_segments or best_score == float("-inf"):
                    continue

                language_counts[best_language] += 1
                selected_scores.append(best_score)

                for segment in best_segments:
                    # Clamp relative timestamps to this chunk to prevent boundary drift.
                    relative_start = min(max(float(segment.start), 0.0), chunk_duration)
                    relative_end = min(max(float(segment.end), relative_start), chunk_duration)
                    if relative_end <= relative_start:
                        continue

                    transcript_segments.append({
                        "id": segment_id,
                        "start": round(chunk_start_seconds + relative_start, 3),
                        "end": round(chunk_start_seconds + relative_end, 3),
                        "text": segment.text.strip(),
                        "language": best_language,
                    })
                    segment_id += 1

            if not transcript_segments:
                raise RuntimeError(
                    "Tidak ada ucapan Indonesia atau Inggris yang berhasil dikenali. "
                    "Coba periksa audio atau gunakan model tiny/base/small."
                )

            transcript_segments.sort(key=lambda item: (item["start"], item["end"]))
            for index, item in enumerate(transcript_segments):
                item["id"] = index

            detected_languages = sorted(language_counts)
            overall_language = (
                detected_languages[0]
                if len(detected_languages) == 1
                else "mixed"
            )

            transcript_path = Path(project.video_path).parent / "transcript.json"
            transcript_path.write_text(
                json.dumps(
                    {
                        "language": overall_language,
                        "detected_languages": detected_languages,
                        "language_chunk_counts": dict(language_counts),
                        "language_probability": None,
                        "candidate_scoring": "forced id/en; mean segment log-probability with repetition/no-speech penalties",
                        "duration": round(total_duration, 3),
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
