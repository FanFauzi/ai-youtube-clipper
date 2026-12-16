"""Compare two shorter first passes to a saved full-window decode of the same audio."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

from benchmark_natural_dialogue import RATE, decode_id, timed, visible
from gaming_context import quiet_cut
from report_natural_dialogue import measure, validate


def check_input(audio, baseline, reference):
    validate(reference, [baseline])
    if (baseline["packed"] or baseline["seconds"] != 25 or audio.shape != (25 * RATE,)
            or audio.dtype != np.float32 or not np.isfinite(audio).all()
            or hashlib.sha256(audio).hexdigest() != baseline["sha256"]):
        raise ValueError("Expected the original unpacked 25 s mono float32 window")


def decode_split(model, audio):
    # Search four seconds centred on the midpoint, with no padding or discarded samples.
    cut = quiet_cut(audio, 0, len(audio), RATE, len(audio) // 2 + 2 * RATE)
    words = []
    for start, end in ((0, cut), (cut, len(audio))):
        segments = list(decode_id(model, audio[start:end]))
        words.extend(visible(segments, [(0, end - start, start)]))
    return cut, words


def compare(model, audio, baseline, reference):
    check_input(audio, baseline, reference)

    def scores(words):
        return measure(reference, [((w["start"] + w["end"]) / 2, w["text"]) for w in words])

    trials = []
    for row in baseline["runs"]:
        (cut, words), cost = timed(lambda: decode_split(model, audio))
        trials.append(dict(cut=cut / RATE, first=row["first"], split=cost,
                           before=scores(row["original"]), after=scores(words), words=words))
    return dict(sha256=baseline["sha256"], summary=summarize(trials), trials=trials)


def summarize(trials):
    """Keep per-trial scores when the medians hide a change in recognition."""
    summary = {}
    for mode, cost in (("before", "first"), ("after", "split")):
        scores = [trial[mode] for trial in trials]
        solo = scores[0]["solo"].values()
        mixed = scores[0]["mixed"].values()
        summary[mode] = dict(
            median_cpu=median(trial[cost]["cpu"] for trial in trials),
            median_wall=median(trial[cost]["wall"] for trial in trials),
            stable_scores=all(s == scores[0] for s in scores),
            first_trial=dict(solo_errors=sum(s["errors"] for s in solo),
                             solo_words=sum(s["words"] for s in solo),
                             matched=sum(s["matched"] for s in mixed),
                             phrase_words=sum(s["words"] for s in mixed),
                             rendered_words=scores[0]["rendered_words"]))
    return summary


def main():
    from faster_whisper import WhisperModel

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="16 kHz mono float32 NPY, first 25 seconds")
    parser.add_argument("baseline", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path, help="Private JSON including transcript words")
    args = parser.parse_args()
    if args.output.resolve() in (args.audio.resolve(), args.baseline.resolve(), args.reference.resolve()):
        parser.error("Output must be separate from all inputs")
    audio = np.load(args.audio, allow_pickle=False)[:25 * RATE]
    baseline = json.loads(args.baseline.read_text(encoding="utf-8-sig"))
    reference = json.loads(args.reference.read_text(encoding="utf-8-sig"))
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                         num_workers=1, local_files_only=True)
    result = compare(model, audio, baseline, reference)
    args.output.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    print(json.dumps(result["summary"], allow_nan=False))


if __name__ == "__main__":
    main()
