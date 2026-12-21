"""Paired local vs cross-turn repairs on frozen dialogue and controlled cuts."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import process_time
from types import SimpleNamespace as NS

import numpy as np

from benchmark_local_repair import RATE, evaluate, render, restore_input
from focus_diagnostics import SmartRetry, speech_regions
from focus_hallucinations import speaker_boundaries
from report_smart_retry import reference
from wer import score, summarize


def loop_words(left, right):
    edges = np.linspace(left, right, 25).tolist()
    return [NS(start=a, end=b, probability=0.96, word=" ulang")
            for a, b in zip(edges, edges[1:])]


def stress_span(rows, cuts):
    """Longest complete 2-7 s word sequence beside a cut, without consulting text."""
    options = []
    for row in rows:
        start = row["start"]
        words = restore_input(row)[0].words
        edges = [start] + [c for c in cuts if start < c < start + row["frames"]]
        edges.append(start + row["frames"])
        for a, b in zip(edges, edges[1:]):
            inside = [i for i, w in enumerate(words)
                      if a <= start + round(w.start * RATE) < start + round(w.end * RATE) <= b]
            for k, first in enumerate(inside):
                left = words[first].start
                for last in inside[k + 2:]:
                    right = words[last].end
                    if right - left > 7:
                        break
                    if right - left < 2:
                        continue
                    if ((a in cuts and start + left * RATE - a <= RATE)
                            or (b in cuts and b - start - right * RATE <= RATE)):
                        options.append((right - left, start, first, last + 1))
    if not options:
        return None
    _, origin, first, stop = max(options)

    def inject(segment, start):
        if start == origin:
            words = segment.words
            words[first:stop] = loop_words(words[first].start, words[stop - 1].end)
            segment.compression_ratio = 3.0
            segment.text = "".join(w.word for w in words)
    return inject


def dialogue(model, key, ref_path):
    audio = np.load(key + "_ct.npy", allow_pickle=False)
    turns = json.loads(Path(key + "_ct_turns.json").read_text())
    totals = Counter()
    for a, b, label in turns:
        totals[label] += b - a
    target = totals.most_common(1)[0][0]
    cuts = speaker_boundaries(turns, target)
    rows = json.loads(Path(key + "_words.json").read_text(encoding="utf8"))
    if rows[0]["start"] or rows[-1]["start"] + rows[-1]["frames"] != len(audio):
        raise ValueError("Cache must cover the full excerpt")
    for kind, perturb in [("natural", None), ("injected", stress_span(rows, cuts))]:
        if kind == "injected" and perturb is None:
            continue
        runs = [evaluate(model, audio, rows, cuts, cross_turn=mode, perturb=perturb,
                         turns=turns, target=target)
                for mode in (False, True)]
        ref = reference(ref_path, len(audio) / RATE)
        for mode, run in zip(("local", "pilot"), runs):
            records = run["rows"]
            yield dict(case=key, kind=kind, speakers=len(totals), mode=mode,
                       first_cpu=sum(r["cpu"] for r in rows),
                       cpu=sum(r["cpu"] for r in records),
                       before=score(ref, " ".join(r["original"] for r in records)),
                       after=score(ref, " ".join(r["repaired"] for r in records)),
                       summary=run["summary"])


def joined(model, manifest, indices):
    """Adjacent real utterances with known cuts and frozen Whisper confidence."""
    from benchmark_hallucinations import capture
    from faster_whisper.audio import decode_audio

    meta = {r["idx"]: r for r in json.loads(manifest.read_text(encoding="utf8"))}
    for i, j in zip(indices[::2], indices[1::2], strict=True):
        clips = [trim(decode_audio(str(manifest.with_name(f"ct_ind_{k}.wav")))) for k in (i, j)]
        audio = np.concatenate(clips)
        cut = len(clips[0])
        turns = [(0, cut / RATE, i), (cut / RATE, len(audio) / RATE, j)]
        cache = manifest.with_name(f"pair_{i}_{j}_words.json")
        if not cache.exists():
            capture(model, audio, 0, len(audio), cache)
        rows = json.loads(cache.read_text(encoding="utf8"))
        if len(rows) != 1:
            raise ValueError("Use shorter utterances for one-window pairs")
        for start, end, target in turns:
            perturb = edge_loop(rows[0], start, end)
            runs = [evaluate(model, audio, rows, [cut], cross_turn=enabled,
                             perturb=perturb, turns=turns, target=target)
                    for enabled in (False, True)]
            ref = " ".join(meta[k]["text"] for k in (i, j))
            for mode, run in zip(("local", "pilot"), runs):
                record = run["rows"][0]
                yield dict(case=target, kind="joined", mode=mode, cpu=record["cpu"],
                           before=score(ref, record["original"]), after=score(ref, record["repaired"]),
                           summary=run["summary"])


def edge_loop(row, start, end):
    """Leave the nearest whole word intact regardless of its probability."""
    words = restore_input(row)[0].words
    indices = [i for i, w in enumerate(words) if start <= w.start < w.end <= end]
    if start == 0:
        indices.reverse()
    if len(indices) < 5:
        raise ValueError("Not enough complete words beside the turn")
    anchor = words[indices[0]]
    inside = [i for i in indices[1:] if (anchor.start - words[i].start if start == 0
                                        else words[i].end - anchor.end) <= 4]
    if not inside:
        raise ValueError("No words inside the requested span")
    first, stop = min(inside), max(inside) + 1

    def inject(segment, origin):
        segment.words[first:stop] = loop_words(words[first].start, words[stop - 1].end)
        segment.compression_ratio = 3.0
        segment.text = "".join(w.word for w in segment.words)
    return inject


def trim(clip):
    spans = speech_regions(clip)
    if not spans:
        raise ValueError("No speech detected in control")
    begin = max(0, round((spans[0][0] - 0.15) * RATE))
    return clip[begin:round((spans[-1][1] + 0.15) * RATE)]


def controlled(model, manifest, indices, *, rapid=False):
    """Real utterances with artificial neighbors and a completely corrupted first pass."""
    from faster_whisper.audio import decode_audio

    meta = {r["idx"]: r for r in json.loads(manifest.read_text(encoding="utf8"))}
    clips = [decode_audio(str(manifest.with_name(f"ct_ind_{i}.wav"))) for i in indices]
    if rapid:
        clips = [trim(clip) for clip in clips]
    for k, idx in enumerate(indices):
        signal = clips[k]
        prefix = clips[k - 1][-3 * RATE:]
        audio = np.concatenate([prefix, signal, clips[(k + 1) % len(clips)][:3 * RATE]])
        cuts = [len(prefix), len(prefix) + len(signal)]
        mapping = [(0, len(signal), cuts[0])]
        seconds = len(signal) / RATE
        for mode in ("off", "pilot"):
            first = [NS(words=loop_words(0, seconds), text=" ulang" * 24, tokens=[1],
                        avg_logprob=-0.3, compression_ratio=3.0, no_speech_prob=0.05)]
            policy = SmartRetry(seconds, general=False, local_repair=True, boundaries=cuts,
                                cross_turn=mode, target="center",
                                turns=[(0, cuts[0] / RATE, "left"),
                                       (cuts[0] / RATE, cuts[1] / RATE, "center"),
                                       (cuts[1] / RATE, len(audio) / RATE, "right")])
            cpu = process_time()
            chosen, _, _ = policy.review(model, signal, mapping, first, "")
            elapsed = process_time() - cpu
            if policy.last["result"] == "error":
                raise ValueError("Controlled retry failed")
            yield dict(case=idx, kind="rapid" if rapid else "controlled", cpu=elapsed,
                       mode="local" if mode == "off" else mode,
                       after=score(meta[idx]["text"], render(chosen, mapping)),
                       summary=policy.summary())


def main():
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dialogue", action="append", nargs=2, metavar=("KEY", "REFERENCE"))
    parser.add_argument("--controlled", type=Path, help="FLEURS metadata in the WAV directory")
    parser.add_argument("--joined", type=Path, help="Manifest of adjacent utterance pairs")
    parser.add_argument("--indices", type=int, nargs="+")
    parser.add_argument("--rapid", action="store_true", help="Trim controls to VAD with 150 ms margins")
    args = parser.parse_args()
    if args.joined and (not args.indices or len(args.indices) % 2):
        parser.error("Supply an even number of utterances")
    if args.controlled and len(set(args.indices or [])) < 3:
        parser.error("Supply at least three different utterances")
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                         num_workers=1, local_files_only=True)
    runs = [dialogue(model, key, Path(ref)) for key, ref in args.dialogue or []]
    if args.joined:
        runs.append(joined(model, args.joined, args.indices))
    if args.controlled:
        runs.append(controlled(model, args.controlled, args.indices, rapid=args.rapid))
    results = []
    for run in runs:
        for row in run:
            results.append(row)
            print(row["case"], row["kind"], row["mode"], round(row["cpu"], 3),
                  summarize([row["after"]]), [a["result"] for a in row["summary"]["alerts"]],
                  flush=True)
        args.output.write_text(json.dumps(results, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    main()
