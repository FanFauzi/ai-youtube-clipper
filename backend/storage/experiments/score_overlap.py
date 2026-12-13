"""Paired signal quality and speech recognition before and after local separation."""

import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np

from prepare_overlap import read, rms
from separate_overlap import RATE, ROOT, audio_digest, validate_cases
from wer import score, summarize

BACKEND = ROOT.parents[2]


def si_sdr(reference, estimate):
    """Scale-invariant signal-to-distortion ratio in dB on the same active samples."""
    if not len(reference) or len(reference) != len(estimate):
        raise ValueError("Expected two nonempty signals with equal length")
    ref, est = reference.astype(float), estimate.astype(float)
    ref -= ref.mean()
    est -= est.mean()
    if not ref.any() or not est.any():
        raise ValueError("No active signal")
    projection = ref * (est @ ref / (ref @ ref))
    residual = est - projection
    return float(10 * np.log10(max(projection @ projection, 1e-15) /
                               max(residual @ residual, 1e-15)))


def active_samples(signal):
    """Require voice activity and nontrivial energy in each 20 ms frame."""
    from faster_whisper.vad import get_speech_timestamps, VadOptions

    active = np.zeros(len(signal), dtype=bool)
    options = VadOptions(threshold=0.6, min_silence_duration_ms=250, speech_pad_ms=0)
    for turn in get_speech_timestamps(signal, options):
        active[turn["start"]:turn["end"]] = True
    size = RATE // 50
    stop = len(signal) // size * size
    energy = np.mean(signal[:stop].reshape(-1, size) ** 2, axis=1)
    active[:stop] &= np.repeat(energy > (0.1 * rms(signal)) ** 2, size)
    active[stop:] = False
    return active


def paired(folder, item):
    stats = json.loads((folder / "separation.json").read_text(encoding="utf8"))
    before = folder / "input.wav"
    after = folder / "separated.wav"
    x, y = read(before), read(after)
    if (audio_digest(x) != stats["input_hash"] or audio_digest(y) != stats["output_hash"]
            or item["anchor"] != stats["anchor"] or item["span"] != stats["span"]):
        raise ValueError("Stale separation")
    start, stop = item["span"]
    if (len(x) != len(y) or not np.array_equal(x[:start], y[:start])
            or not np.array_equal(x[stop:], y[stop:])):
        raise ValueError("Unexpected changes outside the selected window")
    return x, y, stats


def measure(folder, item):
    x, y, stats = paired(folder, item)
    target, game = read(folder / "target.wav"), read(folder / "game.wav")
    if not np.allclose(target + game, x, atol=1e-6):
        raise ValueError("Sources do not match input")
    both = active_samples(target) & active_samples(game)
    start, stop = item["span"]
    both[:start] = both[stop:] = False
    if both.sum() < 0.25 * RATE:
        raise ValueError("Too little concurrent speech")
    before, after = [si_sdr(target[both], a[both]) for a in (x, y)]
    return dict(active_seconds=both.sum().item() / RATE, before_db=before,
                after_db=after, improvement_db=after - before, **stats)


def preview(before, after):
    """Match playback RMS, insert 0.75 s silence and limit the entire A/B pair."""
    signals = [x / max(rms(x), 1e-8) for x in (before, after)]
    joined = np.concatenate((signals[0], np.zeros(3 * RATE // 4), signals[1]))
    return joined * (0.9 / max(np.max(np.abs(joined)), 1e-8))


def write_previews(manifest):
    import soundfile as sf

    cases = json.loads(manifest.read_text(encoding="utf8"))
    validate_cases(cases)
    for item in cases:
        folder = manifest.parent / item["name"]
        before, after, _ = paired(folder, item)
        left, right = item["span"]
        sf.write(folder / "review.wav", preview(before[left:right], after[left:right]), RATE)


def transcriber(mode):
    from faster_whisper import WhisperModel
    from evaluate_diarization_wer import DECODE, WHISPER

    if mode == "focus":
        from streamer_focus import load_diarizer, transcribe_focus
        pipeline = load_diarizer()
    model = WhisperModel(**WHISPER, local_files_only=True)

    def decode(signal, anchor, cache):
        if mode == "focus":
            # Freeze the original turns for both passes to isolate the acoustic change.
            def original_turns(sample):
                if not cache:
                    cache.append(pipeline(sample))
                return cache[0]

            response = transcribe_focus(signal, model, original_turns, *(x / RATE for x in anchor))
            return " ".join(s["text"] for s in response["segments"])
        segments, _ = model.transcribe(signal, **DECODE)
        return " ".join(s.text.strip() for s in segments)

    return decode


def localize(before, separated, excerpt, overlap):
    """Use the estimated source only while two speakers are active."""
    left, right = [round((t - excerpt[0]) * RATE) for t in overlap]
    if not (0 <= left < right <= len(before) == len(separated)):
        raise ValueError("Overlap must fit the source excerpt")
    output = before.copy()
    ramp = min(RATE // 50, (right - left) // 2)
    weights = np.ones(right - left, dtype=np.float32)
    if ramp:
        weights[:ramp] = np.linspace(0, 1, ramp)
        weights[-ramp:] = np.linspace(1, 0, ramp)
    output[left:right] += weights * (separated[left:right] - before[left:right])
    return output


def selective(manifest):
    """Evaluate a narrower mask on native clips, reusing the paired ID baseline."""
    import soundfile as sf

    cases = json.loads(manifest.read_text(encoding="utf8"))
    validate_cases(cases)
    baseline = json.loads((manifest.parent / "id_report.json").read_text(encoding="utf8"))
    decode = transcriber("id")
    report = []
    for item, original in zip(cases, baseline, strict=True):
        folder = manifest.parent / item["name"]
        x, y, stats = paired(folder, item)
        if (original["name"] != item["name"]
                or any(original[k] != stats[k] for k in ("input_hash", "output_hash"))):
            raise ValueError("Recompute id report on these inputs")
        left, right = item["span"]
        x, y = x[left:right], y[left:right]
        output = localize(x, y, item["source_excerpt"], item["overlap"])
        sf.write(folder / "selective_review.wav", preview(x, output), RATE)
        hypothesis = decode(output, None, None)
        row = dict(original, overlap=item["overlap"], selective=dict(text=hypothesis))
        if item.get("reference"):
            for key in ("original", "separated", "selective"):
                row[key].update(summarize([score(item["reference"], row[key]["text"])]))
        report.append(row)
        print(item["name"], [row[k].get("errors") for k in ("original", "separated", "selective")])
        (manifest.parent / "selective_report.json").write_text(json.dumps(report, indent=2), encoding="utf8")


def run(mode, manifest):
    cases = json.loads(manifest.read_text(encoding="utf8"))
    validate_cases(cases)
    if mode != "signal":
        decode = transcriber(mode)
    report = []
    for item in cases:
        folder = manifest.parent / item["name"]
        if mode == "signal":
            result = measure(folder, item)
            print(item["name"], [round(result[k], 3) for k in
                  ("active_seconds", "before_db", "after_db", "improvement_db", "seconds", "peak_mib")])
        else:
            x, y, stats = paired(folder, item)
            result = dict(name=item["name"], input_hash=stats["input_hash"], output_hash=stats["output_hash"])
            if "source_excerpt" in item:
                if mode != "id":
                    raise ValueError("Use id for native excerpts to exclude the prepended example")
                left, right = item["span"]
                x, y = x[left:right], y[left:right]
            cache = []
            for label, signal in zip(("original", "separated"), (x, y)):
                hypothesis = decode(signal, item["anchor"], cache)
                result[label] = dict(text=hypothesis)
                if item.get("reference"):
                    result[label].update(summarize([score(item["reference"], hypothesis)]))
            print(item["name"], [result[k].get("errors") for k in ("original", "separated")])
        report.append(result)
        (manifest.parent / f"{mode}_report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    if mode == "signal":
        print("Median dB", np.median([r["improvement_db"] for r in report]))
    elif all(item.get("reference") for item in cases):
        for key in ("original", "separated"):
            print(key, summarize(r[key] for r in report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["signal", "id", "focus", "review", "selective"])
    parser.add_argument("--manifest", type=Path, default=ROOT / "cases.json")
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0")
    sys.path.insert(0, str(BACKEND))
    if args.mode == "review":
        write_previews(args.manifest)
    elif args.mode == "selective":
        selective(args.manifest)
    else:
        run(args.mode, args.manifest)
