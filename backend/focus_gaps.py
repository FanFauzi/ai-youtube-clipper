"""One bounded Indonesian decode for uncovered speech. Never replace a word."""

from copy import copy
from dataclasses import dataclass

from focus_policy import loop, quality, tokens, valid_times
from focus_repair import damaged, with_words
from focus_shadow import hypothesis
from gaming_context import decode_id
from streamer_focus import GAP, RATE, windows

MAX_AUDIO = 12 * RATE
CONTEXT = RATE // 5


def load_gap_model():
    from faster_whisper import WhisperModel

    return WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2,
                        num_workers=1, local_files_only=True)


@dataclass(frozen=True)
class Gap:
    # All four coordinates are frames in the original worker window.
    begin: int
    left: int
    right: int
    end: int


def plan_gaps(missing, words, mapping):
    """Allow short context inside the same cut, never inside an existing word."""
    spans = sorted((round(a * RATE), round(b * RATE)) for a, b in missing)
    occupied = [(round(w["start"] * RATE), round(w["end"] * RATE)) for w in words]
    candidates = []
    for i, (a, b) in enumerate(spans):
        piece = next(((x, y) for x, y, _ in mapping if x <= a < b <= y), None)
        if not piece or b - a < RATE:
            continue
        left, right = piece
        if i:
            left = max(left, (spans[i - 1][1] + a) // 2)
        if i + 1 < len(spans):
            right = min(right, (spans[i + 1][0] + b) // 2)
        for x, y in occupied:
            if y <= a:
                left = max(left, y)
            elif x >= b:
                right = min(right, x)
            else:
                break
        else:
            if left <= a and b <= right:
                begin = max(left, a - CONTEXT)
                end = min(right, b + CONTEXT)
                if end - begin > MAX_AUDIO:
                    end = begin + MAX_AUDIO
                    b = min(b, end - CONTEXT)
                candidates.append(Gap(begin, a, b, end))

    chosen = []
    remaining = MAX_AUDIO
    for gap in sorted(candidates, key=lambda g: g.right - g.left, reverse=True):
        cost = gap.end - gap.begin + (GAP if chosen else 0)
        if cost <= remaining:
            chosen.append(gap)
            remaining -= cost
    # Isolated short noises are often classified as speech.
    if sum(g.right - g.left for g in chosen) < 2 * RATE:
        return []
    return sorted(chosen, key=lambda g: g.left)


def _phrases(words, gap, offset):
    """Break on weak words, padding, and pauses. Discard isolated guesses."""
    run = []
    for word in words:
        a = gap.begin + round(word.start * RATE) - offset
        b = gap.begin + round(word.end * RATE) - offset
        valid = (gap.left <= a < b <= gap.right and word.probability >= 0.7
                 and tokens(word.word) and not damaged(word.word) and len(word.word.strip()) < 64)
        if run and (not valid or a / RATE - run[-1].end > 0.65):
            yield run
            run = []
        if valid:
            placed = copy(word)
            placed.start, placed.end = a / RATE, b / RATE
            run.append(placed)
    if run:
        yield run


def _insert(segments, additions):
    """Split a caption only when an insertion falls between two of its words."""
    result = []
    pending = iter(additions)
    item = next(pending, None)
    for segment in segments:
        part = []
        for word in segment.words or []:
            while item and item.end <= word.start:
                if part:
                    result.append(with_words(segment, part))
                    part = []
                result.append(item)
                item = next(pending, None)
            part.append(word)
        if part:
            result.append(segment if len(part) == len(segment.words) else with_words(segment, part))
    if item:
        result.append(item)
        result.extend(pending)
    return result


def recover(model, signal, segments, plan, log):
    """Return original segments on a rejected retry. Caller handles model failures."""
    clip, pieces = next(windows(signal, [(g.begin, g.end) for g in plan]))
    log.update(retry_seconds=round(len(clip) / RATE, 3), gap_count=len(plan))
    other = list(decode_id(model, clip, repair=True))
    candidate = hypothesis(other)
    if (quality(candidate) is None or candidate["no_speech"] >= 0.4
            or candidate["compression"] > 2.4 or loop(tokens(candidate["text"]))
            or not valid_times(candidate["words"], len(clip) / RATE)):
        return segments, "weak_gap"
    words = [w for s in other for w in s.words or [] if w.word.strip()]
    if any(a.end > b.start for a, b in zip(words, words[1:])):
        return segments, "bad_timing"
    old = [w for s in segments for w in s.words or [] if w.word.strip()]
    additions = []
    for gap, (offset, _, _) in zip(plan, pieces, strict=True):
        for run in _phrases(words, gap, offset):
            text = tokens(" ".join(w.word for w in run))
            if len(run) < 2 or len(set(text)) < 2:
                continue
            before = [w for w in old if 0 <= run[0].start - w.end <= 0.65]
            after = [w for w in old if 0 <= w.start - run[-1].end <= 0.65]
            if ((before and tokens(before[-1].word)[-1:] == text[:1])
                    or (after and tokens(after[0].word)[:1] == text[-1:])):
                continue
            additions.append(with_words(other[0], run))
    if not additions:
        return segments, "weak_gap"
    log["inserted_words"] = sum(len(s.words) for s in additions)
    log["insertions"] = [[s.start, s.end] for s in additions]
    return _insert(segments, additions), "gap_recovered"
