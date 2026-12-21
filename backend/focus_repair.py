"""One bounded Whisper retry for a detected repetition, with read-only context."""

import re
from bisect import bisect_right
from copy import copy
from dataclasses import dataclass, replace

from focus_policy import loop, quality, tokens, valid_times
from focus_shadow import RATE, hypothesis
from gaming_context import decode_id

PAD = round(1.4 * RATE)
MAX_AUDIO = 15 * RATE
MIN_CONTEXT_PROB = 0.8
MAX_WORD_GAP = round(0.4 * RATE)


@dataclass(frozen=True)
class Repair:
    first: int
    stop: int
    left: int
    right: int
    begin: int
    end: int
    source: int


def select_context(plan, original, turns, target):
    """Only narrow a local crop. Times in turns are absolute source seconds."""
    if target is None or not turns:
        return plan, "missing_speaker"
    offset = plan.source - plan.left
    begin, end = plan.begin, plan.end
    covered = False
    for start, stop, label in turns:
        a, b = round(start * RATE) - offset, round(stop * RATE) - offset
        if b <= plan.begin or a >= plan.end or b <= a:
            continue
        if label == target:
            if a <= plan.left and plan.right <= b:
                covered = True
                begin, end = max(begin, a), min(end, b)
            continue
        if a < plan.right and b > plan.left:
            return plan, "overlap_in_repair"
        if b <= plan.left:
            begin = max(begin, b)
        if a >= plan.right:
            end = min(end, a)
    if not covered:
        return plan, "unconfirmed_target"
    if (begin, end) == (plan.begin, plan.end):
        return plan, "local_sufficient"

    words = original["words"]
    repeated = set(tokens(" ".join(w["text"] for w in words[plan.first:plan.stop])))

    def trusted_edge(indices, cursor, direction):
        # Walk out from the edit. Never jump over a weak word, pause or cut.
        edge = cursor
        for i in indices:
            word = words[i]
            left, right = round(word["start"] * RATE), round(word["end"] * RATE)
            gap = edge - right if direction < 0 else left - edge
            if not (begin <= left < right <= end and 0 <= gap <= MAX_WORD_GAP
                    and word["probability"] >= MIN_CONTEXT_PROB
                    and set(tokens(word["text"])) - repeated):
                break
            edge = left if direction < 0 else right
        return edge

    # Both changed margins need evidence. A word on the opposite side cannot
    # vouch for the identity of a speaker at this edge.
    if begin != plan.begin:
        begin = trusted_edge(range(plan.first - 1, -1, -1), plan.left, -1)
        if begin == plan.left:
            return plan, "no_left_anchor"
    if end != plan.end:
        end = trusted_edge(range(plan.stop, len(words)), plan.right, 1)
        if end == plan.right:
            return plan, "no_right_anchor"
    return replace(plan, begin=begin, end=end), "trusted_target"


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


def repair(model, signal, segments, original, plan, speech, log):
    """Decode a crop once and return the original groups on any failed guard."""
    clip = signal[plan.begin:plan.end]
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
            a = plan.begin + round(word.start * RATE)
            b = plan.begin + round(word.end * RATE)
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
