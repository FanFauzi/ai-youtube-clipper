"""Compare fixed and quiet cuts on unbroken, original gameplay audio."""

import argparse
import json
import os

from benchmark_gaming_context import GAME, ROOT, OUT, WHISPER, audio_digest, read, timed
from gaming_context import decode_id, needs_terms, prefer_terms, vocabulary
from focus_shadow import hypothesis
from streamer_focus import RATE, restore_words, windows


def sources(fresh=False):
    if fresh:
        from faster_whisper.audio import decode_audio

        for name, seconds in (("gta_fresh", 42), ("qqv_fresh", 38)):
            audio = decode_audio(str(OUT / f"{name}.webm"), sampling_rate=RATE)
            # Stream-copy can include the leading WebM cluster. These local excerpts
            # are assumed to end at the requested stop (7 s / 6 s of excess audio).
            leading = 7 if name == "gta_fresh" else 6
            if abs(len(audio) / RATE - seconds - leading) < 0.10:
                audio = audio[-seconds * RATE:]
            if abs(len(audio) / RATE - seconds) > 0.10:
                raise ValueError("Check the boundaries of the local audio excerpt")
            yield name, audio, len(audio) / RATE
        return
    yield "windah", read(GAME / "gta.wav")[:59 * RATE], 59
    yield "mrbeast", read(ROOT / "qqv_id.wav")[25 * RATE:61 * RATE], 36


def recognize(model, audio, hints):
    segments = list(decode_id(model, audio, hints))
    captions = list(restore_words(segments, [(0, len(audio), 0)]))
    return dict(hypothesis(segments), caption=" ".join(c["text"] for c in captions))


def benchmark(model, audio):
    cache = {}
    hints = vocabulary()

    def get(chunk, terms):
        key = audio_digest(chunk), terms
        if key not in cache:
            item, cost = timed(recognize, model, chunk, terms)
            cache[key] = dict(item, cost=cost)
        return cache[key]

    result = dict(input_hash=audio_digest(audio), hints=hints)
    for natural in (False, True):
        rows = []
        for chunk, mapping in windows(audio, [(0, len(audio))], natural=natural):
            duration = len(chunk) / RATE
            plain = get(chunk, "")
            row = dict(start=mapping[0][2] / RATE, duration=duration, plain=plain)
            if natural and needs_terms(plain, duration):
                other = get(chunk, hints)
                accepted, reason = prefer_terms(plain, other, hints, duration)
                row.update(other=other, accepted=accepted, reason=reason)
            rows.append(row)
            print("natural" if natural else "fixed", row["start"], duration,
                  row.get("reason", "plain"), flush=True)
        result["natural" if natural else "fixed"] = rows
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", action="store_true")
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper import WhisperModel

    model = WhisperModel(**WHISPER, local_files_only=True)
    OUT.mkdir(exist_ok=True)
    for name, audio, duration in sources(args.fresh):
        if len(audio) != round(duration * RATE):
            raise ValueError("Missing gameplay excerpt")
        result = benchmark(model, audio)
        (OUT / f"long_{name}.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")
