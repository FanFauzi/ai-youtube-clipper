"""Offline paired language-routing benchmark. Persist metrics, never recognized text."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter, process_time

from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

from wer import score, summarize

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))
import transcription_service as service
from language_routing import RegionEncoder


def cases():
    folder = ROOT / "comparison_data"
    manifest = json.loads((folder / "bilingual.json").read_text(encoding="utf-8"))
    refs = json.loads((ROOT / "fleurs_validation/references.json").read_text(encoding="utf-8"))
    for case in manifest["cases"]:
        name = case["case"]
        path = folder / name / "input.wav"
        if hashlib.sha256(path.read_bytes()).hexdigest() != case["audio_sha256"]:
            raise ValueError(f"Audio differs from the reference manifest for {name}")
        reference = case["reference"]
        if name == "turns":
            reference = refs["id_id_3"]["text"] + " " + refs["en_us_3"]["text"]
        group = "target_only" if name in ("overlap", "game") else "complete"
        yield name, group, decode_audio(str(path), sampling_rate=16000), reference


class CountedModel(WhisperModel):
    def transcribe(self, *args, **kwargs):
        self.calls.append(kwargs["language"])
        return super().transcribe(*args, **kwargs)

    def encode(self, features):
        self.encodes += 1
        return super().encode(features)


class AdaptiveModel(RegionEncoder, CountedModel):
    pass


def run(model, method, case):
    name, group, audio, reference = case
    model.calls, model.encodes = [], 0
    stats = {}
    settings = dict(mode=method, diagnostics=stats)
    start, cpu = perf_counter(), process_time()
    segments = service._transcribe_audio(model, audio, **settings)
    timing = dict(wall=round(perf_counter() - start, 3), cpu=round(process_time() - cpu, 3))
    hypothesis = " ".join(s["text"] for s in segments)
    return dict(name=name, group=group, method=method,
                audio=hashlib.sha256(audio.tobytes()).hexdigest(),
                reference=hashlib.sha256(reference.encode()).hexdigest(),
                result=hashlib.sha256(json.dumps(segments, sort_keys=True).encode()).hexdigest(),
                languages=[s["language"] for s in segments], calls=model.calls,
                encodes=model.encodes, stats=stats, **timing, **summarize([score(reference, hypothesis)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=["dual", "adaptive"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cls = AdaptiveModel if args.method == "adaptive" else CountedModel
    model = cls("small", device="cpu", compute_type="int8", cpu_threads=2, num_workers=1,
                local_files_only=True)
    with args.output.open("x", encoding="utf-8") as file:
        for case in cases():
            row = run(model, args.method, case)
            print(json.dumps(row), file=file, flush=True)
            print(row["name"], row["errors"], row["words"], row["cpu"], row["encodes"], row["calls"],
                  flush=True)


if __name__ == "__main__":
    main()
