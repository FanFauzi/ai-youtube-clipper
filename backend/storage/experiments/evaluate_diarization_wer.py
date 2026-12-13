"""Compare baseline and exclusive speaker selection for local 16 kHz audio."""

import argparse
import gc
import json
import os
from pathlib import Path
from time import perf_counter

import numpy as np
import soundfile as sf

from wer import normalize, score, summarize

ROOT = Path(__file__).resolve().parent
RATE = 16_000
PIPELINE = "pyannote/speaker-diarization-community-1"
WHISPER = dict(model_size_or_path="small", device="cpu", compute_type="int8",
               cpu_threads=2, num_workers=1)
DECODE = dict(language="id", beam_size=1, best_of=1, temperature=0.0, vad_filter=False,
              condition_on_previous_text=False)
GAP_SECONDS = 0.25


def read_reference(path, frames):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    samples = data["samples"]
    if not data["speaker"] or not samples:
        raise ValueError("Label speaker dan sampel wajib diisi.")
    last = 0
    for item in samples:
        start, end = item["start"], item["end"]
        if not (last <= start < end <= frames / RATE and int(start * RATE) < int(end * RATE)):
            raise ValueError(f"Periksa urutan dan batas sampel {start}-{end}.")
        if not normalize(item["text"]):
            raise ValueError(f"Referensi kosong pada {start}-{end}.")
        last = end
    return data["speaker"], samples


def load_pipeline(allow_download):
    import torch
    from pyannote.audio import Pipeline

    torch.set_num_threads(2)
    pipeline = Pipeline.from_pretrained(
        PIPELINE, token=os.getenv("HF_TOKEN") if allow_download else None
    )
    if pipeline is None:
        raise RuntimeError("Periksa cache dan hak akses Pyannote.")
    pipeline.to(torch.device("cpu"))
    return pipeline


def diarize(audio, pipeline):
    import torch

    waveform = torch.from_numpy(audio.T.copy())
    start = perf_counter()
    result = pipeline({"waveform": waveform, "sample_rate": RATE})
    seconds = perf_counter() - start
    turns = [
        {"start": float(turn.start), "end": float(turn.end), "speaker": speaker}
        for turn, speaker in result.exclusive_speaker_diarization
    ]
    return turns, seconds


def select_audio(mono, turns, speaker, start, end, gap=0):
    """Intersect exclusive turns with [start, end) in sample coordinates."""
    parts = []
    for turn in turns:
        if turn["speaker"] != speaker:
            continue
        left = max(start, int(turn["start"] * RATE))
        right = min(end, int(turn["end"] * RATE))
        if left < right:
            if parts and gap:
                parts.append(np.zeros(gap, dtype=mono.dtype))
            parts.append(mono[left:right])
    return np.concatenate(parts) if parts else mono[:0]


def transcribe(model, audio, text):
    start = perf_counter()
    hypothesis = ""
    if audio.size:
        segments, _ = model.transcribe(audio, **DECODE)
        hypothesis = " ".join(segment.text.strip() for segment in segments).strip()
    seconds = perf_counter() - start
    return {
        "hypothesis": hypothesis,
        "input_seconds": len(audio) / RATE,
        "whisper_seconds": seconds,
        **summarize([score(text, hypothesis)]),
    }


def evaluate(model, mono, turns, speaker, item, *, full=False, save_audio=None):
    start = 0 if full else int(item["start"] * RATE)
    end = len(mono) if full else int(item["end"] * RATE)
    baseline = mono[start:end]
    selected = select_audio(
        mono, turns, speaker, start, end, int(GAP_SECONDS * RATE) if full else 0
    )
    if save_audio and selected.size:
        sf.write(save_audio, selected, RATE)
    return {
        **item,
        "identical_input": np.array_equal(baseline, selected),
        "baseline": transcribe(model, baseline, item["text"]),
        "diarized": transcribe(model, selected, item["text"]),
    }


def compare(rows, diarization_seconds):
    summary = {}
    for method in ("baseline", "diarized"):
        seconds = sum(row[method]["whisper_seconds"] for row in rows)
        summary[method] = {
            **summarize(row[method] for row in rows),
            "whisper_seconds": seconds,
            "inference_seconds": seconds + (diarization_seconds if method == "diarized" else 0),
        }
    summary["improvement_pp"] = summary["baseline"]["wer_percent"] - summary["diarized"]["wer_percent"]
    return {"results": rows, "summary": summary}


def print_summary(label, section):
    print(label, flush=True)
    for method in ("baseline", "diarized"):
        result = section["summary"][method]
        print(f"  {method}: WER {result['wer_percent']:.2f}% "
              f"({result['errors']}/{result['words']}), "
              f"inferensi {result['inference_seconds']:.2f} s", flush=True)


def main(default_mode="samples"):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, default=ROOT / "sample_stereo_original_30s.wav")
    parser.add_argument("--reference", type=Path, default=ROOT / "reference.example.json")
    parser.add_argument("--mode", choices=("samples", "full", "both"), default=default_mode)
    parser.add_argument("--allow-download", action="store_true", help="Izinkan unduhan model.")
    parser.add_argument("--save-audio", action="store_true", help="Simpan WAV speaker untuk mode full/both.")
    args = parser.parse_args()

    if args.save_audio and args.mode == "samples":
        parser.error("--save-audio memerlukan --mode full atau both.")
    if not args.allow_download:
        os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    audio, rate = sf.read(args.audio, dtype="float32", always_2d=True)
    if rate != RATE:
        parser.error("Gunakan WAV 16 kHz. Konversi dengan FFmpeg sebelum pengujian.")
    mono = audio.mean(axis=1)
    speaker, samples = read_reference(args.reference, len(mono))
    print("Menjalankan Pyannote...", flush=True)
    turns, seconds = diarize(audio, load_pipeline(args.allow_download))
    gc.collect()
    for turn in turns:
        print(f"{turn['start']:.3f}-{turn['end']:.3f} {turn['speaker']}")
    if not any(turn["speaker"] == speaker for turn in turns):
        parser.error(f"{speaker} tidak ditemukan. Periksa label di berkas referensi.")

    from faster_whisper import WhisperModel

    print("Menjalankan Faster-Whisper...", flush=True)
    model = WhisperModel(**WHISPER, local_files_only=not args.allow_download)
    report = {
        "audio": args.audio.name, "duration": len(mono) / RATE, "rate": RATE,
        "speaker": speaker, "exclusive_turns": turns, "diarization_seconds": seconds,
        "pipeline": PIPELINE, "whisper": WHISPER, "decode": DECODE, "full_gap_seconds": GAP_SECONDS,
    }
    if args.mode in ("samples", "both"):
        rows = [evaluate(model, mono, turns, speaker, item) for item in samples]
        report["samples"] = compare(rows, seconds)
        print_summary("Sampel", report["samples"])
    if args.mode in ("full", "both"):
        item = {"start": 0, "end": len(mono) / RATE, "text": " ".join(s["text"] for s in samples)}
        row = evaluate(model, mono, turns, speaker, item, full=True,
                       save_audio=ROOT / "wer_selected.wav" if args.save_audio else None)
        report["full"] = compare([row], seconds)
        print_summary("Audio penuh", report["full"])
    output = ROOT / f"wer_{args.mode}.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Laporan:", output)


if __name__ == "__main__":
    main()
