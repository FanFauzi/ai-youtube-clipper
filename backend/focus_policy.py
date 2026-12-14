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


def retention(original, new, spans, repeated):
    old = tokens(original["text"])
    if repeated:
        left, right, _ = repeated
        old = old[:left] + old[right:]
    if len(new) < 0.8 * len(old) or sum(map(len, new)) < 0.7 * sum(map(len, old)):
        return "shortened"
    protected = Counter()
    for w in original["words"]:
        if w["probability"] >= 0.85 and not near(w, spans):
            protected.update(tokens(w["text"]))
    if repeated:
        # Exempt only occurrences inside the detected loop, not the rest of the window.
        protected &= Counter(old)
    if protected - Counter(new):
        return "lost_confident_word"
    return None


def choose(original, spans, duration, start, alternate):
    """Evaluate at most one alternative, deferring all separation work to the callback."""
    spans = windows_of_overlap(spans, start, duration)
    if sum(b - a for a, b in spans) + 1e-9 < 0.20:
        return "original", "insufficient_overlap"
    old = tokens(original["text"])
    before = quality(original)
    repeated = loop(old)
    if old and before is None:
        return "original", "missing_confidence"
    if old and not repeated:
        local = [w["probability"] for w in original["words"] if near(w, spans)]
        if before >= -0.20 or (before >= -0.90 and local and sum(local) >= 0.72 * len(local)):
            return "original", "confident_original"

    candidate = alternate()
    if candidate is None:
        return "original", "extraction_unavailable"
    new = tokens(candidate["text"])
    after = quality(candidate)
    if (after is None or candidate["compression"] > 2.4 or candidate["no_speech"] >= 0.60
            or after < -1.25 or loop(new)):
        return "original", "unreliable_extraction"
    if not old:
        if after < -1:
            return "original", "unreliable_extraction"
        return "extracted", "recover_empty"
    if new == old:
        return "original", "same_words"
    risk = retention(original, new, spans, repeated)
    if risk:
        return "original", risk
    gain = after - before
    if repeated and gain >= 0.05:
        return "extracted", "loop_recovery"
    if gain < (0.10 if after < -1 else 0.05):
        return "original", "insufficient_gain"
    return "extracted", "relative_gain"
