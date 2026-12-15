"""One bounded Whisper retry for a detected repetition, with read-only context."""

import re
from bisect import bisect_right
from copy import copy
from dataclasses import dataclass, replace

import numpy as np

from focus_policy import loop, quality, tokens, valid_times
from focus_shadow import RATE, hypothesis
from gaming_context import decode_id

PAD = round(1.4 * RATE)
MAX_AUDIO = 15 * RATE
TURN_RADIUS = 2 * RATE
EDGE = round(0.4 * RATE)


@dataclass(frozen=True)
class Repair:
    first: int
    stop: int
    left: int
    right: int
    begin: int
    end: int
    source: int


def turn_context(plan, signal, audio, boundaries, speech, floor=0):
    """Borrow up to two seconds past a nearby change, in original source time.

    The second return value maps decoded sample zero to packed time. It may
    be negative. The editable interval in the plan is never expanded.
    """
    left = plan.source
    right = left + plan.right - plan.left
    if (audio is None or not floor <= left < right <= len(audio)
            or not np.array_equal(audio[left:right], signal[plan.left:plan.right])):
        return None
    i = bisect_right(boundaries, left)
    if i < len(boundaries) and boundaries[i] < right:
        return None
    previous = boundaries[i - 1] if i else None
    following = boundaries[i] if i < len(boundaries) else None
    near_left = previous is not None and floor < previous and left - previous <= PAD
    near_right = following is not None and following < len(audio) and following - right <= PAD
    if not (near_left or near_right):
        return None

    # Keep at least the old margins and share remaining space between turns.
    begin = left - (plan.left - plan.begin)
    end = right + (plan.end - plan.right)
    # Silence near the loop isolates it from the next utterance. Also avoid
    # extending a margin that already contains enough of the adjacent turn.
    def voiced(a, b):
        return any(start * RATE < b and stop * RATE > a for start, stop in speech)

    near_left = (near_left and previous - begin < EDGE
                 and voiced(plan.left, plan.left + EDGE))
    near_right = (near_right and end - following < EDGE
                  and voiced(plan.right - EDGE, plan.right))
    extra_left = max(0, begin - max(floor, previous - TURN_RADIUS)) if near_left else 0
    extra_right = max(0, min(len(audio), following + TURN_RADIUS) - end) if near_right else 0
    spare = MAX_AUDIO - (end - begin)
    if spare <= 0 or not (extra_left or extra_right):
        return None
    add_left = min(extra_left, max(spare // 2, spare - extra_right))
    begin -= add_left
    end += min(extra_right, spare - add_left)
    if begin < floor or end > len(audio):
        return None
    return audio[begin:end], plan.left - (left - begin)


def plan_repair(original, suspects, mapping, boundaries):
    """Choose the longest eligible run within one source piece and speaker turn."""
    words = original["words"]
    options = []
    for event in suspects:
        if event["kind"] != "abnormal_repetition":
            continue
        if event["evidence"] == ["excessive_copies"] and original["compression"] <= 2.4:
            continue  # Well-timed cheers can be real.
        first, stop = event["first_word"], event["stop_word"]
        run = words[first:stop]
        left = round(run[0]["start"] * RATE)
        right = round(max(w["end"] for w in run) * RATE)
        # Never replace unrelated tokens skipped by grouping or tokenization.
        text = tokens(" ".join(w["text"] for w in run))
        width = event["unit_tokens"]
        if text != text[:width] * (event["copies"] - event.get("prefix_words", 0)):
            continue
        for a, b, source in mapping:
            if not a <= left < right <= b:
                continue
            # Detection assigns words by midpoint. Editing requires the whole
            # word to lie inside that turn, so preserve straddling edge words.
            mid = round((run[0]["start"] + run[0]["end"]) * RATE / 2)
            change = bisect_right(boundaries, source + mid - a)
            lower = max(a, a + boundaries[change - 1] - source) if change else a
            upper = min(b, a + boundaries[change] - source) if change < len(boundaries) else b
            while first < stop and round(words[first]["start"] * RATE) < lower:
                first += 1
            while stop > first and round(words[stop - 1]["end"] * RATE) > upper:
                stop -= 1
            if stop - first < 3:
                break
            left = round(words[first]["start"] * RATE)
            right = round(max(w["end"] for w in words[first:stop]) * RATE)
            if right > upper or not 1.2 * RATE <= right - left <= 14 * RATE:
                break
            if any(round(w["end"] * RATE) > left for w in words[:first]):
                break
            if stop < len(words) and round(words[stop]["start"] * RATE) < right:
                break
            # Balance context at the 15-second limit, borrowing unused right margin.
            margin = (MAX_AUDIO - (right - left)) // 2
            begin = max(a, left - PAD, min(left - margin, b - MAX_AUDIO))
            end = min(b, right + PAD, begin + MAX_AUDIO)
            options.append(Repair(first, stop, left, right, begin, end, source + left - a))
            break
    return max(options, key=lambda p: p.right - p.left, default=None)


def with_words(segment, words):
    part = copy(segment)
    part.words = words
    part.start, part.end = words[0].start, words[-1].end
    part.text = "".join(w.word for w in words).strip()
    return part


def splice(segments, plan, replacements):
    """Split affected caption groups. Keep every outside word object and timestamp."""
    before, after = [], []
    index = 0
    for segment in segments:
        words = [w for w in segment.words or [] if w.word.strip()]
        stop = index + len(words)
        if stop <= plan.first:
            before.append(segment)
        elif index >= plan.stop:
            after.append(segment)
        else:
            if index < plan.first:
                before.append(with_words(segment, words[:plan.first - index]))
            if stop > plan.stop:
                after.append(with_words(segment, words[plan.stop - index:]))
        index = stop
    return before + replacements + after


def damaged(text):
    # A decoder may turn a loop into a single stretched word instead.
    return any(re.search(r"([^\W\d_]{1,3})\1{2,}", t) for t in tokens(text))


def repair(model, signal, segments, original, plan, speech, log, *, context=None):
    """Decode a crop once and return the original groups on any failed guard."""
    clip, offset = context if context is not None else (signal[plan.begin:plan.end], plan.begin)
    other = list(decode_id(model, clip, beam_size=3, repair=True))
    result = hypothesis(other)
    words = result["words"]
    if (quality(result) is None or result["logprob"] < -1.1 or result["no_speech"] >= 0.55
            or result["compression"] > 2.4 or not valid_times(words, len(clip) / RATE)):
        return segments, "weak_repair"

    # Keep context read-only. A corrupt leading fragment may be followed by
    # usable dialogue. Never erase the corresponding original prefix.
    candidates = []
    floor = plan.left
    for segment in other:
        for word in segment.words or []:
            a = offset + round(word.start * RATE)
            b = offset + round(word.end * RATE)
            if not word.word.strip() or a < plan.left or b > plan.right:
                continue
            if damaged(word.word):
                if candidates and any(w.probability >= 0.7 for w in candidates):
                    return segments, "broken_word"
                candidates.clear()
                floor = b
                continue
            if b <= a or (candidates and a < round(candidates[-1].end * RATE)):
                return segments, "bad_timing"
            placed = copy(word)
            placed.start, placed.end = a / RATE, b / RATE
            candidates.append(placed)
    old = original["words"]
    if floor > plan.left:
        first = next((i for i in range(plan.first, plan.stop)
                      if round(old[i]["start"] * RATE) >= floor), None)
        if first is None:
            return segments, "no_clean_span"
        left = round(old[first]["start"] * RATE)
        plan = replace(plan, first=first, left=left, source=plan.source + left - plan.left)
        candidates = [w for w in candidates if round(w.start * RATE) >= left]

    proposed = tokens(" ".join(w.word for w in candidates))
    previous = tokens(" ".join(w["text"] for w in old[plan.first:plan.stop]))
    if (len(set(proposed)) < 2 or loop(proposed) or set(proposed) <= set(previous)
            or any(a == b == c for a, b, c in zip(proposed, proposed[1:], proposed[2:]))):
        return segments, "no_new_dialogue"
    if (sum(w.probability >= 0.7 for w in candidates) < 2
            or sum(w.probability for w in candidates) / len(candidates) < 0.5):
        return segments, "weak_words"

    # Only accept substantial coverage of the voiced part of the repair.
    active = [(max(a, plan.left / RATE), min(b, plan.right / RATE)) for a, b in speech
              if a < plan.right / RATE and b > plan.left / RATE]
    duration = sum(b - a for a, b in active)
    covered = sum(max(0, min(b, w.end) - max(a, w.start)) for a, b in active for w in candidates)
    if duration < 0.4 or covered < 0.5 * duration:
        return segments, "insufficient_coverage"
    left_context = tokens(old[plan.first - 1]["text"]) if plan.first else []
    right_context = tokens(old[plan.stop]["text"]) if plan.stop < len(old) else []
    if left_context[-1:] == proposed[:1] or right_context[:1] == proposed[-1:]:
        return segments, "boundary_echo"

    log.update(changed_start=round(plan.source / RATE, 3),
               changed_end=round((plan.source + plan.right - plan.left) / RATE, 3),
               removed_words=plan.stop - plan.first, inserted_words=len(candidates))
    return splice(segments, plan, [with_words(other[0], candidates)]), "local_repair"
