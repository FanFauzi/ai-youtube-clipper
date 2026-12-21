"""Small pairwise text ranker for self-contained Indonesian clips. No network or media I/O."""
from bisect import bisect_right
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from fastapi import HTTPException

import highlights

MODEL = Path(__file__).parent / "models" / "editorial-pairs.json"
VERSION = 1
FEATURES = ("question", "surprise", "specific", "fragment", "emotion", "explanation",
            "contrast", "closure", "return", "resolution")
QUESTIONS = highlights.QUESTIONS | set("siapa kapan apakah apa berapa mana bisakah benarkah mungkinkah".split())
SURPRISE = highlights.REACTIONS | set(
    "serius coba bayangin bayangkan rahasia justru ternyata pernah faktanya jangan bahaya kaget mustahil salah".split())
VALUE = set("karena sebab artinya misalnya contoh caranya solusi supaya harus sebaiknya jadi fakta idealnya maksimal".split())
REACTION = highlights.REACTIONS | set("tertawa ketawa ngakak lucu parah marah takut kaget bohong sedih nangis".split())
TURN = highlights.TURNS | set("namun faktanya justru sebaliknya berbeda salah".split())
RESOLUTION = set("jadi makanya akhirnya intinya betul benar bener ternyata kesimpulannya sebab".split())
FILLER = set("ya iya iyah sih tuh kan dong gitu ini itu ada mau nah oke heeh hmm oh lah terus dan yang deh kalau".split())
STOP = FILLER | QUESTIONS | REACTION | TURN | VALUE | SURPRISE | set(
    "enggak tidak kita sama saya kalau banget juga paling kayak dengan buat bisa untuk dalam sudah udah lebih "
    "lagi dari orang semua mereka atau jadi lagi waktu tadi benar bener masih juga dokter terus maksudnya".split())
FINISH = re.compile(r"""[.!?]["')”]*$""")
DANGLING = set("karena tapi kalau dan atau yang agar supaya dengan untuk ke di namun terus ketika".split())


def tokens(text):
    return highlights.WORD.findall(text.casefold())


def subject(words):
    return {w for w in words if len(w) >= 4 and w not in STOP}


def opening(text):
    text = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)[0]
    words = tokens(text)
    if not words:
        return (0, 0, 0, 1)
    head = set(words)
    question = bool(head & QUESTIONS or "?" in text)
    surprise = bool(head & SURPRISE or "!" in text or (words[0] in TURN and len(subject(words)) >= 2))
    specific = min(1, len(subject(words)) / 3) if len(words) >= 3 else 0
    fragment = (words[0] in {"terus", "dan", "tapi", "nah", "iya", "itu"} or
                (words[0] in FILLER and not (question or surprise)))
    return tuple(map(float, (question, surprise, specific, fragment)))


def features(text, intro=None):
    """Only transcript text enters training. Six words approximate missing three-second timestamps."""
    words = tokens(text)
    first = opening(intro if intro is not None else " ".join(text.split()[:6]))
    middle = set(words[6:])
    emotional = min(1., sum(w in REACTION for w in words[6:]) / 4)
    useful = min(1., len(middle & VALUE) / 3)
    tail = set(words[-24:])
    anchor = subject(words[:16])
    closure = bool(words and FINISH.search(text.rstrip()) and words[-1] not in DANGLING)
    callback = sum(min(1., len(anchor & subject(part)) / 2) for part in (
        words[16:len(words)//2], words[len(words)//2:-24], words[-24:])) / 3
    return (*first, emotional, useful,
            float(bool(middle & TURN)), float(closure), callback, float(bool(tail & RESOLUTION)))


def predict(vector, weights):
    margin = sum(x * w for x, w in zip(vector, weights))
    return 1 / (1 + math.exp(-margin))


def load_model():
    try:
        raw = MODEL.read_bytes()
        data = json.loads(raw)
        weights = data["weights"]
        if (data["version"] != VERSION or data["features"] != list(FEATURES)
                or not isinstance(weights, list) or len(weights) != len(FEATURES)
                or any(type(x) not in (int, float) or not -10 <= x <= 10 for x in weights)):
            raise ValueError
        return weights, sha256(raw).hexdigest()
    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(422, "Model klip lokal belum siap. Jalankan train_editorial.py atau pilih durasi lain.") from None


def first_seconds(groups, i):
    """Use only cues starting within 3 s. Estimate partial cues proportionally."""
    limit = groups[i]["start"] + 3000
    parts = []
    for j in range(i, min(i+20, len(groups))):
        group = groups[j]
        if group["start"] >= limit:
            break
        text = " ".join(group["lines"])
        if group["end"] > limit:
            words = text.split()
            count = int(len(words) * (limit-group["start"]) / (group["end"]-group["start"]))
            text = " ".join(words[:count])
        parts.append(text)
    return " ".join(parts).strip()[:240]


def windows(groups, cuts, left, targets, weights):
    """One best ending per promising opener. Bound dense and pathological subtitle inputs."""
    texts = [" ".join(g["lines"]) for g in groups]
    words = [tokens(text) for text in texts]
    closed = [bool(FINISH.search(t) and w and w[-1] not in DANGLING) for t, w in zip(texts, words)]
    boundaries = [round(c*1000) for c in cuts]
    keywords = set().union(*targets)
    candidates = []
    for i, group in enumerate(groups):
        a = group["start"]
        if a < round(left*1000) or a + 60000 > boundaries[-1]:
            continue
        limit = min(a + 120000, boundaries[bisect_right(boundaries, a)])
        if limit < a + 60000 or not words[i]:
            continue
        intro = first_seconds(groups, i)
        question, surprise, specific, fragment = opening(intro)
        if not (question or surprise) or not specific:
            continue
        if i and not closed[i-1] and a - groups[i-1]["end"] < 300 and words[i][0] not in (QUESTIONS | SURPRISE):
            continue
        anchor = subject(tokens(intro))
        if not anchor:
            continue
        speech = size = 0
        seen = set()
        endings = []
        for j in range(i, min(i+150, len(groups))):
            last = groups[j]
            b = last["end"]
            size += len(texts[j])
            if b > limit or size > 5500 or (j > i and last["start"] - groups[j-1]["end"] > 4500):
                break
            speech += b - last["start"]
            seen.update(words[j])
            if (b-a < 60000 or not closed[j] or speech < .55*(b-a) or len(seen) < 20
                    or (targets and not any(seen & term for term in targets))):
                continue
            tail = set(w for row in words[max(i, j-4):j+1] for w in row)
            # Prefer an answer or return to the subject over an unanswered new question.
            if texts[j].endswith("?"):
                continue
            priority = 2*bool(anchor & tail) + bool(tail & RESOLUTION) + bool(tail & REACTION)
            endings.append((priority, j))
        best = None
        for _, j in sorted(endings, key=lambda item: -item[0])[:4]:
            text = " ".join(texts[i:j+1])
            vector = features(text, intro)
            _, _, _, _, emotion, explanation, contrast, closure, callback, resolution = vector
            if not closure or not (emotion or explanation) or not (callback or resolution):
                continue
            matches = sorted(set(tokens(text)) & keywords) if keywords else []
            hook = round(15 + 12*specific + 3*question - 6*fragment)
            value = round(14*max(emotion, explanation) + 6*min(emotion, explanation) + 5*contrast)
            context = round(6 + 10*callback + 4*resolution)
            learned = 25 * predict(vector, weights)
            factors = {"Pembuka 3 detik": hook, "Emosi atau nilai": value,
                       "Konteks dan penutup": context, "Model pasangan": round(learned)}
            score = sum(factors.values())
            potential = dict(score=score, factors=factors)
            rank = score + min(6, len(matches)*2) + learned - round(learned)
            if best is None or rank > best[0]:
                best = (rank, a, groups[j]["end"], potential, matches, None)
        if best:
            candidates.append(best)
    return candidates
