"""Check selective voice extraction on original gameplay, with optional manual references."""

import argparse
import json
import os
import sys

from benchmark_continuous import OUT, load_model, section, trial
from prepare_overlap import read
from score_overlap import BACKEND
from separate_overlap import ROOT, audio_digest, validate_cases
from wer import score, summarize


def inputs(base):
    items = json.loads((base / "cases.json").read_text(encoding="utf8"))
    validate_cases(items)
    return items


def prepare_case(audio_path, folder, name, excerpt, interval, transcript=None):
    """Make one new evaluation set. Keep local reference text out of version control."""
    import soundfile as sf
    from separate_overlap import RATE

    validate_cases([{"name": name}])
    if not 0 <= excerpt[0] <= interval[0] < interval[1] <= excerpt[1]:
        raise ValueError("The selected interval must lie inside the evaluated excerpt")
    clip = section(read(audio_path), excerpt[0], excerpt[1] - excerpt[0])
    item = dict(name=name, span=[0, len(clip)], source_excerpt=excerpt,
                overlap=interval, context=excerpt)
    if transcript is not None:
        item["reference"] = transcript.read_text(encoding="utf-8-sig").strip()
    folder.mkdir(parents=True, exist_ok=False)
    (folder / name).mkdir()
    sf.write(folder / name / "input.wav", clip, RATE, subtype="FLOAT")
    (folder / "cases.json").write_text(json.dumps([item], indent=2), encoding="utf8")


def native(base, output, sample_path, start, same_recording, reuse=False):
    reference = section(read(sample_path), start, 10)
    model = load_model()
    for item in inputs(base):
        if not item.get("overlap"):
            raise ValueError("Provide timestamps for the simultaneous voices")
        left, right = item["span"]
        excerpt = item["source_excerpt"]
        if item["name"] in same_recording and not (start + 10 <= excerpt[0] or start >= excerpt[1]):
            raise ValueError("Voice sample must be outside the test excerpt")
        audio = read(base / item["name"] / "input.wav")[left:right]
        trial(model, output / item["name"],
              audio, reference, excerpt, item["overlap"], reuse=reuse, context=item.get("context"))


def decoder(language):
    from faster_whisper import WhisperModel
    from evaluate_diarization_wer import DECODE, WHISPER

    model = WhisperModel(**WHISPER, local_files_only=True)
    options = dict(DECODE, language=language)

    def decode(audio):
        segments, _ = model.transcribe(audio, **options)
        return " ".join(s.text.strip() for s in segments)

    return decode


def measure(base, output, language, rescore, reuse=False):
    report = output / ("scores.json" if language == "id" else f"scores_{language}.json")
    previous = json.loads(report.read_text(encoding="utf8")) if rescore or reuse else {}
    rows = {}
    if not rescore:
        decode = decoder(language)
    totals = {}
    items = inputs(base)
    for item in items:
        name = item["name"]
        folder = output / name
        data = json.loads((folder / "report.json").read_text(encoding="utf8"))
        left, right = item["span"]
        original = read(base / name / "input.wav")[left:right]
        if (audio_digest(original) != data["input_hash"] or data["overlap"] != item["overlap"]
                or data.get("context") != item.get("context")
                or data.get("excerpt", item["source_excerpt"]) != item["source_excerpt"]):
            raise ValueError("Stale input")
        hashes = {"original": data["input_hash"]}
        hashes.update({k: v["output_hash"] for k, v in data["results"].items()})
        rows[name] = {}
        cache = {entry["digest"]: entry["text"] for entry in previous.get(name, {}).values()}
        for method, digest in hashes.items():
            audio = read(folder / (method + ".wav"))
            if audio_digest(audio) != digest:
                raise ValueError("Unexpected waveform")
            if digest not in cache:
                if rescore:
                    raise ValueError("Stale transcript")
                cache[digest] = decode(audio)
            entry = dict(text=cache[digest], digest=digest)
            rows[name][method] = entry
            if item.get("reference"):
                entry["metrics"] = summarize([score(item["reference"], entry["text"])])
                totals.setdefault(method, []).append(entry["metrics"])
            else:
                entry.pop("metrics", None)
        print(name, "done", flush=True)
    for method, results in totals.items():
        if len(results) != sum(bool(item.get("reference")) for item in items):
            raise ValueError("Missing paired score")
        print(method, [r["errors"] for r in results], summarize(results))
    report.write_text(json.dumps(rows, indent=2), encoding="utf8")


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["prepare", "extract", "transcribe", "rescore"])
    parser.add_argument("--audio", type=Path, help="Full mono WAV for prepare")
    parser.add_argument("--transcript", type=Path, help="Optional manual text file")
    parser.add_argument("--excerpt", nargs=2, type=float)
    parser.add_argument("--interval", nargs=2, type=float)
    parser.add_argument("--group", default="native", help="Output subdirectory of continuous")
    parser.add_argument("--language", choices=["id", "en"], default="id")
    parser.add_argument("--base", type=Path, default=ROOT / "native")
    parser.add_argument("--reference", type=Path, default=ROOT / "gta.wav")
    parser.add_argument("--start", type=float, default=0.2)
    parser.add_argument("--same-recording", nargs="*", default=["gta"])
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    if not args.group.isidentifier():
        parser.error("Group must be a directory name without separators")
    output = OUT / args.group
    os.environ["HF_HUB_OFFLINE"] = "1"
    sys.path.insert(0, str(BACKEND))
    if args.mode == "prepare":
        if not args.audio or not args.excerpt or not args.interval or len(args.same_recording) != 1:
            parser.error("Provide --audio, --excerpt, --interval and one --same-recording ID")
        prepare_case(args.audio, args.base, args.same_recording[0], args.excerpt,
                     args.interval, args.transcript)
    elif args.mode == "extract":
        native(args.base, output, args.reference, args.start, args.same_recording, args.reuse)
    else:
        measure(args.base, output, args.language, args.mode == "rescore", args.reuse)
