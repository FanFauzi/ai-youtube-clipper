"""Local evidence for reviewing suspicious Whisper output. Never remove words."""

from bisect import bisect_left, bisect_right
from statistics import median

import numpy as np

from focus_policy import tokens
from focus_shadow import RATE


def speaker_boundaries(turns, target):
    """Other speakers may start and finish inside a merged or padded target turn."""
    return sorted({round(t * RATE) for a, b, speaker in turns if speaker != target
                   for t in (a, b)})


def groups(words, mapping, boundaries):
    """Partition on real cuts, speaker changes and pauses, not Whisper segment breaks."""
    ends = [end for _, end, _ in mapping]
    group = []
    previous = None
    for word in words:
        mid = round((word["start"] + word["end"]) * RATE / 2)
        # Whisper can stack zero-duration tokens exactly on the last frame.
        i = bisect_left(ends, mid) if word["start"] == word["end"] else bisect_right(ends, mid)
        if i == len(mapping) or mid < mapping[i][0]:
            continue
        start, _, source = mapping[i]
        key = i, bisect_right(boundaries, source + mid - start)
        if group and (key != previous or word["start"] - group[-1]["end"] > 0.65):
            yield group, mapping[previous[0]]
            group = []
        group.append(word)
        previous = key
    if group:
        yield group, mapping[previous[0]]


def repetitions(words):
    """Find disjoint tandem repeats, including phrases longer than four words."""
    parts = [(token, i) for i, w in enumerate(words) for token in tokens(w["text"])]
    text = [token for token, _ in parts]
    left = 0
    while left < len(text):
        for width in range(1, 9):
            copies = 6 if width == 1 else (4 if width <= 4 else 3)
            right = left + width * copies
            if right > len(text):
                continue
            unit = text[left:left + width]
            if text[left:right] != unit * copies:
                continue
            while text[right:right + width] == unit:
                right += width
            yield words[parts[left][1]:parts[right - 1][1] + 1], width, (right - left) // width
            left = right
            break
        else:
            left += 1


def bounds(words, piece):
    begin, end, source = piece
    a = max(begin, round(words[0]["start"] * RATE))
    b = min(end, round(max(w["end"] for w in words) * RATE))
    return a, b, dict(start=round((source + a - begin) / RATE, 3),
                      end=round((source + b - begin) / RATE, 3))


def unstable_tail(run):
    """Find a timing failure after a regularly timed prefix of a repeated word."""
    durations = [w["end"] - w["start"] for w in run]
    for i in range(3, len(run) - 2):
        if durations[i] or durations[i + 1]:
            continue
        prefix = [d for d in durations[:i] if d > 0]
        if len(prefix) < 3 or max(durations[i + 2:]) < max(0.6, 3 * median(prefix)):
            continue
        if min(w["probability"] for w in run[i - 1:i + 2]) < 0.5:
            return i - 1 if run[i - 1]["probability"] < 0.5 else i
    return None


def inspect_output(original, signal, mapping, boundaries, speech):
    """Report times and evidence, keeping ordinary emphatic repetition advisory."""
    events = []
    repeated = False
    indices = {id(word): i for i, word in enumerate(original["words"])}
    for words, piece in groups(original["words"], mapping, boundaries):
        for run, width, copies in repetitions(words):
            repeated = True
            a, b, times = bounds(run, piece)
            collapsed = sum(w["start"] == w["end"] for w in run)
            weak = sum(w["probability"] < 0.5 for w in run)
            reasons = []
            if copies >= (12 if width == 1 else 6):
                reasons.append("excessive_copies")
            if width >= 5 and original["compression"] > 2.4:
                reasons.append("compressed_phrase")
            if collapsed >= 3 and 3 * collapsed >= len(run):
                reasons.append("collapsed_timing")
            if 2 * weak >= len(run) and width * copies * RATE > 9 * (b - a):
                reasons.append("dense_weak_words")
            if not reasons and width == 1 and len(run) == copies:
                tail = unstable_tail(run)
                if tail is not None:
                    _, _, times = bounds(run[tail:], piece)
                    times["prefix_words"] = tail
                    reasons.append("unstable_tail")
            if reasons:
                first = times.get("prefix_words", 0)
                # Preserve exact membership even when many words share a timestamp.
                times.update(first_word=indices[id(run[first])],
                             stop_word=indices[id(run[-1])] + 1)
                events.append(dict(times, kind="abnormal_repetition", evidence=reasons,
                                   unit_tokens=width, copies=copies, zero_duration=collapsed))

        if len(words) < 3:
            continue
        a, b, times = bounds(words, piece)
        if b - a < 0.8 * RATE:
            continue
        # A fast exchange or poor VAD coverage alone is not evidence of an invention.
        if np.max(np.abs(signal[a:b])) < 1e-4:
            evidence = "silent_audio"
        elif ((original["no_speech"] >= 0.6 or original["logprob"] < -1.0)
              and 2 * sum(w["probability"] < 0.5 for w in words) >= len(words)
              and not any(left < b / RATE and right > a / RATE for left, right in speech())):
            evidence = "weak_without_speech"
        else:
            continue
        events.append(dict(times, kind="unsupported_speech", evidence=[evidence]))
    return repeated, events
