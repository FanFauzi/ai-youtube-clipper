"""Find a setup before a possible joke. Work only on existing caption boundaries."""
from bisect import bisect_left, bisect_right
from functools import lru_cache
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
EXPECTATION = re.compile(r"\b(?:kirain|kukira|pikir|pikirnya|ngira|harusnya|seharusnya|pasti|harapannya|"
                         r"rencananya|biasanya|katanya|mestinya|i thought|supposed to)\b", re.I)
REVERSAL = re.compile(r"\b(?:ternyata|padahal|malah|bukannya|justru|salah sangka|rupanya|"
                      r"eh bukan|ujung[- ]ujungnya|instead|turns out)\b", re.I)
GENERIC = FILLER | set("kalau kalo emang memang banget bangetnya cuman cuma karena menurut paling "
                       "semua banyak sedikit punya padahal ternyata justru malah harus baru lebih "
                       "sekarang bukan tidak pasti gituin pertama kali misalnya".split())


def subjects(words):
    return {w for w in words if len(w) >= 4 and w.isalpha() and w not in GENERIC}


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


def context_starts(groups, starts, topic, setup, payoff_end, earliest, span):
    """Extend a lead only while nearby captions keep referring to the same subjects."""
    i = bisect_left(starts, setup)
    anchor = set()
    if span == 60000:
        for n in range(i, bisect_left(starts, payoff_end)):
            anchor.update(topic(n))
    linked_at = setup
    limit = 50 if span == 60000 else 6
    for j in range(i-1, max(-1, i-limit-1), -1):
        t = starts[j]
        if (t < earliest or starts[j+1] - groups[j]["end"] > 1200
                or story.RESET.match(groups[j+1]["lines"][0].casefold())):
            break
        line = groups[j]["lines"][0]
        if span == 60000 and topic(j) & anchor and linked_at - t <= 12000:
            linked_at = t
            for n in range(j, min(j+3, i)):
                anchor.update(topic(n))
        if t >= setup - 5000:
            if LAUGH.search(line):
                break
            if opening(line, False):
                yield t
            continue
        if span != 60000 or linked_at - t > 12000:
            break
        # Start at a question or a plausible sentence boundary, never at a reaction.
        if linked_at - t > 5000 or not topic(j) or LAUGH.search(line):
            continue
        boundary = (not j or groups[j-1]["lines"][-1].endswith((".", "?", "!"))
                    or t-groups[j-1]["end"] >= 350)
        intro = opening(line, boundary)
        if intro and (boundary or intro[1]) and intro[0] >= 10:
            yield t


def fixed_positions(groups, windows, boundaries, span):
    """Move back along related dialogue, never past a chapter, gap or topic reset."""
    starts = [g["start"] for g in groups]
    resets = [t for t, g in zip(starts, groups) if story.RESET.match(g["lines"][0].casefold())]
    endings = [g["end"] for g in groups if span == 60000
               and g["lines"][-1].endswith((".", "!", "?", "]", ")"))
               and not story.HANGING.search(g["lines"][-1].casefold())]

    @lru_cache(maxsize=256)
    def topic(index):
        return subjects(highlights.WORD.findall(" ".join(groups[index]["lines"]).casefold()))

    for weight, setup, payoff_end, potential, matches, hook in windows:
        chapter = bisect_right(boundaries, setup)
        latest = min(setup, boundaries[chapter] - span)
        earliest = max(boundaries[chapter - 1], payoff_end - span)
        if latest < earliest:
            continue
        choices = [latest]
        if latest == setup:
            choices.extend(context_starts(groups, starts, topic, setup, payoff_end, earliest, span))
        if span == 60000:
            # A little silence before the opening can align the other edge with a
            # complete cue. Never move back into the previous speaker's caption.
            for t in tuple(choices):
                first = bisect_left(starts, t)
                last = bisect_left(starts, t + span) - 1
                if last < 0 or first == len(starts) or starts[first] != t:
                    continue
                aligned = starts[last] - span
                previous_end = groups[first - 1]["end"] if first else 0
                if max(t - 450, previous_end, earliest) <= aligned < t:
                    choices.append(aligned)

        def penalty(start):
            end = start + span
            last = groups[bisect_left(starts, end) - 1]
            cost = min(12, (setup - start) / 1000)
            if span == 60000:
                # Prefer leaving a few seconds for the response over a second story.
                cost += max(0, end - payoff_end - 5000) / 1100
                if end - last["end"] > 3000:
                    cost += 10
                # Reward completed sentences, not every line wrap. Cutting the
                # final syllable is riskier than leaving a short tail after it.
                pos = bisect_right(endings, end)
                if last["end"] <= end and pos and endings[pos-1] == last["end"] and end - last["end"] <= 1200:
                    cost -= 24
                elif pos and end - endings[pos-1] <= 250:
                    cost -= 18
                elif pos < len(endings) and endings[pos] - end <= 250:
                    cost -= 12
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


def contrast_windows(groups, cuts, left, right, target, targets, require_topic):
    """Secondary suggestions when no strong joke survives. Never infer laughter."""
    lines = [" ".join(g["lines"]) for g in groups]
    keywords = set().union(*targets)
    for j, line in enumerate(lines):
        turn = REVERSAL.search(line)
        at = groups[j]["start"]
        if not turn or at < left*1000 or groups[j]["end"] > right*1000 or LAUGH.search(line):
            continue
        # Automatic captions often isolate the reversal from the rest of the reply.
        k = j
        while (k+1 < len(groups) and k < j+2 and not lines[k].endswith((".", "?", "!"))
               and groups[k+1]["start"] - groups[k]["end"] <= 600
               and groups[k+1]["end"] - at <= 8500
               and groups[k+1]["end"] <= cuts[bisect_right(cuts, at/1000)]*1000
               and not story.RESET.match(lines[k+1].casefold()) and not LAUGH.search(lines[k+1])):
            k += 1
        reply = " ".join(lines[j:k+1])
        end = groups[k]["end"]
        if reply.endswith("?") or story.HANGING.search(reply.casefold()):
            continue
        answer = subjects(highlights.WORD.findall(reply[turn.end():].casefold()))
        if not answer:
            continue
        best = None
        for i in range(j-1, max(-1, j-13), -1):
            start = groups[i]["start"]
            if (start < left*1000 or at-start > 22000 or end-start > target*1000
                    or end > cuts[bisect_right(cuts, start/1000)]*1000
                    or groups[i+1]["start"]-groups[i]["end"] > 1500
                    or story.RESET.match(lines[i+1].casefold()) or LAUGH.search(lines[i])):
                break
            if at-start < 2000 or end-start < 5000:
                continue
            first = lines[i]
            boundary = (not i or start-groups[i-1]["end"] >= 350
                        or lines[i-1].endswith((".", "!", "?")))
            intro = opening(first, boundary)
            if not intro or intro[0] < 5:
                continue
            setup = " ".join(lines[i:j])
            words = set(highlights.WORD.findall(setup.casefold()))
            shared = subjects(words) & answer
            expected = bool(EXPECTATION.search(setup))
            question = intro[1] or bool(re.search(r"\b(?:kok|kenapa|gimana|mengapa)\b", first, re.I))
            if not (expected or (shared and (question or boundary))):
                continue
            if len(setup) + len(reply) > 3000 or sum(g["end"] - g["start"] for g in groups[i:k+1]) < (end-start)/2:
                continue
            matches = keywords & (words | set(highlights.WORD.findall(reply.casefold())))
            if require_topic and not matches:
                continue
            factors = {"Pembuka": min(20, intro[0]), "Perubahan arah": 12,
                       "Ekspektasi": 12 if expected else 0, "Kaitan topik": 10 if shared else 0,
                       "Konteks": max(0, 12 - round(abs(at-start-9000)/1000)),
                       "Topik tambahan": 4 if matches else 0}
            score = sum(factors.values())
            if score >= 39 and (not best or score > best[0]):
                best = (score, start, end, dict(score=score, factors=factors), sorted(matches),
                        dict(opening=first, reaction=reply, at=at/1000, payoff_end=end/1000,
                             laughter=False, inferred=True))
        if best:
            yield best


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
