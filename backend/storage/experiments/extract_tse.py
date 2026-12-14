"""Offline, CPU-only extraction with a fixed voice sample and an enrollment control."""

import argparse
import hashlib
import json
import os
from statistics import median
from time import perf_counter, process_time

import numpy as np
import soundfile as sf

from benchmark_wer import peak_rss_mib
from prepare_overlap import read, rms
from separate_overlap import MAX_SECONDS, RATE, ROOT, audio_digest, validate_cases

MODELS = ROOT / "tse"
REVISION = "1df3074af3359070ec1c08d9627f3a28d711b9b9"
WEIGHTS = {
    "enroll": "81f305c9b7a32f13d1401f53bb4c6301826a607c9e807e60912f36ef1b9fae29",
    "chunk_int8": "c50ffdc8d723fd4f91cb08889f3d0143491f95967b705f35c444a0b4afe88172",
    "chunk": "11093eda6001794ffa03cd018dc343b12848fc739a2f151e26530e0a66f9659a",
}
PRECISIONS = {"int8": "chunk_int8", "fp32": "chunk"}


def validate_models(precision):
    for name in ("enroll", PRECISIONS[precision]):
        with (MODELS / f"{name}.onnx").open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != WEIGHTS[name]:
                raise ValueError(f"Unexpected model file: {name}")


def sample(signal):
    """Fill the three-second enrollment using only the disjoint reference."""
    if (signal.ndim != 1 or len(signal) < RATE or not np.isfinite(signal).all()
            or rms(signal) < 1e-4):
        raise ValueError("Use at least one second of nonsilent mono speech")
    return np.resize(signal, 3 * RATE).astype(np.float32)


def prepare(folder, item):
    audio = read(folder / "input.wav")
    a, b = item["anchor"]
    start, stop = item["span"]
    if not (0 <= a < b <= start < stop <= len(audio) <= MAX_SECONDS * RATE):
        raise ValueError("Use disjoint enrollment and mixture windows")
    if not np.isfinite(audio).all() or rms(audio[start:stop]) < 1e-6:
        raise ValueError("Invalid input")
    return audio, sample(audio[a:b]), audio[start:stop].copy()


def control_sample(folder, item):
    # Never use the control to choose an output or tune recognition.
    if "source_excerpt" in item:
        return sample(read(ROOT / "case0" / "input.wav")[:2 * RATE])
    left, right = item["span"]
    return sample(read(folder / "game.wav")[left:right])


def extract(model, mixed, voice):
    result = model.isolate(mixed, sample=voice)
    if result.shape != mixed.shape or not np.isfinite(result).all():
        raise ValueError("Misaligned or invalid output")
    return result.astype(np.float32)


def benchmark(model, mixed, voice, repeats):
    times, cpus = [], []
    for _ in range(repeats):
        start, cpu = perf_counter(), process_time()
        result = extract(model, mixed, voice)
        times.append(perf_counter() - start)
        cpus.append(process_time() - cpu)
    return result, dict(wall=times, cpu=cpus, seconds=median(times),
                        cpu_seconds=median(cpus), rtf=median(times) * RATE / len(mixed))


def run(precision, repeats):
    import voxlock

    if voxlock.__version__ != "1.3.1":
        raise RuntimeError("Use voxlock==1.3.1")
    validate_models(precision)
    start = perf_counter()
    model = voxlock.VoxLock(model_dir=MODELS, precision=precision, threads=2)
    load_seconds = perf_counter() - start
    print("Loaded", precision, round(load_seconds, 3), flush=True)
    for base in (ROOT / "native", ROOT):
        path = base / "cases.json"
        if not path.exists():
            continue
        cases = json.loads(path.read_text(encoding="utf8"))
        validate_cases(cases)
        for item in cases:
            folder = base / item["name"]
            audio, voice, mixed = prepare(folder, item)
            control = control_sample(folder, item)
            result, stats = benchmark(model, mixed, voice, repeats)
            other = extract(model, mixed, control)
            stats.update(precision=precision, repeats=repeats, revision=REVISION,
                         duration=len(mixed) / RATE, peak_mib=peak_rss_mib(),
                         load_seconds=load_seconds, anchor=item["anchor"], span=item["span"],
                         input_hash=audio_digest(audio), voice_hash=audio_digest(voice),
                         control_hash=audio_digest(control))
            for label, output in (("target", result), ("control", other)):
                sf.write(folder / f"tse_{precision}_{label}.wav", output, RATE, subtype="FLOAT")
                stats[label] = audio_digest(output)
            (folder / f"tse_{precision}.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
            print(item["name"], round(stats["seconds"], 2), round(stats["cpu_seconds"], 2),
                  round(stats["rtf"], 3), round(stats["peak_mib"]), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("precision", choices=PRECISIONS)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    os.environ["HF_HUB_OFFLINE"] = "1"
    run(args.precision, args.repeats)
