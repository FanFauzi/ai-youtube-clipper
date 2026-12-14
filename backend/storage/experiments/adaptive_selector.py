"""Reference-free, segment-level decision between original and voice-isolated ASR."""

from collections import Counter
import math

from wer import normalize

MIN_OVERLAP = 0.20
MIN_GAIN = 0.05


def overlap_seconds(spans, duration, start=0.0):
    """Union length, excluding any clean enrollment prefix and out-of-bounds times."""
    if not math.isfinite(duration) or not 0 <= start < duration:
        raise ValueError("Invalid interval")
    total = 0.0
    cursor = start
    for a, b in sorted(spans):
        if not math.isfinite(a) or not math.isfinite(b) or b <= a:
            raise ValueError("Invalid overlap")
        left, right = max(a, cursor), min(b, duration)
        if right > left:
            total += right - left
            cursor = right
    return total


def quality(candidate):
    """Heuristic score, not a calibrated probability. Larger is better."""
    if not normalize(candidate["text"]) or not candidate["words"]:
        return None
    logp = candidate.get("logprob")
    silence = candidate.get("no_speech")
    compression = candidate.get("compression")
    probs = [w.get("probability") for w in candidate["words"]]
    if not all(isinstance(v, (int, float)) and math.isfinite(v)
               for v in [logp, silence, compression, *probs]):
        return None
    if not (compression >= 0 and 0 <= silence <= 1 and all(0 <= p <= 1 for p in probs)):
        return None
    return (logp + 0.4 * (sum(probs) / len(probs) - 1)
            - 0.5 * silence - 0.25 * max(0, compression - 2))


def loss_warning(original, extracted, spans):
    old, new = normalize(original["text"]), normalize(extracted["text"])
    if len(new) < 0.8 * len(old) or sum(map(len, new)) < 0.7 * sum(map(len, old)):
        return "shortened"
    # Protect confident words away from the overlap, including repeated occurrences.
    protected = Counter()
    for w in original["words"]:
        near = any(w["start"] < b + 0.15 and w["end"] > a - 0.15 for a, b in spans)
        if not near and w["probability"] >= 0.85:
            protected.update(normalize(w["text"]))
    if protected - Counter(new):
        return "lost_confident_word"
    return None


def decide(original, spans, duration, start, get_extracted):
    """Return action, reason. Only request another decode when the gate opens."""
    if overlap_seconds(spans, duration, start) + 1e-9 < MIN_OVERLAP:
        return "original", "insufficient_overlap"
    baseline = quality(original)
    if baseline is not None and baseline >= -0.20:
        return "original", "confident_original"
    extracted = get_extracted()
    if extracted is None:
        return "original", "extraction_unavailable"
    improved = quality(extracted)
    if (improved is None or extracted["no_speech"] >= 0.6 or extracted["compression"] > 2.4
            or improved < -1.0):
        return "original", "unreliable_extraction"
    if not normalize(original["text"]):
        return "extracted", "recover_empty"
    if baseline is None:
        return "original", "missing_confidence"
    if normalize(original["text"]) == normalize(extracted["text"]):
        return "original", "same_words"
    relevant = [(max(start, a), min(duration, b)) for a, b in spans if a < duration and b > start]
    risk = loss_warning(original, extracted, relevant)
    if risk:
        return "original", risk
    if improved < baseline + MIN_GAIN:
        return "original", "insufficient_gain"
    return "extracted", "confidence_gain"
