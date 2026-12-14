"""Replay saved original Whisper scores and measure real risk-triggered extractions."""

import json
import os
import sys
from pathlib import Path

import numpy as np

from evaluate_diarization_wer import WHISPER
from prepare_focus_validation import BASE
from report_adaptive import check
from run_adaptive import inputs, load, timed
from separate_overlap import RATE, validate_cases
from wer import score, summarize

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from focus_policy import choose, loss_spans, windows_of_overlap
from focus_shadow import hypothesis, load_separator
from focus_single_pass import VoiceFilter, prepare_signal
from gaming_context import decode_id


def run():
    os.environ["HF_HUB_OFFLINE"] = "1"
    from faster_whisper import WhisperModel

    cases = load(BASE / "cases.json")
    validate_cases(cases)
    model = WhisperModel(**WHISPER, local_files_only=True)
    separator = None

    def shared():
        nonlocal separator
        if separator is None:
            separator = load_separator()
        return separator

    rows = []
    for item in cases:
        name = item["name"]
        folder = BASE / name
        check(folder, item)
        signal, info = inputs(folder, item)
        duration = len(signal) / RATE
        original = load(folder / "decision.json")["hypotheses"]["original"]
        spans = windows_of_overlap(info["spans"], item["start"], duration)
        risky = loss_spans(original, spans, duration)
        row = dict(name=name, original=original["text"], spans=spans, risky=risky,
                   original_cpu=original["cost"]["cpu"], retried=False, decoded=False)

        def alternate():
            row["retried"] = True
            left = round(item["start"] * RATE)
            local = [(a - item["start"], b - item["start"]) for a, b in risky]
            filtered, action = prepare_signal(signal[left:], local, VoiceFilter(signal[:left], shared),
                                              contextual=True)
            if action != "selective":
                row["fallback"] = action
                return None
            combined = np.concatenate((signal[:left], filtered))
            if np.array_equal(combined, signal):
                return original
            row["decoded"] = True
            candidate = hypothesis(list(decode_id(model, combined)))
            row["alternate"] = candidate["text"]
            return candidate

        def observe():
            return choose(original, spans, duration, item["start"], alternate, guard_loss=True)

        (choice, reason), cost = timed(observe)
        row.update(reason=reason, choice=choice, cost=cost,
                   proposed=row.get("alternate") if choice == "extracted" else original["text"])
        rows.append(row)
        print(name, reason, flush=True)
    references = load(BASE / "answers.json")
    result = dict(rows=rows)
    for method in ("original", "proposed"):
        result[method] = summarize(score(references[r["name"]]["reference"], r[method]) for r in rows)
    result.update(retries=sum(r["retried"] for r in rows), decodes=sum(r["decoded"] for r in rows),
                  original_cpu=sum(r["original_cpu"] for r in rows), extra_cpu=sum(r["cost"]["cpu"] for r in rows))
    print({k: v for k, v in result.items() if k != "rows"})
    (BASE / "loss_report.json").write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    run()
