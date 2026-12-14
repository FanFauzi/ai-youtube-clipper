"""Paired evaluation of target-speaker extraction, without sending recordings off-device."""

import argparse
import json
import os
from statistics import median
import sys

import numpy as np
import soundfile as sf

from extract_tse import PRECISIONS, REVISION, control_sample, prepare
from prepare_overlap import read
from score_overlap import BACKEND, active_samples, localize, paired, preview, si_sdr, transcriber
from separate_overlap import RATE, ROOT, audio_digest, validate_cases
from wer import score, summarize


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def cases(base):
    items = load(base / "cases.json")
    validate_cases(items)
    return items


def checked(folder, item, precision):
    stats = load(folder / f"tse_{precision}.json")
    audio, voice, mixed = prepare(folder, item)
    control = control_sample(folder, item)
    expected = dict(input_hash=audio_digest(audio), voice_hash=audio_digest(voice),
                    control_hash=audio_digest(control), precision=precision, revision=REVISION,
                    anchor=item["anchor"], span=item["span"], duration=len(mixed) / RATE)
    if any(stats[key] != value for key, value in expected.items()):
        raise ValueError("Stale enrollment or mixture")
    outputs = []
    for label in ("target", "control"):
        output = read(folder / f"tse_{precision}_{label}.wav")
        if (output.shape != mixed.shape or not np.isfinite(output).all()
                or audio_digest(output) != stats[label]):
            raise ValueError("Changed extraction")
        outputs.append(output)
    return *outputs, stats


def signal(folder, item, precisions):
    x, separated, _ = paired(folder, item)
    target, game = read(folder / "target.wav"), read(folder / "game.wav")
    if not np.allclose(target + game, x, atol=1e-6):
        raise ValueError("Invalid source pair")
    left, right = item["span"]
    mask = (active_samples(target) & active_samples(game))[left:right]
    if mask.sum() < RATE // 4:
        raise ValueError("Insufficient simultaneous activity")
    ref = target[left:right][mask]
    row = dict(name=item["name"], seconds=float(mask.sum() / RATE))
    for key, candidate in (("original", x), ("sepformer", separated)):
        row[key] = si_sdr(ref, candidate[left:right][mask])
    for precision in precisions:
        output, control, _ = checked(folder, item, precision)
        row[precision] = si_sdr(ref, output[mask])
        row[precision + "_control"] = si_sdr(ref, control[mask])
    return row


def evaluate(folder, item, precisions, decode, native):
    # Reuse exactly the same original speaker turns across all controlled conditions.
    x, separated, _ = paired(folder, item)
    left, right = item["span"]
    hypotheses = {"original": x, "sepformer": separated}
    for precision in precisions:
        output, control, _ = checked(folder, item, precision)
        sf.write(folder / f"review_{precision}.wav", preview(x[left:right], output), RATE)
        hypotheses[precision] = x.copy()
        hypotheses[precision][left:right] = output
        if native:
            hypotheses[precision + "_control"] = x.copy()
            hypotheses[precision + "_control"][left:right] = control
    row = dict(name=item["name"], input_hash=audio_digest(x), conditions={})
    cache = []
    for key, audio in hypotheses.items():
        # Native references cover only the excerpt. Never score the enrollment.
        signal = audio[left:right] if native else audio
        text = decode(signal, item["anchor"], cache)
        row["conditions"][key] = dict(text=text, audio_hash=audio_digest(signal))
    return row


def sensitivity(target, control, excerpt, overlap):
    """Difference in output under another enrollment, not a measure of speech quality."""
    left, right = (round((t - excerpt[0]) * RATE) for t in overlap)
    if not 0 <= left < right <= len(target) == len(control):
        raise ValueError("Invalid activity interval")
    a, b = target[left:right].astype(float), control[left:right].astype(float)
    if min(np.std(a), np.std(b)) < 1e-9:
        return dict(correlation=None, rms_difference_db=None)
    return dict(correlation=float(np.corrcoef(a, b)[0, 1]),
                rms_difference_db=float(20 * np.log10(np.linalg.norm(a) / np.linalg.norm(b))))


def selective_audio(audio, target, item):
    left, right = item["span"]
    return localize(audio[left:right], target, item["source_excerpt"], item["overlap"])


def selective_run(base, precisions):
    # Preserve the full-excerpt results. Reuse their verified baseline transcriptions.
    rows = load(base / "tse_native_report.json")
    report_scores(base, rows)
    decode = transcriber("id")
    for item, row in zip(cases(base), rows, strict=True):
        folder = base / item["name"]
        audio = read(folder / "input.wav")
        left, right = item["span"]
        for precision in precisions:
            target, _, _ = checked(folder, item, precision)
            selected = selective_audio(audio, target, item)
            sf.write(folder / f"review_{precision}_selective.wav",
                     preview(audio[left:right], selected), RATE)
            row["conditions"][precision + "_selective"] = dict(
                text=decode(selected, None, None), audio_hash=audio_digest(selected))
        print(item["name"], "done", flush=True)
    return rows


def report_scores(base, rows):
    totals = {}
    manifest = cases(base)
    expected = set(rows[0]["conditions"]) if rows else set()
    if not {"original", "sepformer"} <= expected:
        raise ValueError("Missing baseline")
    for item, row in zip(manifest, rows, strict=True):
        if set(row["conditions"]) != expected:
            raise ValueError("Unpaired methods")
        folder = base / item["name"]
        x, separated, _ = paired(folder, item)
        if item["name"] != row["name"] or audio_digest(x) != row["input_hash"]:
            raise ValueError("Unpaired transcription")
        left, right = item["span"]
        if item.get("overlap"):
            row["sensitivity"] = {}
        for key, output in row["conditions"].items():
            if key in ("original", "sepformer"):
                audio = x if key == "original" else separated
            elif key.endswith("_selective"):
                target, _, _ = checked(folder, item, key.removesuffix("_selective"))
                audio = x.copy()
                audio[left:right] = selective_audio(x, target, item)
            else:
                precision = key.removesuffix("_control")
                target, other, _ = checked(folder, item, precision)
                if item.get("overlap") and key == precision:
                    row["sensitivity"][precision] = sensitivity(
                        target, other, item["source_excerpt"], item["overlap"])
                audio = x.copy()
                audio[left:right] = other if key.endswith("_control") else target
            if "source_excerpt" in item:
                audio = audio[left:right]
            if audio_digest(audio) != output["audio_hash"]:
                raise ValueError("Transcription audio has changed")
            if item.get("reference"):
                metrics = summarize([score(item["reference"], output["text"])])
                output["metrics"] = metrics
                totals.setdefault(key, []).append(metrics)
            else:
                output.pop("metrics", None)
    for key, results in totals.items():
        if len(results) != sum(bool(case.get("reference")) for case in manifest):
            raise ValueError("Incomplete paired scores")
        print(key, [r["errors"] for r in results], summarize(results))
    return rows


def costs(base, precisions):
    for precision in precisions:
        rows = [checked(base / item["name"], item, precision)[2] for item in cases(base)]
        wall = sum(median(row["wall"]) for row in rows)
        audio = sum(row["duration"] for row in rows)
        cpu = sum(median(row["cpu"]) for row in rows)
        print(base.name, precision, "audio/wall/cpu/RTF/peak MiB/load",
              *[round(n, 3) for n in (audio, wall, cpu, wall / audio,
                max(r["peak_mib"] for r in rows), rows[0]["load_seconds"])])


def run(mode, precisions, rescore):
    native = mode in ("native", "selective")
    base = ROOT / "native" if native else ROOT
    path = base / f"tse_{mode}_report.json"
    if mode == "cost":
        for root in (ROOT / "native", ROOT):
            if (root / "cases.json").exists():
                costs(root, precisions)
        return
    if mode == "signal":
        rows = [signal(base / item["name"], item, precisions) for item in cases(base)]
        for row in rows:
            print(row["name"], {k: round(v, 3) for k, v in row.items() if k != "name"})
    else:
        if rescore:
            rows = load(path)
        elif mode == "selective":
            rows = selective_run(base, precisions)
        else:
            decode = transcriber("id" if native else "focus")
            rows = []
            for item in cases(base):
                row = evaluate(base / item["name"], item, precisions, decode, native)
                rows.append(row)
                (base / item["name"] / "tse_asr.json").write_text(json.dumps(row), encoding="utf8")
                print(item["name"], "done", flush=True)
        report_scores(base, rows)
    path.write_text(json.dumps(rows, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "selective", "focus", "signal", "cost"))
    parser.add_argument("--precision", choices=PRECISIONS)
    parser.add_argument("--rescore", action="store_true", help="Recheck existing ASR against current references")
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0")
    sys.path.insert(0, str(BACKEND))
    run(args.mode, [args.precision] if args.precision else list(PRECISIONS), args.rescore)
