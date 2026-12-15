"""Reference-free warnings and a bounded second pass for Indonesian focus windows."""

from collections import Counter
from difflib import SequenceMatcher
from functools import cache
from math import ceil

from focus_hallucinations import inspect_output
from focus_policy import anchored_retention, loop, quality, tokens, valid_times
from focus_shadow import RATE, hypothesis
from gaming_context import decode_id, needs_terms, word_edits

HIGH_RISK = frozenset({"weak_cluster", "speech_gap", "abnormal_repetition",
                       "unsupported_speech", "compression",
                       "empty", "invalid_metrics"})


def speech_regions(signal):
    from faster_whisper.vad import get_speech_timestamps

    return [(s["start"] / RATE, s["end"] / RATE) for s in
            get_speech_timestamps(signal, min_speech_duration_ms=400,
                                  min_silence_duration_ms=200, speech_pad_ms=0)]


def uncovered(words, spans):
    """Only look for gaps inside real pieces, never in the inserted silence."""
    for left, right in spans:
        cursor = left
        for word in words:
            if word["start"] >= right:
                break
            if word["start"] - cursor >= 1.5:
                yield cursor, word["start"]
            cursor = max(cursor, word["end"])
        if right - cursor >= 1.5:
            yield cursor, right


def specific_term(word, known):
    # Short colloquial words have many unrelated neighbours at edit distance one.
    parts = tokens(word["text"])
    if len(parts) != 1:
        return False
    token = parts[0]
    code = any(c.isdigit() for c in token) and any(c.isalpha() for c in token)
    if word["probability"] >= (0.7 if code else 0.5) or (not code and len(token) < 4):
        return False
    return token not in known and any(
        len(t) >= 4 and SequenceMatcher(None, token, t).ratio() >= 0.8 for t in known
    )


def inspect_window(original, signal, mapping, hints, *, boundaries=(), events=None, speech=None):
    duration = len(signal) / RATE
    words = original["words"]
    score = quality(original)
    if not valid_times(words, duration) or (words and score is None):
        return ["invalid_metrics"], [], [], None

    flags = []
    weak = [i for i, w in enumerate(words) if w["probability"] < 0.5]
    if weak:
        flags.append("low_confidence")
    if any(b == a + 2 for a, b in zip(weak, weak[2:])):
        flags.append("weak_cluster")

    if speech is None:
        speech = cache(lambda: speech_regions(signal))

    repeated, suspects = inspect_output(original, signal, mapping, boundaries, speech)
    if repeated:
        flags.append("repetition")
    flags.extend(dict.fromkeys(event["kind"] for event in suspects))
    if events is not None:
        events.extend(suspects)
    if original["compression"] > 2.4:
        flags.append("compression")
    if not words:
        flags.append("empty")
    gaps = list(uncovered(words, [(a / RATE, b / RATE) for a, b, _ in mapping]))
    missing = []
    if gaps:
        missing = [(max(a, c), min(b, d)) for a, b in gaps for c, d in speech()
                   if min(b, d) - max(a, c) >= 1.0]
    if missing:
        flags.append("speech_gap")
        return flags, weak, missing, "beam"
    if "unsupported_speech" in flags:
        return flags, weak, [], None
    if words and original["no_speech"] < 0.6:
        if (("compression" in flags or "abnormal_repetition" in flags) and "weak_cluster" in flags
                and score < -0.9):
            return flags, weak, [], "beam"
        if hints and score >= -1.2 and needs_terms(original, duration, hints):
            known = {"".join(tokens(t)) for t in hints.split(",")}
            if any(specific_term(w, known) for w in words):
                flags.append("term_match")
                return flags, weak, [], "terms"
    return flags, weak, [], None


def improves(original, candidate, duration, missing):
    words = candidate["words"]
    score = quality(candidate)
    if (score is None or score < -0.9 or candidate["no_speech"] >= 0.4
            or candidate["compression"] > 2.4 or loop(tokens(candidate["text"]))
            or not valid_times(words, duration) or any(w["end"] <= w["start"] for w in words)):
        return False
    if original["words"]:
        if (score < quality(original) + 0.05
                or anchored_retention(original, candidate, [], None)
                or len(tokens(candidate["text"])) < len(tokens(original["text"]))):
            return False
    elif any(not any(a <= (w["start"] + w["end"]) / 2 <= b for a, b in missing)
             for w in words):
        # With no anchors, do not introduce captions outside verified speech.
        return False
    # A higher aggregate score alone cannot repair a specific uncovered interval.
    return all(any(w["probability"] >= 0.7 and a <= (w["start"] + w["end"]) / 2 <= b
                   for w in words) for a, b in missing)


def source_times(intervals, mapping):
    result = []
    for a, b in intervals:
        for left, right, source in mapping:
            start, end = max(left, round(a * RATE)), min(right, round(b * RATE))
            if start < end:
                result.append([round((source + start - left) / RATE, 3),
                               round((source + end - left) / RATE, 3)])
    return result


class SmartRetry:
    def __init__(self, speech_seconds, *, boundaries=(), local_repair=False, general=True,
                 cross_turn="off", source_audio=None, source_floor=0):
        self.boundaries = boundaries
        self.local_repair = local_repair
        self.general = general
        self.cross_turn = cross_turn
        self.source_audio = source_audio
        self.source_floor = source_floor
        self.suggestions = 0
        self.limit = min(3, max(1, ceil(speech_seconds / 60)))
        self.attempts = self.accepted = self.windows = 0
        self.counts = Counter()
        self.alerts = []

    def review(self, model, signal, mapping, segments, hints, *, used=0):
        self.windows += 1
        self.last = dict(window=self.windows, flags=[], high_risk=False, retry=None, result="skipped")
        try:
            original = hypothesis(segments)
            suspects = []
            speech = cache(lambda: speech_regions(signal))
            flags, weak, missing, action = inspect_window(
                original, signal, mapping, hints, boundaries=self.boundaries, events=suspects,
                speech=speech,
            )
            self.counts.update(flags)
            if flags:
                spans = [(original["words"][i]["start"], original["words"][i]["end"]) for i in weak]
                self.last.update(flags=flags, high_risk=bool(HIGH_RISK.intersection(flags)),
                                 suspects=suspects, weak=source_times(spans, mapping),
                                 gaps=source_times(missing, mapping), start=mapping[0][2] / RATE)
                self.alerts.append(self.last)
            context = None
            shadow = self.cross_turn == "shadow"
            # Observation must not displace a configured caption-changing retry.
            observe = shadow and not self.local_repair and not (
                action and (self.general or action == "terms"))
            if suspects and (self.local_repair or observe or self.cross_turn == "pilot"):
                from focus_repair import plan_repair, repair, turn_context

                plan = plan_repair(original, suspects, mapping, self.boundaries)
                if plan is None or "unsupported_speech" in flags:
                    self.last["result"] = "no_safe_span"
                    return segments, {}, False
                if observe or self.cross_turn == "pilot":
                    context = turn_context(plan, signal, self.source_audio, self.boundaries,
                                           speech(), self.source_floor)
                    if context is None and not self.local_repair:
                        self.last["result"] = "no_turn_context"
                        return segments, {}, False
                action = "local"
            elif not self.general and action != "terms":
                action = None
            if not action:
                return segments, {}, False
            if self.attempts + used >= self.limit:
                self.last["result"] = "budget"
                return segments, {}, False
            if action == "local":
                active = speech()
                if not any(min(b, plan.right / RATE) - max(a, plan.left / RATE) >= 0.4
                           for a, b in active):
                    self.last["result"] = "no_speech_support"
                    return segments, {}, False
                self.last["retry_seconds"] = round((plan.end - plan.begin) / RATE, 3)
                if context is not None:
                    clip, offset = context
                    self.last.update(retry_seconds=round(len(clip) / RATE, 3),
                                     context_start=round((plan.source - plan.left + offset) / RATE, 3))
            self.attempts += 1
            self.last["retry"] = "cross_turn" if context is not None else action
            duration = len(signal) / RATE
            if action == "local":
                chosen, reason = repair(model, signal, segments, original, plan, active, self.last,
                                        context=context)
                if observe and reason == "local_repair":
                    self.suggestions += 1
                    self.last["result"] = "would_repair"
                    return segments, {}, True
                self.last["result"] = reason
                self.accepted += int(reason == "local_repair")
                return chosen, {}, True
            if action == "terms":
                other = list(decode_id(model, signal, hints))
                edits, reason = word_edits(original, hypothesis(other), hints, duration)
                self.last["result"] = reason
                self.accepted += bool(edits)
                return segments, edits, True
            other = list(decode_id(model, signal, beam_size=3))
            candidate = hypothesis(other)
            if improves(original, candidate, duration, missing):
                _, issues = inspect_output(candidate, signal, mapping, self.boundaries, speech)
                if issues:
                    self.last["result"] = "suspect_candidate"
                    return segments, {}, True
                self.accepted += 1
                self.last["result"] = "recovered"
                return other, {}, True
            self.last["result"] = "rejected"
        except Exception:
            # The first pass remains usable if VAD or an optional decode fails.
            self.last["result"] = "error"
            self.counts["error"] += 1
        return segments, {}, self.last["retry"] is not None

    def summary(self):
        result = dict(windows=self.windows, limit=self.limit, attempts=self.attempts,
                      accepted=self.accepted, counts=dict(self.counts), alerts=self.alerts)
        if self.cross_turn != "off":
            result.update(cross_turn=self.cross_turn, suggestions=self.suggestions)
        return result
