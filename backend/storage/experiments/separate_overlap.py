"""Offline, bounded two-speaker separation for experimental 16 kHz mono clips."""

import hashlib
import json
import os
from pathlib import Path
from time import perf_counter

import numpy as np
import soundfile as sf

from benchmark_wer import peak_rss_mib

ROOT = Path(__file__).resolve().parent / "overlap_validation"
MODEL = ROOT.parent / "pretrained_sepformer_whamr16k"
RATE = 16000
MAX_SECONDS = 10


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audio_digest(signal):
    # Float WAV headers include a PEAK timestamp that changes on every export.
    return hashlib.sha256(signal.astype("<f4", copy=False).tobytes()).hexdigest()


def validate_cases(cases):
    names = [item["name"] for item in cases]
    if not names or len(set(names)) != len(names) or not all(x.isidentifier() for x in names):
        raise ValueError("Expected unique case names without path separators")


def load_separator():
    # Use previously downloaded, trusted weights. Never fetch code or data on inference.
    os.environ["HF_HUB_OFFLINE"] = "1"
    import torch
    from speechbrain.inference.separation import SepformerSeparation
    from speechbrain.utils.fetching import LocalStrategy

    torch.set_num_threads(2)
    return SepformerSeparation.from_hparams(
        source=str(MODEL), savedir=str(MODEL), run_opts={"device": "cpu"},
        local_strategy=LocalStrategy.NO_LINK,
    )


def recover(mixed, sources, anchor, span):
    """Resolve output permutation by anchor energy. Only edit the supplied interval."""
    a, b = anchor
    start, stop = span
    if not (0 <= a < b <= start < stop <= len(mixed) <= RATE * MAX_SECONDS):
        raise ValueError("Expected a solo example before a bounded overlap interval")
    if sources.shape != (len(mixed), 2) or not np.isfinite(sources).all():
        raise ValueError("Expected two finite, aligned sources")
    power = np.mean(sources[a:b].astype(float) ** 2, axis=0)
    best = int(np.argmax(power))
    margin = 10 * np.log10((power[best] + 1e-12) / (power[1 - best] + 1e-12))
    reference = mixed[a:b].astype(float)
    candidate = sources[a:b, best].astype(float)
    dot = np.dot(reference, candidate)
    corr = dot / max(np.linalg.norm(reference) * np.linalg.norm(candidate), 1e-12)
    info = dict(channel=best, margin_db=float(margin), correlation=float(corr))
    if margin < 6 or abs(corr) < 0.55 or np.mean(reference ** 2) < 1e-8:
        return mixed.copy(), dict(info, applied=False)

    gain = np.clip(dot / np.dot(candidate, candidate), -2, 2)
    # A residual preserves low-energy consonants. Ramp both boundaries over 20 ms.
    weight = np.full(stop - start, 0.88, dtype=np.float32)
    ramp = min(RATE // 50, len(weight) // 2)
    if ramp:
        weight[:ramp] *= np.linspace(0, 1, ramp)
        weight[-ramp:] *= np.linspace(1, 0, ramp)
    result = mixed.copy()
    clean = gain * sources[start:stop, best]
    result[start:stop] += weight * (clean - mixed[start:stop])
    return result, dict(info, applied=True)


def separate(model, path, anchor, span):
    import torch

    mixed, rate = sf.read(path, frames=RATE * MAX_SECONDS + 1, dtype="float32")
    if rate != RATE or mixed.ndim != 1 or not 0 < len(mixed) <= RATE * MAX_SECONDS:
        raise ValueError("Expected short mono 16 kHz WAV")
    start = perf_counter()
    with torch.inference_mode():
        sources = model.separate_batch(torch.from_numpy(mixed[None, :]))[0].cpu().numpy()
    recovered, stats = recover(mixed, sources, anchor, span)
    stats.update(seconds=perf_counter() - start, peak_mib=peak_rss_mib())
    out = path.with_name("separated.wav")
    sf.write(out, recovered, RATE, subtype="FLOAT")
    stats.update(input_hash=audio_digest(mixed), output_hash=audio_digest(recovered), anchor=anchor, span=span)
    path.with_name("separation.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
    print(path.parent.name, stats["applied"], round(stats["margin_db"], 1),
          round(stats["correlation"], 2), round(stats["seconds"], 2), stats["peak_mib"], flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=ROOT / "cases.json", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.manifest.read_text(encoding="utf8"))
    validate_cases(cases)
    model = load_separator()
    for item in cases:
        separate(model, args.manifest.parent / item["name"] / "input.wav",
                 item["anchor"], item["span"])
