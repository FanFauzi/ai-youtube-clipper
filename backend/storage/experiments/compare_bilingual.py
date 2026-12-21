"""Compare the working-tree app with single-language and speaker-focused ASR."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter, process_time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import soundfile as sf

from benchmark_wer import peak_rss_mib
from evaluate_diarization_wer import (
    DECODE, GAP_SECONDS, RATE, ROOT, WHISPER, diarize, load_pipeline, select_audio,
)
from prepare_fleurs import CACHE
from wer import score, summarize

BACKEND = ROOT.parents[1]
OUTPUT = ROOT / "comparison_data"
METHODS = ("bilingual", "baseline", "diarized")


def mix(target, other, overlap):
    """Match RMS, leave 0.5 s between speakers or overlap the files by 3 s."""
    offset = len(target) + (-3 * RATE if overlap else RATE // 2)
    mixed = np.zeros(max(len(target), offset + len(other)), dtype=np.float32)
    for start, signal in ((0, target), (offset, other)):
        rms = float(np.sqrt(np.mean(signal ** 2)))
        if not rms:
            raise ValueError("Silent source")
        mixed[start:start + len(signal)] += signal / rms
    return mixed * (0.9 / np.max(np.abs(mixed)))


def load_cases(include_game):
    references = json.loads((CACHE / "references.json").read_text(encoding="utf-8"))
    seen = set()

    def source(key):
        audio, rate = sf.read(CACHE / f"{key}.wav", dtype="float32")
        if rate != RATE or audio.ndim != 1:
            raise ValueError(f"Expected mono 16 kHz for {key}")
        digest = hashlib.sha256(audio.tobytes()).hexdigest()
        if digest in seen:
            raise ValueError(f"Repeated recording: {key}")
        seen.add(digest)
        return audio, references[key]["text"]

    for key in ("id_id_0", "id_id_1", "id_id_2", "en_us_0", "en_us_2"):
        audio, text = source(key)
        yield key, audio, text, key[:2], None
    for name, first, second in (("turns", "id_id_3", "en_us_3"),
                                ("overlap", "id_id_6", "en_us_4")):
        target, text = source(first)
        other, extra = source(second)
        all_words = text + " " + extra if name == "turns" else None
        yield name, mix(target, other, name == "overlap"), text, "id", all_words
    if include_game:
        audio, rate = sf.read(ROOT / "sample_stereo_original_30s.wav", dtype="float32", always_2d=True)
        if rate != RATE:
            raise ValueError("Expected 16 kHz game sample")
        reference = json.loads((ROOT / "reference.example.json").read_text(encoding="utf-8"))
        yield "game", audio.mean(axis=1), " ".join(s["text"] for s in reference["samples"]), "id", None


def target_label(turns, name):
    # Anchor the target using time only, without looking at the WER or transcript.
    start, end = (2.24, 4.05) if name == "game" else (0, 4)
    durations = defaultdict(float)
    for turn in turns:
        length = min(end, turn["end"]) - max(start, turn["start"])
        if length > 0:
            durations[turn["speaker"]] += length
    return max(durations, key=durations.get, default=None)


def run_app(service, model, path):
    """Exercise transcribe_project with the real decoder and an isolated DB stand-in."""
    project = SimpleNamespace(video_path=str(path), status="new")
    session = Mock()
    session.get.return_value = project
    main = SimpleNamespace(SessionLocal=lambda: session, Project=object)

    def reuse_model(size, **kwargs):
        if dict(model_size_or_path=size, **kwargs) != WHISPER:
            raise ValueError("Model settings differ from benchmark")
        return model

    if "main" in sys.modules:
        raise RuntimeError("Run the benchmark outside the API process")
    sys.modules["main"] = main
    try:
        with patch("faster_whisper.WhisperModel", reuse_model):
            service.transcribe_project("benchmark")
    finally:
        del sys.modules["main"]
    if project.status != "transcribed":
        raise RuntimeError(project.transcription_error)
    data = json.loads(Path(project.transcript_path).read_text(encoding="utf-8"))
    segments = data["segments"]
    return " ".join(seg["text"] for seg in segments), Counter(seg["language"] for seg in segments)


def run_case(name, signal, text, language, full_text, method, model, pipeline, service, output_dir):
    folder = output_dir / name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "input.wav"
    # All paths receive the same mono PCM16, with no resampling.
    sf.write(path, signal, RATE, subtype="PCM_16")
    result = {"case": name, "seconds": len(signal) / RATE, "reference": text,
              "audio_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    start, cpu = perf_counter(), process_time()
    if method == "bilingual":
        hypothesis, result["languages"] = run_app(service, model, path)
    else:
        audio, _ = sf.read(path, dtype="float32")
        if pipeline is not None:
            turns, result["diarization_seconds"] = diarize(audio[:, None], pipeline)
            speaker = target_label(turns, name)
            result.update(speaker=speaker, turns=turns)
            audio = select_audio(audio, turns, speaker, 0, len(audio), int(GAP_SECONDS * RATE))
        result["input_seconds"] = len(audio) / RATE
        hypothesis = ""
        if len(audio):
            segments, _ = model.transcribe(audio, **{**DECODE, "language": language})
            hypothesis = " ".join(seg.text.strip() for seg in segments)
    result.update(wall_seconds=perf_counter() - start, cpu_seconds=process_time() - cpu,
                  hypothesis=hypothesis, **summarize([score(text, hypothesis)]))
    if full_text:
        result["all_speech"] = summarize([score(full_text, hypothesis)])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("--game", action="store_true", help="Include the local streamer recording.")
    parser.add_argument("--service-dir", type=Path, help="Directory of an alternate trusted transcription_service.py")
    args = parser.parse_args()
    output_dir = OUTPUT
    if args.service_dir is not None:
        if args.method != "bilingual" or not (args.service_dir / "transcription_service.py").is_file():
            parser.error("--service-dir requires bilingual and a local transcription_service.py")
        output_dir = OUTPUT / "alternate"
    os.environ.update(HF_HUB_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0", WHISPER_MODEL_SIZE="small")
    sys.path.insert(0, str(args.service_dir or BACKEND))
    import transcription_service as service
    from faster_whisper import WhisperModel

    cases = list(load_cases(args.game))
    pipeline = load_pipeline(False) if args.method == "diarized" else None
    model = WhisperModel(**WHISPER, local_files_only=True)
    rows = []
    report = {
        "method": args.method, "model": WHISPER, "cases": rows,
        "service_sha256": hashlib.sha256(Path(service.__file__).read_bytes()).hexdigest(),
    }
    for case in cases:
        row = run_case(*case, args.method, model, pipeline, service, output_dir)
        rows.append(row)
        report["peak_mib"] = peak_rss_mib()
        output = output_dir / f"{args.method}.json"
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{args.method} {row['case']}: {row['errors']}/{row['words']}, "
              f"{row['wall_seconds']:.2f} s", flush=True)


if __name__ == "__main__":
    main()
