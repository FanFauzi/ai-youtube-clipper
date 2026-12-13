"""Repeat the offline streamer benchmark in one isolated process per method."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter, process_time

import soundfile as sf

from evaluate_diarization_wer import (
    DECODE, GAP_SECONDS, PIPELINE, RATE, ROOT, WHISPER, diarize, load_pipeline,
    read_reference, select_audio, transcribe,
)
from wer import summarize


def peak_rss_mib():
    """OS high-water mark for this process, including native model allocations."""
    if sys.platform == "win32":
        import ctypes as ct
        from ctypes import wintypes

        class Counters(ct.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                ("peak_working_set", ct.c_size_t), ("other_sizes", ct.c_size_t * 7),
            ]

        counters = Counters()
        size = ct.sizeof(counters)
        handle = wintypes.HANDLE(-1)  # Current process pseudo-handle.
        if not ct.windll.psapi.GetProcessMemoryInfo(handle, ct.byref(counters), size):
            raise ct.WinError()
        return counters.peak_working_set / (1024 ** 2)

    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 ** 2 if sys.platform == "darwin" else 1024)


def aggregate(runs, duration):
    """Repeated measurements of a single recording are not additional references."""
    seconds = [run["wall_seconds"] for run in runs]
    return {
        "median_wer_percent": median(run["wer_percent"] for run in runs),
        "identical_hypotheses": len({run["hypothesis"] for run in runs}) == 1,
        "median_wall_seconds": median(seconds),
        "min_wall_seconds": min(seconds),
        "max_wall_seconds": max(seconds),
        "median_cpu_seconds": median(run["cpu_seconds"] for run in runs),
        "median_rtf": median(seconds) / duration,
    }


def benchmark(audio_path, reference_path, repeat, method):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    audio, rate = sf.read(audio_path, dtype="float32", always_2d=True)
    if rate != RATE:
        raise ValueError("Gunakan WAV 16 kHz.")
    mono = audio.mean(axis=1)
    speaker, samples = read_reference(reference_path, len(mono))
    reference = " ".join(item["text"] for item in samples)
    duration = len(mono) / RATE
    start = perf_counter()
    pipeline = load_pipeline(False) if method == "diarized" else None
    from faster_whisper import WhisperModel

    model = WhisperModel(**WHISPER, local_files_only=True)
    setup_seconds = perf_counter() - start
    print(f"{method}: model siap dalam {setup_seconds:.2f} s", flush=True)

    runs = []
    for index in range(repeat):
        start = perf_counter()
        cpu = process_time()
        signal = mono
        turns, seconds = [], 0.0
        if pipeline is not None:
            turns, seconds = diarize(audio, pipeline)
            signal = select_audio(mono, turns, speaker, 0, len(mono), int(GAP_SECONDS * RATE))
            if not signal.size:
                raise ValueError(f"Label {speaker} tidak ditemukan, periksa referensi.")
        result = transcribe(model, signal, reference)
        result.update(wall_seconds=perf_counter() - start, cpu_seconds=process_time() - cpu,
                      diarization_seconds=seconds, exclusive_turns=turns)
        runs.append(result)
        print(f"{method} {index + 1}/{repeat}: WER {result['wer_percent']:.2f}%, "
              f"{result['wall_seconds']:.2f} s", flush=True)

    peak = peak_rss_mib()
    # Diagnostic only. Reuse the last turns and keep this outside all full-run metrics.
    windows = []
    for item in samples:
        left, right = int(item["start"] * RATE), int(item["end"] * RATE)
        signal = mono[left:right] if pipeline is None else select_audio(
            mono, turns, speaker, left, right
        )
        windows.append({**item, **transcribe(model, signal, item["text"])})
    return {
        "duration": duration, "speaker": speaker, "setup_seconds": setup_seconds,
        "peak_rss_mib": peak, "runs": runs, "summary": aggregate(runs, duration),
        "samples": windows, "sample_summary": summarize(windows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio", type=Path, default=ROOT / "sample_stereo_original_30s.wav")
    parser.add_argument("--reference", type=Path, default=ROOT / "reference.example.json")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat harus positif.")
    report = {
        "audio": args.audio.name, "reference": args.reference.name, "repeat": args.repeat,
        "pipeline": PIPELINE, "whisper": WHISPER, "decode": DECODE, "full_gap_seconds": GAP_SECONDS,
    }
    for method in ("baseline", "diarized"):
        # Shut down before starting the next model, including on Windows.
        with ProcessPoolExecutor(max_workers=1) as executor:
            report[method] = executor.submit(
                benchmark, args.audio, args.reference, args.repeat, method
            ).result()
        print(method, report[method]["summary"], flush=True)

    output = ROOT / "wer_benchmark.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Laporan:", output)


if __name__ == "__main__":
    main()
