"""Benchmark continuous voice references on two independent gameplay recordings."""

import argparse
import json
import os
from time import perf_counter, process_time

import numpy as np
import soundfile as sf

from benchmark_wer import peak_rss_mib
from continuous_voice import methods, windows
from extract_tse import MODELS, extract, validate_models
from prepare_overlap import read, rms
from score_overlap import active_samples, localize, preview, si_sdr
from separate_overlap import RATE, ROOT, audio_digest, digest

OUT = ROOT / "continuous"
# Reference starts, test starts, Wikimedia Commons originals and SHA-256 of first 32 MiB.
SOURCES = {
    "oroboro": (18, [31, 53, 93, 108.5], "4/48/Oroboro%E2%80%99s_Dark_Souls_II_Parry_Tips.webm",
                "47f978511c7478cdb1210fd5c29ffea2b01403f09dbe9f04cdf526917dd9e769"),
    "fratm": (6, [25, 48, 75, 82.6], "a/ab/Let%27s_Play_0_AD.webm",
              "6b1ad4db4005bc984de289a57f607ad268d7bf15856094c61dd04db5b1f3cafa"),
}
# Distinct from the earlier FLEURS mixtures. All times are seconds.
BACKGROUND = [(0, 34.2, 0), (1, 4.6, -3), (2, 46.6, 3), (3, 38, 0)]
OVERLAP = [0.4, 2.8]


def prepare_sources(fetch=False):
    from urllib.request import Request, urlopen
    from faster_whisper.audio import decode_audio

    OUT.mkdir(parents=True, exist_ok=True)
    for name, (_, _, location, expected) in SOURCES.items():
        path = OUT / f"{name}.webm"
        if fetch and not path.exists():
            request = Request("https://upload.wikimedia.org/wikipedia/commons/" + location, headers={
                "Range": "bytes=0-33554431",
                "User-Agent": "AIClipperEval/1.0 (https://github.com/FanFauzi/ai-youtube-clipper)",
            })
            with urlopen(request, timeout=150) as response:
                data = response.read(33554432)
            if len(data) != 33554432:
                raise ValueError("Incomplete video")
            path.write_bytes(data)
        if digest(path) != expected:
            raise ValueError(f"Unexpected source for {name}")
        sf.write(path.with_suffix(".wav"), decode_audio(str(path)), RATE, subtype="FLOAT")


def section(audio, start, duration):
    a, length = round(start * RATE), round(duration * RATE)
    if a < 0 or length <= 0 or a + length > len(audio):
        raise ValueError("Invalid excerpt")
    return audio[a:a + length]


def controlled(source, ref_start, test_start, game, offset, db):
    if not (ref_start + 10 <= test_start or test_start + 3.2 <= ref_start):
        raise ValueError("Reference and evaluated speech overlap")
    target = section(source, test_start, 3.2).copy()
    left, right = [round(t * RATE) for t in OVERLAP]
    noise = np.zeros_like(target)
    noise[left:right] = section(game, offset, 2.4)
    if min(rms(noise[left:right]), rms(target[left:right])) < 1e-6:
        raise ValueError("Silent source")
    noise *= rms(target[left:right]) / rms(noise[left:right]) * 10 ** (-db / 20)
    scale = 0.85 / np.max(np.abs(target + noise))
    target *= scale
    noise *= scale
    both = active_samples(target) & active_samples(noise)
    if both.sum() < RATE // 4:
        raise ValueError("Too little simultaneous speech")
    return target + noise, target, both


def load_model():
    import voxlock

    if voxlock.__version__ != "1.3.1":
        raise ValueError("Use voxlock==1.3.1")
    os.environ["HF_HUB_OFFLINE"] = "1"
    validate_models("int8")
    return voxlock.VoxLock(model_dir=MODELS, precision="int8", threads=2)


def selective_context(model, mixed, voice, excerpt, overlap, context):
    """Limit the expensive pass to the overlap and its context. Keep all audio for ASR."""
    if context is None:
        context = excerpt
    start, stop = context
    if not (excerpt[0] <= start <= overlap[0] < overlap[1] <= stop <= excerpt[1]):
        raise ValueError("Check excerpt, context and overlap boundaries")
    left, right = (round((t - excerpt[0]) * RATE) for t in context)
    if right > len(mixed) or left >= right:
        raise ValueError("Context does not match audio")
    estimated = extract(model, mixed[left:right], voice)
    result = mixed.copy()
    result[left:right] = localize(mixed[left:right], estimated, context, overlap)
    return result


def trial(model, folder, mixed, reference, excerpt, overlap, target=None, mask=None,
          reuse=False, context=None):
    folder.mkdir(exist_ok=True, parents=True)
    row = dict(case=folder.name, input_hash=audio_digest(mixed), overlap=overlap,
               context=context, excerpt=excerpt, results={})
    if target is not None:
        row.update(active=float(mask.sum() / RATE), original_db=si_sdr(target[mask], mixed[mask]))
    old = {}
    report = folder / "report.json"
    if reuse and report.exists():
        previous = json.loads(report.read_text(encoding="utf8"))
        if (previous["input_hash"] != row["input_hash"] or previous["overlap"] != overlap
                or previous.get("context") != context or previous.get("excerpt", excerpt) != excerpt):
            raise ValueError("Different mixture or overlap")
        old = previous["results"]
    sf.write(folder / "original.wav", mixed, RATE, subtype="FLOAT")
    cache = {}

    def infer(voice):
        key = audio_digest(voice)
        if key not in cache:
            start, cpu = perf_counter(), process_time()
            result = selective_context(model, mixed, voice, excerpt, overlap, context)
            stats = dict(wall=perf_counter() - start, cpu=process_time() - cpu,
                         peak_mib=peak_rss_mib(), output_hash=audio_digest(result))
            cache[key] = result, stats
        return cache[key]

    def save(name, result, stats, key, offset):
        stats = dict(stats, voice_hash=key, offset=offset)
        if target is not None:
            stats["delta_db"] = si_sdr(target[mask], result[mask]) - row["original_db"]
        row["results"][name] = stats
        sf.write(folder / (name + ".wav"), result, RATE, subtype="FLOAT")
        if name == "loud10":
            sf.write(folder / "review_loud10.wav", preview(mixed, result), RATE)
        if name == "stable10":
            sf.write(folder / "review.wav", preview(mixed, result), RATE)

    for name, voice, offset in methods(reference):
        key = audio_digest(voice)
        if name in old:
            result = read(folder / (name + ".wav"))
            if old[name]["voice_hash"] != key or old[name]["output_hash"] != audio_digest(result):
                raise ValueError("Stale voice sample or output")
            cache[key] = result, old[name]
        result, stats = infer(voice)
        save(name, result, stats, key, offset)

    for seconds in (6, 10):
        part = reference[:seconds * RATE]
        pieces = windows(part)
        runs = [infer(window) for _, window in pieces]
        # Localizing is linear. Averaging after the crossfade keeps all solo samples intact.
        start, cpu = perf_counter(), process_time()
        result = np.mean([x for x, _ in runs], axis=0, dtype=np.float64).astype(np.float32)
        stats = dict(wall=perf_counter() - start + sum(s["wall"] for _, s in runs),
                     cpu=process_time() - cpu + sum(s["cpu"] for _, s in runs),
                     peak_mib=max(s["peak_mib"] for _, s in runs), output_hash=audio_digest(result))
        save(f"full{seconds}", result, stats, audio_digest(part), [t for t, _ in pieces])
        sf.write(folder / f"review_full{seconds}.wav", preview(mixed, result), RATE)
    report.write_text(json.dumps(row, indent=2, allow_nan=False), encoding="utf8")
    print(folder.name, {k: round(v["delta_db"], 2) for k, v in row["results"].items()
                        if "delta_db" in v}, flush=True)
    return row


def benchmark(reuse=False):
    model = load_model()
    for name, (ref_start, starts, _, _) in SOURCES.items():
        signal = read(OUT / f"{name}.wav")
        reference = section(signal, ref_start, 10)
        for i, (test_start, (game, offset, db)) in enumerate(zip(starts, BACKGROUND, strict=True)):
            mixed, target, mask = controlled(signal, ref_start, test_start,
                                             read(ROOT / f"game{game}.wav"), offset, db)
            trial(model, OUT / f"{name}_{i}", mixed, reference, [0, 3.2], OVERLAP, target, mask, reuse)


def summarize_trials():
    """Recheck the PCM against both sources and the actual method outputs."""
    rows = []
    for name, (ref_start, starts, _, _) in SOURCES.items():
        source = read(OUT / f"{name}.wav")
        for i, (test_start, (game, offset, db)) in enumerate(zip(starts, BACKGROUND, strict=True)):
            folder = OUT / f"{name}_{i}"
            row = json.loads((folder / "report.json").read_text(encoding="utf8"))
            x, target, mask = controlled(source, ref_start, test_start, read(ROOT / f"game{game}.wav"),
                                         offset, db)
            if (row["input_hash"] != audio_digest(x) or row["overlap"] != OVERLAP
                    or not np.array_equal(x, read(folder / "original.wav"))):
                raise ValueError("Source mixture changed")
            baseline = si_sdr(target[mask], x[mask])
            left, right = (round(t * RATE) for t in OVERLAP)
            for method, stats in row["results"].items():
                audio = read(folder / (method + ".wav"))
                if (stats["output_hash"] != audio_digest(audio)
                        or not np.array_equal(x[:left], audio[:left])
                        or not np.array_equal(x[right:], audio[right:])
                        or not np.isclose(stats["delta_db"], si_sdr(target[mask], audio[mask]) - baseline)):
                    raise ValueError("Result no longer matches source or metric")
            rows.append(row)
    for method in rows[0]["results"]:
        results = [row["results"][method] for row in rows]
        delta = [r["delta_db"] for r in results]
        print(method, "mean/median dB, wall/cpu s, peak MiB", *[round(float(x), 3) for x in (
            np.mean(delta), np.median(delta), sum(r["wall"] for r in results),
            sum(r["cpu"] for r in results), max(r["peak_mib"] for r in results))])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--reuse", action="store_true", help="Verify and reuse single-window outputs")
    parser.add_argument("--summary", action="store_true", help="Validate existing outputs without inference")
    args = parser.parse_args()
    if not args.summary:
        prepare_sources(args.fetch)
        benchmark(args.reuse)
    summarize_trials()
