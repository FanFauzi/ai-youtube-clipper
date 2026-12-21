"""Extract short editorial alternatives from one export, without running ASR again."""

from collections import Counter
import re

import humor_hooks
import story


WORD = re.compile(r"[^\W_]+(?:[-'][^\W_]+)*")
MARKER = re.compile(r"\[[^\]\n]{1,70}\]|\((?:musik|music|applause|tepuk tangan)\)|[♪♫]", re.I)
INTRO = re.compile(r"^(?:(?:halo|hai|oke|okay|ok|nah|eh|iya|heeh|guys|well|hey|um|uh)\b[\s,.!]+)+", re.I)
PROMO = re.compile(r"\b(?:subscribe|like dan share|jangan lupa like|selamat datang di|"
                   r"welcome back|thanks for watching|terima kasih sudah menonton)\b", re.I)
TURN = re.compile(r"\b(?:malah|ternyata|justru|eh ternyata|tapi|padahal|instead|but|turns out)\b", re.I)
GAMING = re.compile(r"\b(?:gta|gameplay|gaming|minecraft|valorant|roblox|mobile legends|free fire|pubg|"
                    r"npc|ranked|respawn|fortnite|speedrun)\b", re.I)
TOPIC = re.compile(r"\b(?:GTA(?:\s+(?:\d|VI?))?|pesawat jet|pangkalan militer|mobile legends|free fire|"
                   r"minecraft|valorant|roblox|pubg|grand theft auto|battle royale|bintang lima|pinjam mobil|"
                   r"sepak bola|liverpool|arsenal|chelsea|liga inggris|"
                   r"manchester united|tim nasional|timnas|real madrid|piala dunia|liga champions|"
                   r"kopi hitam|kopi susu|kopi|angkat beban|lari maraton|olahraga|kesehatan mental|pola tidur|susah tidur|"
                   r"berat badan|gula darah|tidur siang|tips hidup|podcast|komedi|stand[- ]up comedy|"
                   r"machine learning|artificial intelligence|video editing|media sosial|youtube shorts|"
                   r"konten kreator|content creator|public speaking|air putih|heart rate|push[- ]up)\b", re.I)
STOP = humor_hooks.FILLER | set("""
    dari untuk dengan kalau tidak bukan dalam adalah tapi saja semua mereka akan ini jadi waktu itu
    kadang biar punya bahkan baru sampai mulai bener kanan lalu awal ayo lihat ngomong kalian
    doi guys bro cuy harus mau jawab pakai cuma tiba-tiba main pertama sayang selalu aja malah katanya
    kemarin salah kaya habis jelas samping balik kali jalan banyak amat berarti sini setelah akhirnya
    akhir sebenarnya misal ternyata padahal memang seperti penting jauh dengar dengar-dengar sebelah
    cara hasil doang banget kalah menang mas mbak hari terus bintang teman-teman
    kenapa kapan bagaimana apakah gimana fans langsung sedang bisa jangan lebih lagi
    begitu begini siapa mengapa dimana bikin membuat mencoba dijelaskan tips mudah pakai
    naik turun mendapat dapat karena sangat adalah telah sama saat selalu boleh sering
    what how who why with first sure only from into this that where they never your there time
    would really then look want their like said here back those about just right when have than will
    again them should these going someone people because the and are for you was were not but can
    been think some much more which didn't don't yeah well okay video shorts
""".split())


def _clean(line):
    line = MARKER.sub(" ", humor_hooks.LAUGH.sub(" ", line))
    line = INTRO.sub("", " ".join(line.split()).strip(" -–—,"))
    return re.sub(r"\s+([,.!?])", r"\1", line).strip(" -–—,")


def _key(text):
    return " ".join(WORD.findall(text.casefold()))


def _short(text, limit):
    if len(text) <= limit:
        return text
    return (text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,.-") or text[:limit - 1]) + "…"


def _sentences(text):
    # Keep abbreviations and remove repeated rolling captions from the copy only.
    parts = re.split(r"(?<!\bDr\.)(?<!\bProf\.)(?<!\bMr\.)(?<!\bMrs\.)(?<=[.!?])\s+|"
                     r"(?=\[(?:tertawa|laugh|tawa))", text, flags=re.I)
    result = []
    for part in parts:
        line = _clean(part)
        if not _key(line) or PROMO.search(line):
            continue
        if result and _key(result[-1]) == _key(line):
            continue
        result.append(line)
    return result


def _topics(lines, project, recurring):
    """Rank complete terms ahead of isolated words. Never add an unspoken project keyword."""
    candidates = {}
    project_words = set(_key(project).split())
    pairs = Counter()
    fallback = Counter()

    def add(term, priority):
        key = _key(term)
        if not key or key in STOP or len(term) > 46 or key.isdigit():
            return
        if key not in candidates or priority > candidates[key][0]:
            candidates[key] = (priority, term)

    for line in lines:
        for match in TOPIC.finditer(line):
            term = match.group()
            if term.lower().startswith("gta"):
                term = term.upper()
            add(term, 8 if " " in term else 6)
        words = WORD.findall(line)
        for i, word in enumerate(words):
            key = word.casefold()
            if key in STOP or len(key) < 2 or key.isdigit():
                continue
            if (word.isupper() and len(word) <= 6) or re.fullmatch(r"[A-Za-z]{1,3}\d+[A-Za-z]*", word):
                add(word, 6)
            elif key in project_words and len(word) >= 4:
                add(word, 4)
            elif i and word.istitle() and len(word) >= 4 and not line.isupper():
                add(word, 3)
            if len(key) >= 5 and key.isalpha():
                fallback[key] += 1 + int(line.endswith("?"))
            if i and words[i-1].lower() not in STOP and len(words[i-1]) >= 3:
                prev = words[i-1]
                if (word.istitle() and (prev.istitle() or prev.lower() in ("dokter", "dr", "coach"))
                        and not prev.isdigit()):
                    add(prev + " " + word, 7)
                if min(len(prev), len(word)) >= 4 and prev.isalpha() and word.isalpha() and prev.lower() != key:
                    pairs[prev.lower() + " " + key] += 1
                    # Preserve an unfamiliar topic named after an explicit cue.
                    if (i >= 2 and words[i-2].lower() in {"tentang", "membahas", "membuat", "kenapa",
                                                          "mengapa", "apakah", "belajar", "about"}
                            and f"{prev} {word}" in line):
                        add(prev + " " + word, 5)
    named_parts = {word for phrase in candidates if " " in phrase for word in phrase.split()}
    for pair, count in pairs.items():
        if count >= 2 and not named_parts.intersection(pair.split()):
            add(pair, 5)
    spoken = set(_key(" ".join(lines)).split())
    for word in recurring:
        if word.casefold() in spoken:
            add(word, 4)
    if not candidates:
        for word, _ in fallback.most_common(2):
            add(word, 1)
    ranked = sorted(candidates.values(), key=lambda item: -item[0])
    return [term for _, term in ranked][:12]


def _labels(terms):
    hashtags, tags = [], []
    parts_of_phrases = {word for term in terms if " " in term for word in _key(term).split()}
    for term in terms:
        parts = WORD.findall(term)
        joined = "".join(p if p.isupper() or len(parts) == 1 else p.capitalize() for p in parts)
        tag = re.sub(r"[^\w]", "", joined)
        if not tag or tag.casefold() == "shorts":
            continue
        tags.append(term)
        if _key(term) not in parts_of_phrases:
            hashtags.append("#" + tag)
    return list(dict.fromkeys(hashtags)), tags


def english(text):
    english = len(re.findall(r"\b(?:you|the|why|how|your|what|with|was|for|this|that|are|would)\b", text, re.I))
    indonesian = len(re.findall(r"\b(?:di|apa|yang|ini|kamu|ada|saya|aku|kalau|gua|gue|kok|kenapa)\b", text, re.I))
    return english >= 2 and english > indonesian


def _prompt(text, kind):
    en = english(text)
    if GAMING.search(text):
        return "What would you do next?" if en else "Kalau kamu yang main, apa langkahmu berikutnya?"
    if kind == "setup":
        return "What did you expect to happen?" if en else "Kamu tadi mengira bakal terjadi apa?"
    if kind == "tip":
        return "Which part would you try first?" if en else "Bagian mana yang mau kamu coba dulu?"
    if re.search(r"\bkopi\b", text, re.I):
        return "How do you take your coffee?" if en else "Kalau kamu, lebih suka kopi seperti apa?"
    if re.search(r"\b(?:sepak bola|gol|liga|liverpool|timnas|manchester united|arsenal)\b", text, re.I):
        return "What decided the match for you?" if en else "Menurutmu, apa yang paling menentukan hasil pertandingan?"
    return "What's your take on this?" if en else "Kamu punya pengalaman serupa?"


def variants(text, project, recurring):
    """Return complementary angles with independently editable upload fields."""
    lines = _sentences(text)
    terms = _topics(lines, project, recurring)
    hashtags, tags = _labels(terms)
    topics = dict(hashtags=hashtags, tags=tags)
    if not lines:
        return [], topics

    choices = []
    joined = " ".join(lines)
    keys = [_key(term) for term in terms[:6]]
    for i, line in enumerate(lines):
        key = _key(line)
        words = key.split()
        subject = any(f" {term} " in f" {key} " for term in keys)
        if len(set(words)) < (2 if subject else 3) or len(set(words)) < len(words)*.6 or story.HANGING.search(line.casefold()):
            continue
        if not any(w not in STOP and not w.isdigit() for w in words):
            continue
        score = 4*subject + 2*(18 <= len(line) <= 76) - 3*(len(line) > 100) - 3*bool(story.DEPENDENT.match(line.casefold()))
        turn = TURN.search(line)
        setup = line[:turn.start()].rstrip(" ,.-") if turn else ""
        if len(set(_key(setup).split())) >= 4:
            choices.append((score + 6, i, "setup", setup + "…"))
        elif i+1 < len(lines) and humor_hooks.TWIST.match(lines[i+1]) and not line.endswith("?"):
            choices.append((score + 4, i, "setup", line.rstrip(".!") + "…"))
        if line.endswith("?") or (story.QUESTION.match(line.casefold()) and not line.lower().startswith("how to ")):
            choices.append((score + 5, i, "question", line.rstrip(".!?") + "?"))
        elif re.search(r"\b(?:tips|cara|langkah|solusi|kuncinya|trik|tutorial|how to)\b", line, re.I):
            choices.append((score + 3, i, "tip", line))
        else:
            choices.append((score + int(line.endswith("!")), i, "quote", line))

    result, seen = [], set()
    for _, index, kind, hook in sorted(choices, key=lambda c: -c[0]):
        if kind in seen:
            continue
        # Do not give away the twist through the title prefix, prompt or metadata.
        source, available = joined, terms
        if kind == "setup":
            source = " ".join([*lines[:index], hook])
            before = f" {_key(source)} "
            available = [term for term in terms if f" {_key(term)} " in before]
        title = _short(hook[0].upper() + hook[1:], 100)
        game = next((term for term in available if GAMING.fullmatch(term) or term.startswith("GTA ")), "")
        if game and not GAMING.search(title) and len(title) + len(game) <= 72:
            title = f"{game} · {title}"
        if any(_key(v["title"]) == _key(title) for v in result):
            continue
        seen.add(kind)
        title_key = f" {_key(title)} "
        ordered = sorted(available, key=lambda term: f" {_key(term)} " not in title_key)
        labels, keywords = _labels(ordered)
        if kind == "setup":
            context = hook
            if index and not TURN.search(lines[index-1]):
                context = lines[index-1] + " " + hook
        elif len(joined) <= 80:
            context = joined
        else:
            context = " ".join(lines[index:index+2] if index+1 < len(lines) else lines[index-1:])
            if kind == "question" and index+1 < len(lines) and not story.DEPENDENT.match(lines[index+1].casefold()):
                context = lines[index+1]
        context = context[0].upper() + context[1:]
        description = _short(context, 230)
        prompt = "" if "?" in description or "?" in title else _prompt(source, kind)
        result.append(dict(kind=kind, title=title, description=description, prompt=prompt,
                           hashtags=" ".join(["#Shorts", *labels[:3]]), tags=", ".join(keywords[:8])))
        if len(result) == 3:
            break
    return result, topics
