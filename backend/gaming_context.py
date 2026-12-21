"""Optional Indonesian gaming context for the focus worker."""

from collections import Counter
from difflib import SequenceMatcher
import re

import numpy as np

from focus_policy import loop, quality, tokens, valid_times

DEFAULT_TERMS = (
    "GTA 6", "jet", "NPC", "respawn", "checkpoint", "ranked", "loot", "skin",
    "gameplay", "mabar", "nge-lag", "guys", "bro", "cuy", "gua", "lu", "nggak",
    "udah", "banget", "kayaknya", "dapet", "gimana",
)


def vocabulary(extra=""):
    """Bound the prompt and remove control sequences. Never rewrite recognized text."""
    terms = {}
    for raw in (*extra[:512].split(","), *DEFAULT_TERMS):
        word = " ".join(raw.split())
        if not re.fullmatch(r"[\w][\w .'-]{0,29}", word) or len(word.split()) > 3:
            continue
        if len(terms) >= 30 or sum(len(t) + 2 for t in terms.values()) + len(word) > 210:
            break
        terms.setdefault(word.casefold(), word)
    return ", ".join(terms.values())


def decode_id(model, signal, hints="", *, beam_size=1, repair=False):
    options = dict(language="id", temperature=0.0, beam_size=beam_size, best_of=1,
                   vad_filter=False, condition_on_previous_text=False, word_timestamps=True)
    if hints:
        options["hotwords"] = hints
    if repair:
        # Local retries only. Bound generation even if the decoder starts looping.
        options.update(repetition_penalty=1.2, no_repeat_ngram_size=3,
                       max_new_tokens=12 + len(signal) // 1600)
    segments, _ = model.transcribe(signal, **options)
    return segments


def quiet_cut(audio, start, end, rate, limit):
    """Choose a low-energy frame, leaving at least eight seconds in the final tail."""
    if end - start <= limit:
        return end
    latest = min(start + limit, end - 8 * rate)
    earliest = latest - 4 * rate
    frame = rate // 50
    # Keep the existing boundary if it is already quieter than its surroundings.
    radius = rate // 10
    boundary = audio[latest - radius:latest + radius]
    if np.mean(np.square(boundary, dtype=np.float64)) <= np.mean(
            np.square(audio[start:latest], dtype=np.float64)):
        return latest
    data = audio[earliest:latest].reshape(-1, frame)
    power = np.mean(data.astype(np.float64) ** 2, axis=1)
    smoothed = np.convolve(power, np.ones(5) / 5, mode="valid")
    # No useful pause: keep the longest window instead of an arbitrary noise minimum.
    if np.min(smoothed) >= np.median(smoothed) * 0.25:
        return latest
    index = len(smoothed) - 1 - int(np.argmin(smoothed[::-1]))
    return earliest + (index + 2) * frame + frame // 2


def _code(word):
    return bool(re.fullmatch(r"(?=[a-z0-9]*[a-z])(?=[a-z0-9]*[0-9])[a-z0-9]{2,8}", word))


def _uncertain_codes(h):
    return {t for w in h["words"] if w["probability"] < 0.7
            for t in tokens(w["text"]) if _code(t)}


def needs_terms(original, duration, hints=None):
    """Only retry ambiguous Indonesian speech on the same, unfiltered signal."""
    if quality(original) is None or not valid_times(original["words"], duration):
        return False
    words = original["words"]
    weak = sum(w["probability"] < 0.50 for w in words)
    if _uncertain_codes(original):
        return True
    if len(words) < 5 or weak < max(3, 0.10 * len(words)):
        return False
    known = set(tokens(hints or vocabulary()))
    return any(SequenceMatcher(None, t, term).ratio() >= 0.65
               for w in words if w["probability"] < 0.75 for t in tokens(w["text"])
               if len(t) >= 3 and t not in known for term in known if len(term) >= 3)


def term_counts(text, hints):
    """Count lexicon occurrences including attached Indonesian possessive -nya."""
    terms = {tuple(tokens(s)) for s in hints.split(",") if tokens(s)}
    words = tokens(text)
    hits = Counter()
    i = 0
    while i < len(words):
        for size in (3, 2, 1):
            chunk = tuple(words[i:i + size])
            if len(chunk) != size:
                continue
            stem = chunk[:-1] + (chunk[-1].removesuffix("nya"),)
            if chunk in terms or stem in terms:
                hits[chunk if chunk in terms else stem] += 1
                i += size
                break
        else:
            i += 1
    return hits


def prefer_terms(original, candidate, hints, duration):
    """A vocabulary retry is speculative. Reject shortening, loops and prompt copying."""
    before, after = quality(original), quality(candidate)
    if (before is None or after is None or not valid_times(candidate["words"], duration)
            or candidate["no_speech"] >= 0.60 or candidate["compression"] > 2.4
            or after < -1.2):
        return False, "weak_hint"
    old, new = tokens(original["text"]), tokens(candidate["text"])
    if old == new or loop(new):
        return False, "unchanged_or_loop"
    prompt = tokens(hints)
    if any(new[i:i + 4] == prompt[j:j + 4]
           for i in range(len(new) - 3) for j in range(len(prompt) - 3)):
        return False, "prompt_echo"
    if len(new) < 0.95 * len(old) or len(new) > 1.25 * len(old):
        return False, "length_change"
    uncertain = _uncertain_codes(original)
    protected = Counter(t for w in original["words"] if w["probability"] >= 0.90
                        for t in tokens(w["text"]) if t not in uncertain)
    if protected - Counter(new):
        return False, "lost_word"
    added = term_counts(candidate["text"], hints) - term_counts(original["text"], hints)
    if not added or added.total() > max(3, len(old) // 4):
        return False, "no_term_evidence"
    # Mixed letter/number fragments may be confidently repeated ASR mistakes.
    repaired = uncertain - set(new)
    if repaired and added.total() >= 2 and after >= before - 0.10:
        return True, "code_repair"
    if after >= before + 0.03:
        return True, "confidence_gain"
    return False, "insufficient_gain"


def word_edits(original, candidate, hints, duration):
    """Return replacements keyed by original word index, never an entire new transcript."""
    accepted, reason = prefer_terms(original, candidate, hints, duration)
    if not accepted:
        return {}, reason
    lexicon = {tuple(tokens(term)): term.strip() for term in hints.split(",") if tokens(term)}
    uncertain = _uncertain_codes(original)
    offered = candidate["words"]
    hits = term_counts(candidate["text"], hints)
    edits = {}
    cursor = 0
    for index, word in enumerate(original["words"]):
        old = tokens(word["text"])
        if len(old) != 1 or word["end"] <= word["start"]:
            continue
        code = old[0] in uncertain
        if (not code and word["probability"] >= 0.85) or tuple(old) in lexicon:
            continue
        for i in range(cursor, len(offered)):
            if offered[i]["start"] >= word["end"]:
                break
            if offered[i]["end"] <= word["start"]:
                continue
            for count in (3, 2, 1):
                group = offered[i:i + count]
                if len(group) != count:
                    continue
                # Require temporal overlap with at least half the shorter support.
                start, end = group[0]["start"], group[-1]["end"]
                overlap = min(end, word["end"]) - max(start, word["start"])
                if (end <= start or overlap < 0.5 * min(end - start, word["end"] - word["start"])
                        or end > word["end"] + 0.30 or start < word["start"] - 0.30):
                    continue
                term = tuple(tokens(" ".join(w["text"] for w in group)))
                if not term:
                    continue
                if term not in lexicon and term[-1].endswith("nya"):
                    # Keep a separately timed possessive suffix in the original.
                    suffix = original["words"][index + 1:index + 2]
                    if not suffix or tokens(suffix[0]["text"]) != ["nya"]:
                        continue
                    term = term[:-1] + (term[-1][:-3],)
                if term not in lexicon:
                    continue
                similarity = SequenceMatcher(None, old[0], "".join(term)).ratio()
                confidence = sum(w["probability"] for w in group) / count
                if code:
                    if similarity < 0.75 and (hits[term] < 2 or confidence < 0.70):
                        continue
                elif similarity < 0.60 or confidence < max(0.65, word["probability"] + 0.03):
                    continue
                edits[index] = re.sub(r"\w+", lambda _: lexicon[term], word["text"], count=1)
                cursor = i + count
                break
            if index in edits:
                break
    return edits, (reason if edits else "no_local_match")
