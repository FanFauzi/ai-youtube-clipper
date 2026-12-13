"""Word error rate for short utterances, independent of the audio models."""

import re
import unicodedata


def normalize(text):
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[^\w\s]", "", text).split()


def score(reference, hypothesis):
    """Count substitutions, deletions and insertions on one optimal alignment."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    if not ref:
        raise ValueError("Referensi harus mengandung kata.")

    # Each cell holds (distance, substitutions, deletions, insertions).
    previous = [(j, 0, 0, j) for j in range(len(hyp) + 1)]
    for i, expected in enumerate(ref, 1):
        row = [(i, 0, i, 0)]
        for j, actual in enumerate(hyp, 1):
            if expected == actual:
                row.append(previous[j - 1])
                continue
            # On ties, prefer substitution, then deletion, then insertion.
            sub, delete, insert = previous[j - 1], previous[j], row[-1]
            row.append(min(
                (sub[0] + 1, sub[1] + 1, sub[2], sub[3]),
                (delete[0] + 1, delete[1], delete[2] + 1, delete[3]),
                (insert[0] + 1, insert[1], insert[2], insert[3] + 1),
                key=lambda cell: cell[0],
            ))
        previous = row
    _, substitutions, deletions, insertions = previous[-1]
    return {
        "words": len(ref),
        "substitutions": substitutions,
        "deletions": deletions,
        "insertions": insertions,
    }


def summarize(scores):
    """Compute corpus WER using total reference words, not average percentages."""
    totals = {key: 0 for key in ("words", "substitutions", "deletions", "insertions")}
    for result in scores:
        for key in totals:
            totals[key] += result[key]
    if not totals["words"]:
        raise ValueError("Referensi kosong.")
    errors = totals["substitutions"] + totals["deletions"] + totals["insertions"]
    return {**totals, "errors": errors, "wer_percent": 100 * errors / totals["words"]}
