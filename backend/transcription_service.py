from __future__ import annotations

import gc
import json
import os
import re
import subprocess
import threading
import unicodedata
from collections import Counter
from pathlib import Path

import language_routing as routing

_TRANSCRIPTION_LOCK = threading.Lock()

SAMPLE_RATE = 16_000
CHUNK_SECONDS = 20
SILENCE_MS = 800
ALLOWED_LANGUAGES = ("id", "en")


def _transcribe_candidate(model, audio, language: str, learned_terms="") -> list[dict]:
    """Decode one speech region. Both languages use the same VAD boundaries."""
    segments, _ = model.transcribe(
        audio,
        language=language,
        beam_size=3,
        temperature=0.0,
        vad_filter=False,
        word_timestamps=False,
        condition_on_previous_text=False,
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.6,
        **({"hotwords": learned_terms} if learned_terms and language == "id" else {}),
    )
    results = []
    duration = len(audio) / SAMPLE_RATE
    for segment in segments:
        text = segment.text.strip()
        if not any(char.isalnum() for char in text):
            continue

        no_speech = float(getattr(segment, "no_speech_prob", 0.0) or 0.0)
        logprob = getattr(segment, "avg_logprob", None)
        compression = float(getattr(segment, "compression_ratio", 0.0) or 0.0)
        if logprob is None or logprob < -1.2 or no_speech >= 0.85 or compression > 3.0:
            continue

        start = max(0.0, float(segment.start))
        end = min(duration, float(segment.end))
        if end <= start:
            continue
        results.append({
            "start": start,
            "end": end,
            "text": text,
            "language": language,
            "quality": logprob - max(0.0, compression - 2.0) * 0.25 - no_speech * 0.5,
        })
    return results


def _compete(first: dict, second: dict) -> bool:
    """Competing decodes can have entirely different text or segmentation."""
    overlap = min(first["end"], second["end"]) - max(first["start"], second["start"])
    shorter = min(first["end"] - first["start"], second["end"] - second["start"])
    return overlap >= 0.5 * shorter


def _align_matching_phrases(candidates: list[dict]) -> list[dict]:
    """A long timestamp can cover several utterances but only name one of them."""
    phrases = [
        re.findall(r"\w+", unicodedata.normalize("NFKC", s["text"]).casefold())
        for s in candidates
    ]
    aligned = []
    for segment, words in zip(candidates, phrases):
        if len(words) >= 2:
            # Only narrow a span when the other decoder puts this exact phrase
            # in one unambiguous subinterval. Never move it to another utterance.
            matches = [
                other for other, phrase in zip(candidates, phrases)
                if other["language"] != segment["language"] and words == phrase
                and segment["start"] <= other["start"] and other["end"] <= segment["end"]
            ]
            if len(matches) == 1:
                segment = {**segment, "start": matches[0]["start"], "end": matches[0]["end"]}
        aligned.append(segment)
    return aligned


def _merge_candidates(candidates: list[dict]) -> list[dict]:
    """Keep the strongest candidate for each interval, allowing small timing overlaps."""
    ranked = sorted(_align_matching_phrases(candidates), key=lambda s: (
        -s["quality"], -(s["end"] - s["start"]), s["start"],
        ALLOWED_LANGUAGES.index(s["language"]), s["text"],
    ))
    selected = []
    for candidate in ranked:
        if not any(_compete(candidate, other) for other in selected):
            selected.append(candidate)
    return sorted(selected, key=lambda s: (s["start"], s["end"]))


def _decode_region(model, region, learned_terms, mode, stats):
    duration = len(region) / SAMPLE_RATE
    if mode == "adaptive":
        with model.region():
            primary = routing.preferred(model, region, duration, ALLOWED_LANGUAGES)
            first = primary or ALLOWED_LANGUAGES[0]
            candidates = _transcribe_candidate(model, region, first, learned_terms)
            if primary and routing.reliable(candidates, duration):
                stats["single"][first] += 1
            else:
                second = next(lang for lang in ALLOWED_LANGUAGES if lang != first)
                candidates.extend(_transcribe_candidate(model, region, second, learned_terms))
                stats["dual"] += 1
            stats["encoder_reuses"] += model.reused
    else:
        candidates = []
        for language in ALLOWED_LANGUAGES:
            candidates.extend(_transcribe_candidate(model, region, language, learned_terms))
        stats["dual"] += 1
    return _merge_candidates(candidates)


def _transcribe_audio(model, audio, learned_terms="", *, mode="dual", diagnostics=None) -> list[dict]:
    from faster_whisper.vad import get_speech_timestamps

    # Whisper's built-in VAD concatenates speech before decoding, which can
    # assign the same average log probability to several different utterances.
    spans = get_speech_timestamps(
        audio, sampling_rate=SAMPLE_RATE, min_silence_duration_ms=SILENCE_MS,
        max_speech_duration_s=CHUNK_SECONDS,
    )
    stats = dict(mode=mode, dual=0, single={"id": 0, "en": 0}, encoder_reuses=0)
    transcript = []
    for span in spans:
        offset = span["start"] / SAMPLE_RATE
        region = audio[span["start"]:span["end"]]
        for segment in _decode_region(model, region, learned_terms, mode, stats):
            start = round(offset + segment["start"], 3)
            end = round(offset + segment["end"], 3)
            if end > start:
                transcript.append({
                    "id": len(transcript),
                    "start": start,
                    "end": end,
                    "text": segment["text"],
                    "language": segment["language"],
                })
    if diagnostics is not None:
        diagnostics.update(stats, regions=len(spans), decodes=len(spans) + stats["dual"])
    return transcript


def focus_interpreter() -> Path:
    venv = Path(__file__).resolve().parent / ".venv-diarization"
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _turn_mode(project_id: str) -> str:
    mode = os.getenv("FOCUS_CROSS_TURN", "off").strip()
    if mode == "shadow":
        return mode
    allowed = {s.strip() for s in os.getenv("FOCUS_CROSS_TURN_PROJECTS", "").split(",")}
    if mode == "pilot" and project_id and project_id in allowed:
        return mode
    return "off"


def _run_focus(audio, anchor: tuple[float, float], *, cross_turn="off", learned_terms="") -> dict:
    """Keep Pyannote out of the web server and use the app's compatible audio decoder."""
    worker = Path(__file__).resolve().with_name("streamer_focus.py")
    try:
        result = subprocess.run(
            [str(focus_interpreter()), str(worker), str(anchor[0]), str(anchor[1]), cross_turn],
            input=audio.tobytes(), capture_output=True, check=False,
            env={**os.environ, "FOCUS_LEARNED_TERMS": learned_terms},
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Environment .venv-diarization belum tersedia.") from exc
    if result.returncode:
        # Avoid exposing tracebacks, environment paths or tokens in project metadata.
        messages = result.stderr.decode("utf-8", errors="replace").splitlines()
        if messages and messages[-1].startswith(("Contoh ambigu.", "Tidak ditemukan suara",
                                                "Rentang contoh suara")):
            raise RuntimeError(messages[-1])
        raise RuntimeError(
            "Fokus streamer gagal. Periksa .venv-diarization dan cache Pyannote serta Whisper small."
        )
    return json.loads(result.stdout)


def transcribe_project(project_id: str, anchor: tuple[float, float] | None = None,
                       *, learned_terms="", language_mode="dual") -> None:
    """Run the normal bilingual decoder or an explicitly requested streamer pass."""
    from main import Project, SessionLocal

    with _TRANSCRIPTION_LOCK:
        db = SessionLocal()
        model = None

        try:
            project = db.get(Project, project_id)

            if project is None:
                return

            if (
                not project.video_path
                or not Path(project.video_path).is_file()
            ):
                project.status = "transcription_failed"
                project.transcription_error = (
                    "File video proyek tidak ditemukan."
                )
                db.commit()
                return

            project.status = "transcribing"
            project.transcription_error = None
            db.commit()

            from faster_whisper.audio import decode_audio

            audio = decode_audio(project.video_path, sampling_rate=SAMPLE_RATE)
            if anchor is not None:
                data = _run_focus(audio, anchor, cross_turn=_turn_mode(project_id),
                                  learned_terms=learned_terms)
                data["anchor"] = {"start": anchor[0], "end": anchor[1]}
                filename = "transcript_streamer.json"
            else:
                from faster_whisper import WhisperModel

                model_type = WhisperModel
                if language_mode == "adaptive":
                    class AdaptiveWhisperModel(routing.RegionEncoder, WhisperModel):
                        pass

                    model_type = AdaptiveWhisperModel
                model = model_type(
                    os.getenv("WHISPER_MODEL_SIZE", "small").strip() or "small",
                    device="cpu", compute_type="int8", cpu_threads=2, num_workers=1,
                )
                diagnostics = {}
                segments = _transcribe_audio(model, audio, learned_terms, mode=language_mode,
                                             diagnostics=diagnostics)
                data = {
                    "duration": round(len(audio) / SAMPLE_RATE, 3),
                    "segments": segments,
                    "language_routing": diagnostics,
                    "transcription_method": ("Adaptive Indonesian/English per speech region"
                                             if language_mode == "adaptive" else
                                             "Indonesian and English candidates per speech region"),
                }
                filename = "transcript.json"

            language_counts = Counter(segment["language"] for segment in data["segments"])
            if not language_counts:
                raise RuntimeError("Tidak ada ucapan yang dikenali. Periksa audio atau rentang contoh.")
            detected_languages = sorted(language_counts)
            overall_language = detected_languages[0] if len(detected_languages) == 1 else "mixed"
            data.update(
                language=overall_language, detected_languages=detected_languages,
                language_segment_counts=dict(language_counts), language_probability=None,
            )
            transcript_path = Path(project.video_path).parent / filename
            transcript_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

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
