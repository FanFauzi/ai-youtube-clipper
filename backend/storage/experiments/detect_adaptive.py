"""Detect overlapping speech from the mixture alone, using local Community-1 weights."""

import argparse
import json
import os
from time import perf_counter, process_time

import numpy as np

from benchmark_wer import peak_rss_mib
from prepare_adaptive import ROOT, read
from separate_overlap import RATE, audio_digest, validate_cases

REVISION = "3533c8cf8e369892e6b79ff1bf80f7b0286a54ee"


def intervals(times, scores, duration, step):
    """Join gaps up to 80 ms and discard runs with less than 100 ms of evidence."""
    if (not np.isfinite(step) or not np.isfinite(duration) or duration <= 0
            or len(times) != len(scores) or not np.isfinite(scores).all()
            or any(not 0 <= score <= 1 for score in scores)
            or np.any(np.diff(times) <= 0) or not np.isfinite(times).all() or step <= 0):
        raise ValueError("Invalid frame scores")
    runs = []
    for center, score in zip(times, scores):
        if score < 0.5 or not 0 <= center < duration:
            continue
        left, right = max(0., center - step / 2), min(duration, center + step / 2)
        if runs and left - runs[-1][1] <= 0.08 + 1e-9:
            runs[-1][1] = right
            runs[-1][2] += right - left
        else:
            runs.append([left, right, right - left])
    return [[round(float(a), 4), round(float(b), 4)] for a, b, length in runs if length + 1e-9 >= 0.1]


def detector():
    os.environ.update(HF_HUB_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0")
    import torch
    from huggingface_hub import hf_hub_download
    from pyannote.audio import Model
    from pyannote.audio.utils.powerset import Powerset

    torch.set_num_threads(2)
    path = hf_hub_download("pyannote/speaker-diarization-community-1",
                           "segmentation/pytorch_model.bin", revision=REVISION, local_files_only=True)
    model = Model.from_pretrained(path, map_location=torch.device("cpu")).eval()
    spec = model.specifications
    if not spec.powerset:
        raise ValueError("Expected powerset segmentation")
    multiple = Powerset(len(spec.classes), spec.powerset_max_classes).cardinality >= 2
    step = (model.receptive_field_center(1) - model.receptive_field_center(0)) / RATE

    def detect(signal):
        if signal.ndim != 1 or not 0 < len(signal) <= 10 * RATE or not np.isfinite(signal).all():
            raise ValueError("Expected a mono clip of at most ten seconds")
        with torch.inference_mode():
            frames = model(torch.from_numpy(signal[None, None]))[0]
            probability = frames.softmax(dim=-1)[:, multiple].sum(-1).numpy()
        centers = model.receptive_field_center(0) / RATE + np.arange(len(probability)) * step
        return intervals(centers, probability, len(signal) / RATE, step)

    return detect


def run(base):
    items = json.loads((base / "cases.json").read_text(encoding="utf8"))
    validate_cases(items)
    start = perf_counter()
    detect = detector()
    load = perf_counter() - start
    for item in items:
        folder = base / item["name"]
        audio = read(folder / "input.wav")
        if audio_digest(audio) != item["input_hash"]:
            raise ValueError("Input changed")
        start, cpu = perf_counter(), process_time()
        spans = detect(audio)
        row = dict(input_hash=item["input_hash"], spans=spans, seconds=perf_counter() - start,
                   cpu=process_time() - cpu, peak_mib=peak_rss_mib(), load=load, revision=REVISION)
        (folder / "overlap.json").write_text(json.dumps(row, indent=2), encoding="utf8")
        print(item["name"], "detected", flush=True)


if __name__ == "__main__":
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ROOT)
    run(parser.parse_args().base)
