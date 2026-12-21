"""Evaluate Indonesian streamer speech without scoring English dialogue as target words."""

import argparse
import hashlib
import json
import os
import sys
from time import perf_counter

import soundfile as sf

from benchmark_wer import peak_rss_mib
from compare_bilingual import BACKEND, WHISPER, run_app
from prepare_streamer import RATE, ROOT
from wer import score, summarize


def evaluate(text, segments):
    return summarize([score(text, " ".join(s["text"] for s in segments))])


def evaluate_id(text, segments):
    return evaluate(text, [s for s in segments if s["language"] == "id"])


def run(method):
    from faster_whisper import WhisperModel

    import transcription_service as service

    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    if method == "focus":
        from streamer_focus import load_diarizer, transcribe_focus

        pipeline = load_diarizer()
    model = WhisperModel(**WHISPER, local_files_only=True)
    report = []
    for item in cases:
        name = item["case"]
        path = ROOT / name / "input.wav"
        audio, rate = sf.read(path, dtype="float32")
        if audio.ndim != 1 or rate != RATE:
            raise ValueError("Expected mono 16 kHz")
        row = dict(case=name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        start = perf_counter()
        if method == "app":
            run_app(service, model, path)
            data = json.loads(path.with_name("transcript.json").read_text(encoding="utf-8"))
            segments = data["segments"]
        elif method == "id":
            hypothesis, _ = model.transcribe(audio, language="id", temperature=0.0,
                                            beam_size=1, best_of=1, vad_filter=False,
                                            condition_on_previous_text=False)
            segments = [dict(text=s.text.strip(), start=s.start, end=s.end) for s in hypothesis]
        else:
            data = transcribe_focus(audio, model, pipeline, *item["anchor"])
            segments = data["segments"]
            row["target_ranges"] = data["target_ranges"]
        row.update(seconds=perf_counter() - start, peak_mib=peak_rss_mib(),
                   metrics=evaluate(item["reference"], segments), segments=segments)
        if method == "app":
            row["id_filter"] = evaluate_id(item["reference"], segments)
        report.append(row)
        (ROOT / f"{method}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(method, name, "done", flush=True)


def compare():
    cases = json.loads((ROOT / "cases.json").read_text(encoding="utf-8"))
    for method in ("app", "id", "focus"):
        rows = json.loads((ROOT / f"{method}.json").read_text(encoding="utf-8"))
        if len(rows) != len(cases):
            raise ValueError("Incomplete benchmark")
        for item, row in zip(cases, rows):
            path = ROOT / item["case"] / "input.wav"
            if (item["case"] != row["case"]
                    or hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]
                    or evaluate(item["reference"], row["segments"]) != row["metrics"]
                    or (method == "app" and evaluate_id(item["reference"], row["segments"]) != row["id_filter"])):
                raise ValueError("Unpaired result")
        for key in (["metrics", "id_filter"] if method == "app" else ["metrics"]):
            print(method, key, [r[key]["errors"] for r in rows], summarize(r[key] for r in rows))
        print("Total seconds", sum(r["seconds"] for r in rows), "peak MiB", max(r["peak_mib"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=("app", "id", "focus", "compare"))
    args = parser.parse_args()
    sys.path.insert(0, str(BACKEND))
    os.environ.update(HF_HUB_OFFLINE="1", PYANNOTE_METRICS_ENABLED="0", WHISPER_MODEL_SIZE="small")
    if args.method == "compare":
        compare()
    else:
        run(args.method)
