"""Reference-free, bounded retry policy for Indonesian streamer windows."""

from collections import Counter
import math
import re
import unicodedata


def tokens(text):
    # Keep hyphenated repetitions visible to the loop detector.
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


def loop(words):
    """Return the first extreme repeated word/phrase and its extent."""
    for width in range(1, 5):
        copies = 6 if width == 1 else 4
        for left in range(len(words) - width * copies + 1):
            unit = words[left:left + width]
            right = left + width * copies
            if words[left:right] != unit * copies:
                continue
            while words[right:right + width] == unit:
                right += width
            return left, right, unit
    return None


def quality(h):
    if not tokens(h["text"]) or not h["words"]:
        return None
    logp, silence, compression = (h.get(k) for k in ("logprob", "no_speech", "compression"))
    probs = [w.get("probability") for w in h["words"]]
    if not all(isinstance(x, (int, float)) and math.isfinite(x)
               for x in (logp, silence, compression, *probs)):
        return None
    if not (0 <= silence <= 1 and compression >= 0 and all(0 <= x <= 1 for x in probs)):
        return None
    return (logp + 0.4 * (sum(probs) / len(probs) - 1)
            - 0.5 * silence - 0.25 * max(0, compression - 2))


def windows_of_overlap(spans, start, duration):
    if not math.isfinite(duration) or not 0 <= start < duration:
        raise ValueError("Invalid window")
    merged = []
    for a, b in sorted(spans):
        if not math.isfinite(a) or not math.isfinite(b) or b <= a:
            raise ValueError("Invalid overlap")
        a, b = max(start, a), min(duration, b)
        if b <= a:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


def near(word, spans):
    return any(word["start"] < b + 0.15 and word["end"] > a - 0.15 for a, b in spans)


def shortened(original, new, repeated):
    old = tokens(original["text"])
    if repeated:
        left, right, _ = repeated
        old = old[:left] + old[right:]
    return len(new) < 0.8 * len(old) or sum(map(len, new)) < 0.7 * sum(map(len, old))


def retention(original, new, spans, repeated):
    if shortened(original, new, repeated):
        return "shortened"
    protected = Counter()
    for w in original["words"]:
        if w["probability"] >= 0.85 and not near(w, spans):
            protected.update(tokens(w["text"]))
    if repeated:
        # Exempt only occurrences inside the detected loop, not the rest of the window.
        old = tokens(original["text"])
        protected &= Counter(old[:repeated[0]] + old[repeated[1]:])
    if protected - Counter(new):
        return "lost_confident_word"
    return None


def anchored_retention(original, candidate, spans, repeated):
    """Keep confident outside words near their own time, including near the seam."""
    new = tokens(candidate["text"])
    # First keep the global length constraints, but replace the bag-of-words check.
    if shortened(original, new, repeated):
        return "shortened"
    cursor = 0
    target = candidate["words"]
    token_index = 0
    for word in original["words"]:
        parts = tokens(word["text"])
        left = token_index
        token_index += len(parts)
        if repeated and left >= repeated[0] and token_index <= repeated[1]:
            continue
        if not parts or word["probability"] < 0.85:
            continue
        a, b = word["start"], word["end"]
        covered = sum(max(0, min(b, end) - max(a, start)) for start, end in spans)
        if covered > 0 and covered >= 0.30 * (b - a):
            continue
        # An identical token occurring elsewhere cannot justify a local deletion.
        # Allow Whisper to split a word across consecutive tokens.
        expected = "".join(parts)
        matched = False
        for i in range(cursor, len(target)):
            if target[i]["end"] < a - 0.45:
                continue
            if target[i]["start"] > b + 0.45:
                break
            actual = ""
            for j in range(i, min(len(target), i + 3)):
                if target[j]["start"] > b + 0.45:
                    break
                actual += "".join(tokens(target[j]["text"]))
                if actual == expected:
                    cursor = j + 1
                    matched = True
                    break
                if not expected.startswith(actual):
                    break
            if matched:
                break
        if not matched:
            return "lost_anchor"
    return None


def truncated_before_overlap(original, candidate, spans, before, after):
    """A weak, very short prefix may fail to transcribe the entire overlap."""
    if (before >= -1 or after < before or len(tokens(original["text"])) > 2
            or len(tokens(candidate["text"])) < 5):
        return False
    end = max(w["end"] for w in original["words"])
    left, right = spans[0]
    if right - left < 1 or end + 0.75 > left:
        return False
    return sum(w["probability"] >= 0.75 and w["end"] > left and w["start"] < right
               for w in candidate["words"]) >= 2


def valid_times(words, duration):
    last = 0
    for word in words:
        a, b = word.get("start"), word.get("end")
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float))
                and last <= a <= b <= duration + 0.05):
            return False
        last = a
    return True


def loss_spans(original, spans, duration):
    """Only consider simultaneous speech with weak or missing ASR coverage."""
    if not valid_times(original["words"], duration):
        return []
    if tokens(original["text"]) and quality(original) is None:
        return []
    result = []
    for a, b in windows_of_overlap(spans, 0, duration):
        if b - a + 1e-9 < 0.40:
            continue
        local = [w for w in original["words"] if w["end"] > a and w["start"] < b
                 and w["end"] > w["start"] and tokens(w["text"])]
        cursor = a
        gap = 0.0
        for word in local:
            gap = max(gap, word["start"] - cursor)
            cursor = max(cursor, word["end"])
        gap = max(gap, b - cursor)
        weak = local and sum(w["probability"] for w in local) / len(local) < 0.55
        repeated = loop(tokens(" ".join(w["text"] for w in local)))
        if not local or gap >= 0.45 or weak or repeated:
            result.append((a, b))
    return result


def local_loss(original, candidate, spans):
    """An unrelated insertion must not offset a deletion inside a risky interval."""
    def words(h, a, b):
        return [w for w in h["words"] if a <= (w["start"] + w["end"]) / 2 < b]

    for a, b in spans:
        old, new = words(original, a, b), words(candidate, a, b)
        accepted = Counter(t for w in new for t in tokens(w["text"]))
        protected = Counter(t for w in old if w["probability"] >= 0.85 for t in tokens(w["text"]))
        if protected - accepted or accepted.total() < sum(len(tokens(w["text"])) for w in old):
            return True
    return False


def choose(original, spans, duration, start, alternate, *, boundaries=False, guard_loss=False):
    """Evaluate at most one alternative, deferring all separation work to the callback."""
    spans = windows_of_overlap(spans, start, duration)
    if sum(b - a for a, b in spans) + 1e-9 < 0.20:
        return "original", "insufficient_overlap"
    if guard_loss:
        boundaries = True
        spans = loss_spans(original, spans, duration)
        if not spans:
            return "original", "low_loss_risk"
    old = tokens(original["text"])
    before = quality(original)
    repeated = loop(old)
    if old and before is None:
        return "original", "missing_confidence"
    if boundaries and not valid_times(original["words"], duration):
        return "original", "invalid_timing"
    if old and not repeated and not guard_loss:
        local = [w["probability"] for w in original["words"] if near(w, spans)]
        if before >= -0.20 or (before >= -0.90 and local and sum(local) >= 0.72 * len(local)):
            return "original", "confident_original"

    candidate = alternate()
    if candidate is None:
        return "original", "extraction_unavailable"
    new = tokens(candidate["text"])
    after = quality(candidate)
    if boundaries and not valid_times(candidate["words"], duration):
        return "original", "invalid_timing"
    if (after is None or candidate["compression"] > 2.4 or candidate["no_speech"] >= 0.60
            or after < -1.25 or loop(new)):
        return "original", "unreliable_extraction"
    if guard_loss and not repeated and local_loss(original, candidate, spans):
        return "original", "loss_in_overlap"
    if not old:
        if after < -1:
            return "original", "unreliable_extraction"
        return "extracted", "recover_empty"
    if new == old:
        return "original", "same_words"
    if boundaries and truncated_before_overlap(original, candidate, spans, before, after):
        return "extracted", "prefix_recovery"
    risk = (anchored_retention(original, candidate, spans, repeated) if boundaries
            else retention(original, new, spans, repeated))
    if risk:
        return "original", risk
    gain = after - before
    if repeated and gain >= 0.05:
        return "extracted", "loop_recovery"
    if gain < (0.10 if after < -1 else 0.05):
        return "original", "insufficient_gain"
    return "extracted", "relative_gain"
