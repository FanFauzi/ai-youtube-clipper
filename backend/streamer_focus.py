"""Opt-in Indonesian streamer transcription using a known solo interval."""

from collections import defaultdict
import math
import os

import numpy as np

RATE = 16_000
GAP = RATE // 4
MAX_WINDOW = 25 * RATE
PAD = int(0.15 * RATE)


def load_diarizer():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    import torch
    from pyannote.audio import Pipeline

    torch.set_num_threads(2)
    pipeline = Pipeline.from_pretrained("pyannote/speaker-diarization-community-1")
    if pipeline is None:
        raise RuntimeError("Model Pyannote Community-1 belum tersedia di cache lokal.")
    pipeline.to(torch.device("cpu"))
    return pipeline


def target_speaker(turns, start, end, frames):
    """Vote by anchor duration."""
    if not (0 <= start < end <= frames / RATE):
        raise ValueError("Rentang contoh suara di luar durasi audio.")
    votes = defaultdict(float)
    for left, right, speaker in turns:
        seconds = min(end, right) - max(start, left)
        if seconds > 0:
            votes[speaker] += seconds
    if not votes:
        raise ValueError("Tidak ditemukan suara pada contoh streamer.")
    best = max(votes, key=votes.get)
    if votes[best] <= sum(votes.values()) / 2:
        raise ValueError("Contoh ambigu. Pilih bagian saat streamer berbicara sendiri.")
    return best


def target_ranges(turns, start, end, frames):
    """Retain the target even during simultaneous speech."""
    best = target_speaker(turns, start, end, frames)
    return speaker_ranges(turns, best, frames)


def speaker_ranges(turns, best, frames):
    spans = []
    for left, right, speaker in sorted(turns):
        if speaker != best:
            continue
        left = max(0, round(left * RATE) - PAD)
        right = min(frames, round(right * RATE) + PAD)
        if left >= right:
            continue
        if spans and left <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(right, spans[-1][1]))
        else:
            spans.append((left, right))
    return spans


def windows(audio, spans):
    """Pack short turns together. Map each packed interval to the source sample index."""
    pieces, mapping = [], []
    length = 0
    for start, end in spans:
        while start < end:
            size = min(end - start, MAX_WINDOW)
            if pieces and length + GAP + size > MAX_WINDOW:
                yield np.concatenate(pieces), mapping
                pieces, mapping, length = [], [], 0
            if pieces:
                pieces.append(np.zeros(GAP, dtype=audio.dtype))
                length += GAP
            pieces.append(audio[start:start + size])
            mapping.append((length, length + size, start))
            start += size
            length += size
    if pieces:
        yield np.concatenate(pieces), mapping


def restore_words(segments, mapping):
    """Split captions at cuts and map words to the source with the most overlap."""
    for segment in segments:
        current = None
        for word in segment.words or []:
            left, right = round(word.start * RATE), round(word.end * RATE)
            if right <= left or not word.word.strip():
                continue
            index = max(range(len(mapping)), key=lambda i:
                        min(right, mapping[i][1]) - max(left, mapping[i][0]))
            begin, end, source = mapping[index]
            left, right = max(left, begin), min(right, end)
            if right <= left:
                continue
            start_time = round((source + left - begin) / RATE, 3)
            end_time = round((source + right - begin) / RATE, 3)
            if current is None or current[0] != index:
                if current is not None:
                    yield current[1]
                current = (index, dict(start=start_time, end=end_time, text="", language="id"))
            caption = current[1]
            caption["text"] = (caption["text"] + word.word).strip()
            caption["end"] = max(caption["end"], end_time)
        if current is not None:
            yield current[1]


def transcribe_focus(audio, model, pipeline, start, end, *, output_start=0, shadow=False):
    """Use output_start to exclude an optional voice example prepended for diarization."""
    import torch

    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= len(audio) / RATE):
        raise ValueError("Rentang contoh suara di luar durasi audio.")
    result = pipeline({"waveform": torch.from_numpy(audio.copy()[None, :]), "sample_rate": RATE})
    turns = [(turn.start, turn.end, speaker) for turn, speaker in result.speaker_diarization]
    best = target_speaker(turns, start, end, len(audio))
    spans = speaker_ranges(turns, best, len(audio))
    spans = [(max(left, output_start), right) for left, right in spans if right > output_start]
    observer = None
    if shadow:
        try:
            from focus_shadow import FocusShadow
            observer = FocusShadow(audio, turns, best, start, end)
        except Exception:
            # An unavailable optional observer must leave the existing path usable.
            pass

    def decode(signal):
        segments, _ = model.transcribe(
            signal, language="id", temperature=0.0, beam_size=1, best_of=1,
            vad_filter=False, condition_on_previous_text=False, word_timestamps=True,
        )
        return segments

    transcript = []
    for signal, mapping in windows(audio, spans):
        segments = decode(signal)
        if observer is not None:
            segments = list(segments)
            observer.observe(signal, mapping, segments, decode)
        for caption in restore_words(segments, mapping):
            caption["id"] = len(transcript)
            transcript.append(caption)
    data = {
        "duration": round(len(audio) / RATE, 3),
        "target_ranges": [[a / RATE, b / RATE] for a, b in spans],
        "language": "id",
        "transcription_method": "Indonesian streamer - non-exclusive speaker turns",
        "segments": transcript,
    }
    if shadow:
        data["adaptive_evaluation"] = (observer.summary() if observer is not None
                                       else {"mode": "shadow", "error": "initialization_failed"})
    return data


def main():
    """Run inside the isolated diarization environment. Input is mono float32 PCM."""
    import contextlib
    import json
    import sys

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    audio = np.frombuffer(sys.stdin.buffer.read(), dtype=np.float32)
    start, end = map(float, sys.argv[1:3])
    if not 0 <= start < end <= len(audio) / RATE:
        sys.exit("Rentang contoh suara di luar durasi audio.")
    with contextlib.redirect_stdout(sys.stderr):
        from faster_whisper import WhisperModel

        pipeline = load_diarizer()
        model = WhisperModel(
            "small", device="cpu", compute_type="int8", cpu_threads=2,
            num_workers=1, local_files_only=True,
        )
        try:
            result = transcribe_focus(audio, model, pipeline, start, end,
                                      shadow=os.getenv("FOCUS_ADAPTIVE_SHADOW") == "1")
        except ValueError as error:
            sys.exit(str(error))
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
