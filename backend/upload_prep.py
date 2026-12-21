"""Local, editable upload copy derived only from the selected export."""
from collections import Counter
from html import unescape
from pathlib import Path
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

import description_model
import upload_copy


class UploadDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(max_length=100, pattern=r"^[^<>\r\n]*$")
    description: str = Field(max_length=5000, pattern=r"^[^<>]*$")
    hashtags: str = Field(max_length=300, pattern=r"^(#[\w]+( +#[\w]+)*)?$")
    tags: str = Field(max_length=500, pattern=r"^[^<>\r\n]*$")
    headline: str = Field(max_length=58, pattern=r"^[^\r\n]*$")
    position: Literal["top", "middle", "bottom"] = "top"
    frame: float = Field(default=0.2, ge=0, le=1, allow_inf_nan=False)
    visibility: Literal["", "Pribadi", "Tidak publik", "Publik"] = ""
    audience: Literal["", "Untuk anak-anak", "Bukan untuk anak-anak"] = ""

    @model_validator(mode="after")
    def description_length(self):
        if len("\n\n".join(filter(None, [self.description, self.hashtags]))) > 5000:
            raise ValueError("Deskripsi beserta hashtag melebihi 5.000 karakter.")
        return self


def _short(text, limit):
    if len(text) <= limit:
        return text
    return (text[:limit - 1].rsplit(" ", 1)[0].strip() or text[:limit - 1]) + "…"


def _excerpt(srt):
    # Simultaneous cues repeat active lines when a second speaker enters/leaves.
    previous, last_end, lines = set(), None, []
    for block in re.split(r"\n\s*\n", srt.strip()):
        cue = block.splitlines()
        if len(cue) < 3 or "-->" not in cue[1]:
            continue
        current = [re.sub(r"</?(?:[ibu]|font)\b[^>]*>", "", unescape(line), flags=re.I).strip()
                   for line in cue[2:]]
        start, end = cue[1].split("-->", 1)
        shared = previous if start.strip() == last_end else set()
        lines.extend(line for line in current if line not in shared)
        last_end = end.strip()
        previous = set(current)
    return " ".join(" ".join(lines).split()).replace("<", "").replace(">", "")


def _keywords(text):
    common = set("yang kita kami kamu saya buat dari untuk dengan kalau tapi juga jadi bisa "
                 "sama banget udah tidak enggak nggak akan adalah dalam hanya lebih "
                 "sudah bukan masih semua mereka kenapa gimana sampai karena sekarang "
                 "bagaimana ternyata langsung lihat kayak jangan apakah begitu "
                 "this that what they have with just like your going really "
                 "there their where which when about gonna right think little "
                 "leaving pause actually never would could should after before "
                 "bought quick something these other again shorts here yeah real stop "
                 "well okay than then want know from time make look into will please "
                 "guys bisa tadi buat juga udah lagi mana kaya gitu dong saja pada".split())
    words = re.findall(r"\b[^\W_]{3,32}\b", text)
    counts = Counter(w.lower() for w in words if w.isalpha() and w.lower() not in common)
    # Keep named acronyms even when mentioned once. Prefer recurring, specific terms.
    acronyms = {w.lower(): w for w in words if w.isupper() and len(w) <= 6}
    ranked = sorted(counts, key=lambda w: (w in acronyms, counts[w], len(w)), reverse=True)
    return [acronyms.get(w, w) for w in ranked
            if w in acronyms or (counts[w] >= 2 and len(w) >= 4)][:5]


def suggest_titles(text, project):
    tags = _keywords(text)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    hooks = [s for s in sentences if len(set(s.lower().split())) >= 4]
    hooks.sort(key=lambda s: (len(s) > 95, not any(tag.lower() in s.lower() for tag in tags),
                              not s.endswith(("?", "!")), len(s) < 24))
    titles = list(dict.fromkeys(_short(s, 100) for s in [*hooks[:3], project]))
    return titles, tags, sentences


def prepare(project_title: str, srt: Path, saved: dict | None, *, source=None, clip_id=None):
    text = _excerpt(srt.read_text(encoding="utf-8")) if srt.is_file() else ""
    project = " ".join(project_title.split()).replace("<", "").replace(">", "") or "Klip pilihan"
    variants, topics = upload_copy.variants(text, project, _keywords(text))
    if variants:
        suggestion = description_model.suggest(text, variants[0], source, clip_id)
        if suggestion:
            variants.insert(0, suggestion)
    titles = list(dict.fromkeys([v["title"] for v in variants] + [_short(project, 100)]))
    if saved is not None:
        draft = UploadDraft.model_validate(saved)
    elif variants:
        best = variants[0]
        draft = UploadDraft(title=best["title"], description="\n\n".join(filter(None, [
            best["description"], best["prompt"]])), hashtags=best["hashtags"], tags=best["tags"],
            headline=_short(best["title"], 44))
    else:
        draft = UploadDraft(title=titles[0], description=_short(f"Cuplikan dari {project}.", 240),
                            hashtags="#Shorts", tags="", headline=_short(titles[0], 44))
    return dict(draft=draft, suggestions=titles, variants=variants, topics=topics,
                has_subtitles=bool(text), saved=saved is not None)
