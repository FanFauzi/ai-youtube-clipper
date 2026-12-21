"""Local extractive description models. Only matched exports may reuse supplied copy."""
from collections import Counter
import json
from pathlib import Path
import re

import story
import upload_copy as copy

MODEL = Path(__file__).parent / "models" / "description.json"
FEATURES = ("early", "question", "explanation", "contrast", "detail", "recurring",
            "distinct", "length", "filler", "complete")
IGNORED = copy.STOP | set("dokter orang coba banget sama kayak punya apa mungkin sudah ternyata berarti pertama silakan sendiri sebelum menurut bilang nanya".split())
FILLER = set("tuh kan ya nih lah eh ee kayak sih gitu kok dong".split())
QUESTION = re.compile(r"^(kenapa|kapan|apa|bagaimana|mengapa|gimana|siapa|berapa|pernahkah|benarkah)\b", re.I)


def words(text):
    return copy._key(text).split()


def terms(text):
    return {w for w in words(text) if len(w) >= 4 and w not in IGNORED}


def bigrams(text):
    items = words(text)
    return {" ".join(pair) for pair in zip(items, items[1:])}


def sentences(text):
    lines = copy._sentences(text)[:200]
    counts = Counter(w for line in lines for w in terms(line))
    for index, line in enumerate(lines):
        line = re.sub(r"\b(\w+)(?:,?\s+\1\b)+", r"\1", line, flags=re.I)
        tokens = words(line)
        keys = terms(line)
        if (not 5 <= len(tokens) <= 32 or len(line) > 220 or len(keys) < 2
                or len(set(tokens)) < .72*len(tokens) or story.HANGING.search(line.casefold())
                or "#" in line or "://" in line):
            continue
        question = line.endswith("?") or bool(QUESTION.match(line))
        features = (
            1 - index/max(1, len(lines)-1), question,
            bool(set(tokens) & {"karena", "sebab", "supaya", "artinya", "contohnya", "makanya", "misalnya"}),
            bool(copy.TURN.search(line)), any(t.isdigit() for t in tokens),
            sum(counts[w] > 1 for w in keys)/len(keys), min(len(keys)/6, 1),
            min(len(tokens)/18, 1), min(sum(t in FILLER for t in tokens)/3, 1),
            line.endswith((".", "!", "?")),
        )
        yield index, line, features


def _roots(keys):
    # A possessive suffix alone adds no new detail to the body.
    return {w.removesuffix("nya") if len(w) >= 7 else w for w in keys}


def select(text, model):
    """Rank original sentences for the opening and body. Keep the body in source order."""
    rows = list(sentences(text))

    def score(row, role):
        return sum(x*w for x, w in zip(row[2], model[role]))

    narrative = model["version"] == 2
    hooks = [r for r in rows if (r[2][1] or (narrative and r[2][-1] and r[2][-2] < 1))
             and len(r[1]) <= 110
             and not re.match(r"^(?:ke|makanya|jadi|terus|berarti|yang)\b", r[1], re.I)]
    if not hooks:
        return None
    # Select an opening and a related sentence together. Never stitch distant remarks.
    pairs = []
    for hook in hooks:
        anchor = terms(hook[1])
        for row in rows:
            _, line, vector = row
            distance = row[0] - hook[0]
            follow_up = narrative and not hook[2][1] and vector[1] and distance <= 3
            if (not 1 <= distance <= 10 or (vector[1] and not follow_up)
                    or not vector[-1] or vector[-2] == 1):
                continue
            keys = terms(line)
            shared = len(keys & anchor)
            if follow_up and (shared < 2 or not line.endswith("?")):
                continue
            if not shared or (not follow_up and shared >= .85*len(keys)):
                continue
            weight = score(hook, "hook") + score(row, "body") + .4*shared - .08*distance
            if narrative:
                if not follow_up and _roots(keys) <= _roots(anchor):
                    continue
                if all(w in {"kayaknya", "misalnya", "maksudnya", "soalnya", "rasanya"} for w in keys & anchor):
                    continue
                weight += .5*follow_up + .2*min(2, len(bigrams(hook[1]) & bigrams(line)))
                weight += .5*(hook[2][5] + vector[5]) - .5*(hook[2][-2] + vector[-2])
            pairs.append((weight, hook, row))
    if not pairs:
        return None
    _, hook, first = max(pairs, key=lambda p: p[0])
    body = [first]
    for row in rows:
        if first[2][1]:
            break
        if row[0] != body[-1][0]+1:
            continue
        if (len(body) >= model["sentences"] or row[2][1] or not row[2][-1] or row[2][-2] == 1
                or sum(len(r[1])+1 for r in body)+len(row[1]) > model["length"]
                or not terms(row[1]) & (terms(hook[1]) | terms(first[1]))):
            break
        body.append(row)
    opening = hook[1].rstrip(".!?") + "?" if hook[2][1] else hook[1]
    context = " ".join(line[0].upper() + line[1:] for _, line, _ in sorted(body))
    return opening[0].upper() + opening[1:], context


def reference(model, text, source, clip_id):
    # Source match alone is insufficient after edits, range imports or re-renders.
    if not source or not re.fullmatch(r"\d{1,8}-\d{1,8}", clip_id or ""):
        return None
    a, b = map(int, clip_id.split("-"))
    actual = bigrams(text)
    for item in model["references"]:
        if source != "https://www.youtube.com/watch?v=" + item["video"]:
            continue
        left, right = item["start"], item["end"]
        overlap = min(b, right) - max(a, left)
        if overlap < .9*(right-left) or overlap < .75*(b-a):
            continue
        expected = set(item["bigrams"])
        if actual and expected and len(expected & actual) >= .55*max(len(expected), len(actual)):
            return item
    return None


def suggest(text, base, source, clip_id):
    if not text or not MODEL.is_file():
        return None
    try:
        model = json.loads(MODEL.read_text(encoding="utf-8"))
        return suggest_with(model, text, base, source, clip_id)
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        # A missing or damaged optional model must never block an export.
        return None


def suggest_with(model, text, base, source=None, clip_id=None):
    if model["features"] != list(FEATURES) or model["version"] not in (1, 2):
        return None
    if not (1 <= model["tags"] <= 10 and 1 <= model["sentences"] <= 20 and 1 <= model["length"] <= 5000):
        return None
    for role in ("hook", "body"):
        if len(model[role]) != len(FEATURES) or not all(-10 <= v <= 10 for v in model[role]):
            return None
    ref = reference(model, text, source, clip_id)
    if ref:
        caption = "\n\n".join(filter(None, [ref["description"], ref["prompt"], ref["hashtags"]]))
        if (len(caption) > 5000 or re.search(r"[<>]", caption) or len(ref["hashtags"]) > 300
                or not re.fullmatch(r"#\w+(?: +#\w+)*", ref["hashtags"])):
            return None
        return dict(base, kind="reference", description=ref["description"], prompt=ref["prompt"],
                    hashtags=ref["hashtags"])
    # Never expose a hidden twist via the body or replace the English and gaming paths.
    if (base["kind"] == "setup" or copy.GAMING.search(text) or copy.english(text) or len(words(text)) < 45
            or not re.search(r"\b(yang|kamu|karena|untuk|kenapa|bagaimana|saya|bisa|mereka)\b", text, re.I)):
        return None
    result = select(text, model)
    if not result:
        return None
    hook, context = result
    prompt = copy._prompt(hook, base["kind"])
    if model["version"] == 2 and context.endswith("?"):
        prompt = ""
    elif prompt == "Kamu punya pengalaman serupa?":
        topic = next((m.group() for m in copy.TOPIC.finditer(hook)), None)
        if topic:
            prompt = f"Kalau kamu, apa pengalamanmu soal {topic}?"
        elif model["version"] == 2:
            prompt = ""
    # Prefer topical tags supported by these sentences over unrelated names elsewhere in the clip.
    visible = " " + copy._key(hook + " " + context) + " "
    topics = [tag for tag in base["tags"].split(", ") if " " + copy._key(tag) + " " in visible]
    hashtags, _ = copy._labels(topics)
    return dict(base, kind="learned", description=hook + "\n\n" + context, prompt=prompt,
                hashtags=" ".join(hashtags[:model["tags"]]) or "#Shorts")
