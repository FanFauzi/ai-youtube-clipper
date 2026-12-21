"""Generate paired alternatives offline. No reference text is loaded here."""

import argparse
import json
import os
from pathlib import Path
from time import perf_counter, process_time

import soundfile as sf

from adaptive_selector import decide
from benchmark_continuous import load_model
from benchmark_wer import peak_rss_mib
from extract_tse import extract
from prepare_adaptive import ROOT, read
from score_overlap import localize, preview
from separate_overlap import RATE, audio_digest, validate_cases


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def timed(function, *args):
    start, cpu = perf_counter(), process_time()
    result = function(*args)
    return result, dict(seconds=perf_counter() - start, cpu=process_time() - cpu,
                        peak_mib=peak_rss_mib())


def candidates(model, audio, voice, spans, start):
    # The always-on baseline covers the whole evaluation interval. The selective
    # candidate uses the same estimate, inserted only where speech overlaps.
    left = round(start * RATE)
    end = len(audio) / RATE
    estimate = audio.copy()
    estimate[left:] = extract(model, audio[left:], voice)
    selected = audio.copy()
    for a, b in spans:
        a, b = max(start, a), min(end, b)
        if b > a:
            selected = localize(selected, estimate, [0, end], [a, b])
    return estimate, selected


def inputs(folder, item):
    audio = read(folder / "input.wav")
    info = load(folder / "overlap.json")
    if audio_digest(audio) != item["input_hash"] or item["input_hash"] != info["input_hash"]:
        raise ValueError("Stale overlap detection")
    return audio, info


def enrollment(folder, audio, start):
    voice = audio[:round(start * RATE)] if start else read(folder / "voice.wav")
    if not 3 * RATE <= len(voice) <= 10 * RATE:
        raise ValueError("Expected a separate 3–10 second voice example")
    return voice


def generate(base, model):
    from voxlock.core import fit_sample

    items = load(base / "cases.json")
    validate_cases(items)
    for item in items:
        folder = base / item["name"]
        audio, info = inputs(folder, item)
        start = item["start"]
        voice = enrollment(folder, audio, start)
        sample = fit_sample(voice)
        (full, selected), stats = timed(candidates, model, audio, sample, info["spans"], start)
        stats.update(voice_hash=audio_digest(voice), start=start, spans=info["spans"],
                     input_hash=item["input_hash"])
        for name, signal in (("full", full), ("extracted", selected)):
            stats[name] = audio_digest(signal)
            sf.write(folder / f"{name}.wav", signal, RATE, subtype="FLOAT")
        (folder / "extraction.json").write_text(json.dumps(stats, indent=2), encoding="utf8")
        print("Extracted", item["name"], flush=True)


def decode(model, audio):
    from evaluate_diarization_wer import DECODE

    segments, _ = model.transcribe(audio, **DECODE, word_timestamps=True)
    segments = list(segments)
    weights = [max(1, len(s.tokens)) for s in segments]
    words = [dict(text=w.word.strip(), probability=float(w.probability),
                  start=round(w.start, 3), end=round(w.end, 3))
             for segment in segments for w in segment.words or [] if w.word.strip()]
    return dict(text=" ".join(s.text.strip() for s in segments), words=words,
                logprob=sum(s.avg_logprob * w for s, w in zip(segments, weights)) / max(1, sum(weights)),
                no_speech=max((s.no_speech_prob for s in segments), default=1.0),
                compression=max((s.compression_ratio for s in segments), default=0.0))


def alternatives(folder, item):
    audio, info = inputs(folder, item)
    meta = load(folder / "extraction.json")
    voice = enrollment(folder, audio, item["start"])
    if (meta["input_hash"] != item["input_hash"] or meta["spans"] != info["spans"]
            or item["start"] != meta["start"] or meta["voice_hash"] != audio_digest(voice)):
        raise ValueError("Stale extraction")
    signals = {"original": audio}
    for key in ("full", "extracted"):
        signal = read(folder / f"{key}.wav")
        if signal.shape != audio.shape or meta[key] != audio_digest(signal):
            raise ValueError("Changed output")
        signals[key] = signal
    return signals, info, meta


def predict(base, model):
    """Run only the requested decodes. No baseline files or references needed."""
    items = load(base / "cases.json")
    validate_cases(items)
    separator = None
    for item in items:
        folder = base / item["name"]
        audio, info = inputs(folder, item)
        original = decode(model, audio)
        alternate = None
        failure = None

        def get_extracted():
            nonlocal separator, alternate, failure
            try:
                from voxlock.core import fit_sample

                sample = fit_sample(enrollment(folder, audio, item["start"]))
                if separator is None:
                    separator = load_model()
                _, signal = candidates(separator, audio, sample, info["spans"], item["start"])
            except (ImportError, OSError, RuntimeError, ValueError) as exc:
                failure = type(exc).__name__
                return None
            alternate = original if audio_digest(signal) == item["input_hash"] else decode(model, signal)
            return alternate

        choice, reason = decide(original, info["spans"], len(audio) / RATE, item["start"], get_extracted)
        selected = original if choice == "original" else alternate
        row = dict(name=item["name"], choice=choice, reason=reason, failure=failure,
                   offset=item.get("offset", 0), input_hash=item["input_hash"],
                   text=selected["text"], words=selected["words"])
        (folder / "prediction.json").write_text(json.dumps(row, indent=2, allow_nan=False), encoding="utf8")
        print("Predicted", item["name"], choice, reason, failure or "", flush=True)


def transcribe(base, model):
    items = load(base / "cases.json")
    validate_cases(items)
    for item in items:
        folder = base / item["name"]
        signals, detection, _ = alternatives(folder, item)
        audio = signals["original"]
        cache = {}
        hypotheses = {}

        def get(name):
            wave = signals[name]
            key = audio_digest(wave)
            if key not in cache:
                candidate, cost = timed(decode, model, wave)
                cache[key] = dict(candidate, cost=cost, digest=key)
            hypotheses[name] = cache[key]
            return cache[key]

        choice, reason = decide(get("original"), detection["spans"], len(audio) / RATE,
                                item["start"], lambda: get("extracted"))
        requested = "extracted" in hypotheses
        # Remaining decodes are solely for paired evaluation, after the decision.
        get("extracted")
        get("full")
        row = dict(name=item["name"], choice=choice, reason=reason, requested=requested,
                   hypotheses=hypotheses, spans=detection["spans"])
        sf.write(folder / "review.wav", preview(audio, signals[choice]), RATE)
        (folder / "decision.json").write_text(json.dumps(row, indent=2, allow_nan=False), encoding="utf8")
        print("Scored", item["name"], choice, reason, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["extract", "transcribe", "predict"])
    parser.add_argument("--base", nargs="+", type=Path, default=[ROOT])
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    if args.mode == "extract":
        model = load_model()
        for base in args.base:
            generate(base, model)
    else:
        from faster_whisper import WhisperModel
        from evaluate_diarization_wer import WHISPER

        model = WhisperModel(**WHISPER, local_files_only=True)
        run = predict if args.mode == "predict" else transcribe
        for base in args.base:
            run(base, model)
