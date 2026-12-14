"""Apply experimental selective extraction to one short interval. No media uploads."""

import argparse
from pathlib import Path

import numpy as np
import soundfile as sf

from benchmark_continuous import load_model, section
from continuous_voice import select_voice, windows
from extract_tse import extract
from prepare_overlap import read
from score_overlap import localize, preview
from separate_overlap import MAX_SECONDS, RATE


def isolate(model, clip, reference, overlap, strategy):
    """Times in seconds relative to the excerpt. Use a disjoint speaker example."""
    if (clip.ndim != 1 or not 0 < len(clip) <= MAX_SECONDS * RATE or not np.isfinite(clip).all()
            or not 0 <= overlap[0] < overlap[1] <= len(clip) / RATE):
        raise ValueError("Use a short excerpt with the overlap inside it")
    parts = windows(reference)
    if not np.any(np.abs(reference) > 1e-4):
        raise ValueError("Silent voice sample")
    if strategy == "loud":
        from voxlock.core import fit_sample
        voices = [fit_sample(reference)]
    elif strategy == "stable":
        voices = [select_voice(reference)[0]]
    elif strategy == "full":
        voices = [voice for _, voice in parts]
    else:
        raise ValueError("Expected loud, stable or full")
    outputs = [localize(clip, extract(model, clip, voice), [0, len(clip) / RATE], overlap)
               for voice in voices]
    return np.mean(outputs, axis=0, dtype=np.float64).astype(np.float32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Mono 16 kHz WAV")
    parser.add_argument("--voice-file", type=Path, help="Defaults to the input WAV")
    parser.add_argument("--voice", nargs=2, type=float, required=True, metavar=("START", "END"))
    parser.add_argument("--excerpt", nargs=2, type=float, required=True, metavar=("START", "END"))
    parser.add_argument("--overlap", nargs=2, type=float, required=True, metavar=("START", "END"))
    parser.add_argument("--strategy", choices=["loud", "stable", "full"], required=True)
    parser.add_argument("--output", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    voice_file = args.voice_file or args.input
    a, b = args.voice
    start, stop = args.excerpt
    if voice_file.samefile(args.input) and max(a, start) < min(b, stop):
        parser.error("The voice sample and test excerpt must be disjoint")
    if args.output.exists():
        parser.error("Choose a new output directory")
    reference = section(read(voice_file), a, b - a)
    clip = section(read(args.input), start, stop - start)
    overlap = [round((t - start) * RATE) / RATE for t in args.overlap]
    result = isolate(load_model(), clip, reference, overlap, args.strategy)
    args.output.mkdir(parents=True, exist_ok=False)
    sf.write(args.output / "extracted.wav", result, RATE, subtype="FLOAT")
    sf.write(args.output / "review.wav", preview(clip, result), RATE)


if __name__ == "__main__":
    main()
