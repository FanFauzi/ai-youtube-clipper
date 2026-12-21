"""Opt-in Indonesian streamer transcription using a known solo interval."""

from collections import Counter, defaultdict
import math
import os

import numpy as np

from gaming_context import decode_id, needs_terms, quiet_cut, vocabulary, word_edits

RATE = 16_000
GAP = RATE // 4
MAX_WINDOW = 25 * RATE
THREADS = int(os.getenv("CLIPPER_THREADS", "2"))
PAD = int(0.15 * RATE)


def load_diarizer():
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    import torch
    from pyannote.audio import Pipeline

    torch.set_num_threads(THREADS)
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


def windows(audio, spans, *, natural=False):
    """Pack short turns together. Map each packed interval to the source sample index."""
    pieces, mapping = [], []
    length = 0
    for start, end in spans:
        while start < end:
            if natural and end - start > MAX_WINDOW:
                size = quiet_cut(audio, start, end, RATE, MAX_WINDOW) - start
            else:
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


def restore_words(segments, mapping, edits=None, *, include_words=False):
    """Split captions at cuts and map words to the source with the most overlap."""
    word_index = -1
    for segment in segments:
        current = None
        for word in segment.words or []:
            if word.word.strip():
                word_index += 1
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
            value = word.word
            if edits and word_index in edits:
                value = value.replace(value.strip(), edits[word_index], 1)
            if include_words:
                caption.setdefault("words", []).append(dict(word=value, start=start_time, end=end_time))
            caption["text"] = (caption["text"] + value).strip()
            caption["end"] = max(caption["end"], end_time)
        if current is not None:
            yield current[1]


def transcribe_focus(audio, model, pipeline, start, end, *, output_start=0, shadow=False,
                     natural=False, hints="", smart_retry=False, local_repair=False,
                     cross_turn="off", gap_recovery=False, learned_terms=""):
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
        return decode_id(model, signal, learned_terms)

    transcript = []
    reasons = Counter()
    attempts = accepted = 0
    checks = None
    # A diagnostic decode must never consume a later caption retry or change
    # the vocabulary-only path. Observe on projects without other retries.
    if cross_turn == "shadow" and (smart_retry or local_repair or hints or shadow or gap_recovery):
        cross_turn = "off"
    if smart_retry or local_repair or gap_recovery or cross_turn in ("shadow", "pilot"):
        from focus_diagnostics import SmartRetry
        from focus_hallucinations import speaker_boundaries

        checks = SmartRetry(sum(right - left for left, right in spans) / RATE,
                            local_repair=local_repair, general=smart_retry, gap_recovery=gap_recovery,
                            cross_turn=cross_turn, turns=turns, target=best,
                            boundaries=speaker_boundaries(turns, best))
    for signal, mapping in windows(audio, spans, natural=natural):
        segments = decode(signal)
        if observer is not None or hints or checks:
            segments = list(segments)
        attempted = False
        edits = {}
        if checks:
            segments, edits, attempted = checks.review(
                model, signal, mapping, segments, hints,
                used=observer.decodes if observer else 0,
            )
            if checks.last["retry"] == "terms":
                attempts += 1
                accepted += bool(edits)
                reasons[checks.last["result"]] += 1
        elif hints:
            from focus_shadow import hypothesis

            original = hypothesis(segments)
            duration = len(signal) / RATE
            if needs_terms(original, duration, hints):
                attempted = True
                attempts += 1
                try:
                    candidate = list(decode_id(model, signal, hints))
                    edits, reason = word_edits(original, hypothesis(candidate), hints, duration)
                    if edits:
                        accepted += 1
                    reasons[reason] += 1
                except Exception:
                    # An optional vocabulary retry must not discard a usable first pass.
                    reasons["hint_error"] += 1
            else:
                reasons["original_sufficient"] += 1
        if observer is not None:
            if attempted:
                observer.reasons["smart_retry" if checks else "vocabulary_retry"] += 1
            elif checks and checks.attempts + observer.decodes >= checks.limit:
                observer.reasons["retry_limit"] += 1
            else:
                observer.observe(signal, mapping, segments, decode)
        for caption in restore_words(segments, mapping, edits, include_words=True):
            caption["id"] = len(transcript)
            transcript.append(caption)
    data = {
        "duration": round(len(audio) / RATE, 3),
        "target_ranges": [[a / RATE, b / RATE] for a, b in spans],
        "language": "id",
        "transcription_method": "Indonesian streamer - non-exclusive speaker turns",
        "segments": transcript,
    }
    if checks:
        data["transcription_checks"] = checks.summary()
    if shadow:
        data["adaptive_evaluation"] = (observer.summary() if observer is not None
                                       else {"mode": "shadow", "error": "initialization_failed"})
    if hints or natural:
        data["context"] = dict(natural=natural, vocabulary=bool(hints), attempts=attempts,
                               accepted=accepted, reasons=dict(reasons))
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
            "small", device="cpu", compute_type="int8", cpu_threads=THREADS,
            num_workers=1, local_files_only=True,
        )
        try:
            hints = (vocabulary(os.getenv("FOCUS_GAMING_TERMS", ""))
                     if os.getenv("FOCUS_GAMING_HINTS") == "1" else "")
            result = transcribe_focus(audio, model, pipeline, start, end, hints=hints,
                                      learned_terms=os.getenv("FOCUS_LEARNED_TERMS", ""),
                                      cross_turn=sys.argv[3] if len(sys.argv) > 3 else "off",
                                      local_repair=os.getenv("FOCUS_LOCAL_REPAIR") == "1",
                                      smart_retry=os.getenv("FOCUS_SMART_RETRY") == "1",
                                      gap_recovery=os.getenv("FOCUS_GAP_RECOVERY") == "1",
                                      natural=os.getenv("FOCUS_LONG_CONTEXT") == "1",
                                      shadow=os.getenv("FOCUS_ADAPTIVE_SHADOW") == "1")
        except ValueError as error:
            sys.exit(str(error))
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
