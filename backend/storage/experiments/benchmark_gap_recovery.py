"""Replay selective recovery on saved first passes or deliberately blank FLEURS controls."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from types import SimpleNamespace as NS

import numpy as np

from benchmark_natural_dialogue import RATE, decode_id, timed, visible
from focus_diagnostics import SmartRetry, speech_gaps, speech_regions
from focus_gaps import load_gap_model, plan_gaps, recover
from focus_policy import valid_times
from report_natural_dialogue import measure, validate_reference


def replay(model, audio, original):
    if not valid_times(original, len(audio) / RATE):
        raise ValueError("Invalid first-pass timing")
    mapping = [(0, len(audio), 0)]
    anchors = [NS(word=" " + w["text"], start=w["start"], end=w["end"]) for w in original]
    segments = [NS(words=anchors)] if anchors else []
    log = {}

    def retry():
        gaps = speech_gaps(original, mapping, lambda: speech_regions(audio))
        plan = plan_gaps(gaps, original, mapping)
        if not plan:
            return segments, "skipped"
        return recover(model, audio, segments, plan, log)

    (chosen, reason), cost = timed(retry)
    old_ids = {id(w) for w in anchors}
    preserved = [w for s in chosen for w in s.words if id(w) in old_ids]
    if [(w.word.strip(), w.start, w.end) for w in preserved] != [
            (w["text"], w["start"], w["end"]) for w in original]:
        raise RuntimeError("An existing word changed")
    return dict(reason=reason, retry=cost, **log, words=visible(chosen, mapping))


def compare(model, audio, baseline, reference=None):
    if (baseline["packed"] or audio.ndim != 1 or audio.dtype != np.float32
            or not np.isfinite(audio).all() or not baseline["runs"]
            or len(audio) != round(baseline["seconds"] * RATE)
            or hashlib.sha256(audio).hexdigest() != baseline["sha256"]):
        raise ValueError("Expected the exact unpacked recording")
    if reference is not None:
        validate_reference(reference, [baseline])
    trials = []
    for row in baseline["runs"]:
        result = replay(model, audio, row["original"])
        if "first" in row:
            result["total_cpu"] = row["first"]["cpu"] + result["retry"]["cpu"]
        if reference is not None:
            for name, items in (("before", row["original"]), ("after", result["words"])):
                result[name] = measure(reference, [((w["start"] + w["end"]) / 2, w["text"])
                                                   for w in items])
        trials.append(result)
    summary = dict(repetitions=len(trials), median_cpu=median(t["retry"]["cpu"] for t in trials),
                   inserted=[t.get("inserted_words", 0) for t in trials],
                   stable=all(t["words"] == trials[0]["words"] for t in trials))
    if "total_cpu" in trials[0]:
        summary["median_total_cpu"] = median(t["total_cpu"] for t in trials)
    return dict(sha256=baseline["sha256"], summary=summary, trials=trials)


def controls(folder):
    from faster_whisper.audio import decode_audio

    refs = json.loads((folder / "references.json").read_text(encoding="utf8"))
    for name in ("id_id_0", "id_id_1", "id_id_2", "id_id_3", "id_id_6"):
        audio = decode_audio(str(folder / (name + ".wav")), sampling_rate=RATE)
        digest = hashlib.sha256(audio).hexdigest()
        duration = len(audio) / RATE
        baseline = dict(packed=False, seconds=duration, sha256=digest,
                        runs=[dict(original=[]) for _ in range(3)])
        ref = dict(sha256=[digest], utterances=[dict(speaker="solo", start=0, end=duration,
                                                    kind="solo", text=refs[name]["text"])])
        yield "blank_" + name, audio, baseline, ref


def paired(audio, reference):
    """Alternate retry order on identical uncached small-model first passes."""
    from faster_whisper import WhisperModel

    digest = hashlib.sha256(audio).hexdigest()
    validate_reference(reference, [dict(sha256=digest, seconds=len(audio) / RATE)])
    mapping = [(0, len(audio), 0)]
    model = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                         num_workers=1, local_files_only=True)
    rows = []
    for i in range(3):
        initial, first = timed(lambda: list(decode_id(model, audio)))
        original = visible(initial, mapping)
        row = dict(first=first, before=measure(reference, [
            ((w["start"] + w["end"]) / 2, w["text"]) for w in original]))
        for name in (("whole", "gaps") if i % 2 == 0 else ("gaps", "whole")):
            policy = SmartRetry(len(audio) / RATE, general=True, gap_recovery=name == "gaps")
            (selected, edits, _), cost = timed(lambda: policy.review(
                model, audio, mapping, initial, ""))
            if edits or policy.last["result"] in ("error", "gap_model_unavailable"):
                raise RuntimeError("Incomplete retry comparison")
            words = visible(selected, mapping)
            scores = measure(reference, [((w["start"] + w["end"]) / 2, w["text"]) for w in words])
            row[name] = dict(**cost, total_cpu=first["cpu"] + cost["cpu"],
                             decision=policy.last, scores=scores)
            del policy
        rows.append(row)
        print(i, first["cpu"], row["whole"]["cpu"], row["gaps"]["cpu"], flush=True)
    return dict(sha256=digest, trials=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New private JSON containing words")
    parser.add_argument("--case", nargs=3, action="append", metavar=("NPY", "BASELINE", "REF"),
                        help="Repeat for each case. Use - for an unscored recording.")
    parser.add_argument("--fleurs", type=Path, help="Local validation folder for blank controls")
    parser.add_argument("--paired", nargs=2, metavar=("NPY", "REF"),
                        help="Run both retry policies, loading base afresh in each trial")
    args = parser.parse_args()
    if args.output.exists() or bool(args.paired) == bool(args.case or args.fleurs):
        parser.error("Use a new output path and choose replay cases or a paired comparison")
    if args.paired:
        source, reference = args.paired
        audio = np.load(source, allow_pickle=False)
        if (audio.dtype != np.float32 or audio.ndim != 1 or not 0 < len(audio) <= 25 * RATE
                or not np.isfinite(audio).all()):
            parser.error("Expected a finite mono float32 window of up to 25 s")
        report = paired(audio, json.loads(Path(reference).read_text(encoding="utf-8-sig")))
        with args.output.open("x", encoding="utf8") as stream:
            json.dump(report, stream, allow_nan=False, default=np.generic.item)
        return
    model, load_cost = timed(load_gap_model)
    results = {}

    def run(name, audio, baseline, ref):
        if name in results:
            raise ValueError("Duplicate case")
        results[name] = compare(model, audio, baseline, ref)
        print(name, results[name]["summary"], flush=True)

    for source, path, reference in args.case or []:
        baseline = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        ref = None if reference == "-" else json.loads(Path(reference).read_text(encoding="utf-8-sig"))
        audio = np.load(source, allow_pickle=False)[:round(baseline["seconds"] * RATE)]
        run(Path(path).stem, audio, baseline, ref)
    if args.fleurs:
        for case in controls(args.fleurs):
            run(*case)
    with args.output.open("x", encoding="utf8") as stream:
        json.dump(dict(load=load_cost, cases=results), stream, allow_nan=False, default=np.generic.item)


if __name__ == "__main__":
    main()
