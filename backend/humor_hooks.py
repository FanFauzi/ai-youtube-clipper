"""Find a setup before a possible joke. Work only on existing caption boundaries."""
from bisect import bisect_left, bisect_right
import re

import highlights
import story


TOPICS = {"humor", "komedi", "lucu", "lawak", "kocak", "ngakak", "ketawa", "tertawa", "jokes"}
LAUGH = re.compile(r"[\[(]\s*(?:tertawa|tawa|ketawa|laughs?|laughter|laughing)\b[^\])]{0,30}[\])]"
                   r"|\b(?:(?:ha){2,}h?|(?:wk){2,}w?|ngakak|wkwk)\b", re.I)
TWIST = re.compile(r"\b(?:ternyata|malah|padahal|kirain|bukannya|justru|eh ternyata|"
                   r"bercanda|salah sangka|jebule|instead|turns out|kidding)\b", re.I)
FILLER = set("iya ya oh oke ok eh e heeh hah nah waduh wah aduh ah terus tapi jadi loh lho lah kan sih "
             "apa itu ini tuh deh yang juga sudah udah belum enggak gak nggak benar betul gitu begitu "
             "dia kita kamu saya aku lu lo gua gue kok dong mas pak bu dan ke di ya atau ada "
             "tertawa kayak kayaknya tahu jadi terus sama orang bisa langsung lagi tadi juga masih "
             "mungkin waktu bilang mana boleh terima kasih siapa pernah kenapa berapa enggak".split())
QUESTION = re.compile(r"\b(?:kenapa|mengapa|siapa(?! tahu)|gimana|bagaimana|apakah|berapa|pernah|kapan|"
                      r"why|what|how|when)\b", re.I)


def first_sentence(line):
    # Preserve decimal numbers, stop at the first completed utterance.
    match = re.search(r"[?!]|(?<!\d)\.|\.(?!\d)", line)
    return line[:match.end()] if match else line


def opening(line, boundary):
    """Judge the first utterance, not a question buried later in the clip."""
    first = first_sentence(line)
    words = highlights.WORD.findall(first.casefold())[:12]
    content = set(words) - FILLER
    if (not content or len(words) < 3 or len(set(words)) < len(words) / 2
            or story.DEPENDENT.match(line.casefold()) or "[" in first or "]" in first
            or any(len(w) == 1 and w.isalpha() for w in words[:4])):
        return None
    question = "?" in first[:95] or QUESTION.search(" ".join(words[:6]))
    points = min(12, 5 * len(content)) + (8 if question else 0) + (6 if boundary else 0)
    if len(words) <= 9 and first.endswith(("?", ".", "!")):
        points += 4
    if len(words) > 9 or sum(w.isdigit() for w in words) > 1 or words[0] == words[1]:
        points -= 5
    if words[0] in {"iya", "oh", "oke", "eh", "hah", "wah", "heeh", "aduh"}:
        points -= 6
    if not question and not (words[0] in {"kalau", "jika"} or story.OPENING.search(first.casefold())):
        points -= 4
    return points, bool(question), content


def cut_penalty(group, end):
    """Prefer a complete ending or a cut very close to a caption boundary."""
    if end >= group["end"]:
        return 0
    distance = min(end - group["start"], group["end"] - end)
    # A deep cut costs about as much as the opening bonus. Keep exact boundaries preferable.
    return 8 + min(18, distance / 30)


def fixed_positions(groups, windows, boundaries, span):
    """Compare nearby cue starts without trimming the setup or the reaction."""
    starts = [g["start"] for g in groups]
    resets = [t for t, g in zip(starts, groups) if story.RESET.match(g["lines"][0].casefold())]
    for weight, setup, payoff_end, potential, matches, hook in windows:
        chapter = bisect_right(boundaries, setup)
        latest = min(setup, boundaries[chapter] - span)
        earliest = max(boundaries[chapter - 1], payoff_end - span)
        if latest < earliest:
            continue
        # A chapter boundary may force a long lead. Never move it even earlier.
        choices = [latest]
        i = bisect_left(starts, setup)
        for j in range(i - 1, max(-1, i - 7), -1):
            t = starts[j]
            if (t < max(earliest, setup - 5000) or starts[j+1] - groups[j]["end"] > 1200
                    or story.RESET.match(groups[j+1]["lines"][0].casefold())):
                break
            line = groups[j]["lines"][0]
            if LAUGH.search(line):
                break
            if t < latest and opening(line, False):
                choices.append(t)

        def penalty(start):
            end = start + span
            last = groups[bisect_left(starts, end) - 1]
            cost = min(12, (setup - start) / 1000)
            if last["end"] > end:
                cost += cut_penalty(last, end)
            elif story.HANGING.search(last["lines"][-1].casefold()):
                cost += 5
            if bisect_left(resets, end) > bisect_left(resets, payoff_end):
                cost += 12
            return cost

        start = min(choices, key=penalty)
        end = start + span
        changed = bisect_left(resets, end) > bisect_left(resets, payoff_end)
        yield (weight - penalty(start), start, end, potential, matches,
               dict(hook, setup_at=setup / 1000, payoff_end=payoff_end / 1000, topic_change=changed))


def windows(groups, cuts, left, right, target, targets, require_topic):
    """Anchor at a reaction, then look back for a setup within the same exchange."""
    lines = [" ".join(g["lines"]) for g in groups]
    tokens = [highlights.WORD.findall(line.casefold()) for line in lines]
    laughs = [bool(LAUGH.search(line)) for line in lines]
    openings = {}
    keywords = set().union(*targets)
    matches = [keywords.intersection(row) for row in tokens]
    for j, reaction in enumerate(groups):
        end = reaction["end"]
        if end > right * 1000 or reaction["start"] < left * 1000:
            continue
        if not laughs[j] and not TWIST.search(lines[j]):
            continue
        # A reaction followed by an unrelated new question is a poor ending.
        if story.RESET.match(lines[j].casefold()) or lines[j].endswith("?"):
            continue
        start_limit = max(left * 1000, end - target * 1000)
        # Preserve a retort that ends just before the caption marking laughter.
        starts_with_laugh = bool(LAUGH.match(lines[j]))
        reaction_text = " ".join(lines[j-1:j+1]) if starts_with_laugh and j else lines[j]
        spoken = end - reaction["start"]
        size = len(lines[j])
        topics = matches[j].copy()
        seen = set(tokens[j])
        twist = bool(TWIST.search(lines[j]))
        punchline = set(tokens[j]) - FILLER
        prior_laughs = 0
        best = None
        for i in range(j - 1, max(-1, j - 100), -1):
            start = groups[i]["start"]
            size += len(lines[i])
            if (start < start_limit or size > 3000 or groups[i+1]["start"] - groups[i]["end"] > 3200
                    or end > cuts[bisect_right(cuts, start / 1000)] * 1000
                    or story.RESET.match(lines[i+1].casefold())):
                break
            spoken += groups[i]["end"] - start
            topics.update(matches[i])
            seen.update(tokens[i])
            length = end - start
            lead = reaction["start"] - start
            if i not in openings:
                boundary = (not i or groups[i]["start"] - groups[i-1]["end"] >= 350
                            or lines[i-1].endswith((".", "!", "?")))
                openings[i] = opening(lines[i], boundary)
            if (openings[i] and not laughs[i] and lead >= 2000 and length >= 5000
                    and spoken >= .5 * length and len(seen) >= 6 and (topics or not require_topic)):
                points, question, content = openings[i]
                # Without laughter require both a question and an explicit reversal.
                if laughs[j] or question:
                    closed = lines[j].endswith((".", "!", "]", ")"))
                    # Reward a callback to the setup, not a series of unrelated laughs.
                    callback = any(len(w) >= 4 and w in punchline for w in content)
                    # Related follow-up laughter can finish a running joke.
                    # Unrelated earlier reactions usually mean we started too far back.
                    context = 16 - round(max(0, lead - 16000) / 1100) - max(0, 5 - lead // 1000)
                    factors = {
                        "Pertanyaan pembuka" if question else "Pembuka": points,
                        "Konteks": max(0, context - (0 if callback else 5 * prior_laughs)),
                        "Tawa setelah dialog" if laughs[j] else "Perubahan arah": 20 if laughs[j] else 8,
                        "Kaitan dengan pembuka": (7 if prior_laughs else 4) if callback else 0,
                        "Perubahan cerita": 5 if twist and laughs[j] else 0,
                        "Penutup": 10 if closed and not story.HANGING.search(lines[j].casefold()) else 0,
                        "Kepadatan ucapan": round(7 * spoken / length),
                        "Topik tambahan": 0 if not topics else 5,
                    }
                    score = sum(factors.values())
                    if points >= 12 and score >= (73 if laughs[j] else 68) and (not best or score > best[0]):
                        best = (score, start, end, dict(score=score, factors=factors), sorted(topics),
                                dict(opening=groups[i]["lines"][0], reaction=reaction_text if i < j-1 else lines[j],
                                     at=reaction["start"] / 1000, payoff_end=end / 1000, laughter=laughs[j]))
            if j == i + 1 and starts_with_laugh:
                punchline.update(set(tokens[i]) - FILLER)
            twist |= bool(TWIST.search(lines[i]))
            prior_laughs += laughs[i]
            if prior_laughs >= 3:
                break
        if best:
            yield best
