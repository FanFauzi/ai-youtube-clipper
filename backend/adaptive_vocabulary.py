"""Select a few confirmed spellings as Whisper hints. Never rewrite ASR output."""

from pathlib import Path
import re
import unicodedata

from sqlalchemy import delete, or_, select

from database_models import LearnedTerm, Project

LIMIT = 6
WORD = re.compile(r"[^\W_]+(?:['-][^\W_]+)*")


def words(text):
    """Keep short lexical items, skipping contact details, links and numeric IDs."""
    result = {}
    text = unicodedata.normalize("NFKC", text).replace("’", "'")
    for item in text.split():
        if any(x in item for x in ("@", "/", "_", "://")) or re.search(r"\w\.\w", item):
            continue
        for word in WORD.findall(item):
            if 3 <= len(word) <= 24 and sum(c.isalpha() for c in word) >= 2:
                result.setdefault(word.casefold(), word)
    return result


def changes(before, after):
    """An unchanged word, even if moved, punctuated or capitalized, earns no vote."""
    old = words(before)
    return {k: v for k, v in words(after).items() if k not in old}


def learn(db, project, change, previous):
    """Reconcile a corrected interval in the transaction that activates its transcript."""
    video_version = str(Path(project.video_path).stat().st_mtime_ns)
    source = dict(project_id=project.id, video_version=video_version,
                  start_ms=round(change.start * 1000), end_ms=round(change.end * 1000))
    existing = list(db.scalars(select(LearnedTerm).filter_by(**source)))
    final = words(change.text)
    # A subsequent correction can withdraw an earlier spelling, never double-count it.
    for row in existing:
        if row.key not in final:
            db.delete(row)
    if not project.dictionary_enabled or change.learn == "off":
        return
    before = change.draft or previous
    available = changes(before, change.text)
    selected = {s.casefold() for s in change.learn_terms} if change.learn_terms is not None else None
    # Sharing or entering a whole line from scratch requires explicit word choices.
    if selected is None and (change.learn == "shared" or not before.strip() or len(available) > LIMIT):
        return
    already = {r.key: r for r in existing}
    for key, spelling in available.items():
        if selected is not None and key not in selected:
            continue
        if key in already:
            if selected is not None:
                row = already[key]
                row.profile = change.profile
                row.shared = change.learn == "shared"
                row.spelling = spelling
            continue
        db.add(LearnedTerm(**source, key=key, spelling=spelling, profile=change.profile,
                           shared=change.learn == "shared"))


def entries(db, project_id, profile=None):
    """Group independent observations. Prefer project-specific spelling and recent examples."""
    query = select(LearnedTerm).join(Project).where(or_(
        LearnedTerm.project_id == project_id, LearnedTerm.shared & Project.dictionary_enabled,
    ))
    if profile:
        query = query.where(LearnedTerm.profile == profile)
    rows = db.scalars(query.order_by(LearnedTerm.saved_at.desc(), LearnedTerm.key))
    grouped = {}
    for row in rows:
        own = row.project_id == project_id
        key = (row.key, row.profile, own)
        item = grouped.setdefault(key, dict(key=row.key, spelling=row.spelling, profile=row.profile,
                                            local=own, shared=False, count=0))
        item["count"] += 1
        item["shared"] |= row.shared
    return sorted(grouped.values(), key=lambda x: (not x["local"], -x["count"]))


def choose(entries, manual=""):
    """Manual terms take priority. Never send a whole transcript or a correction rule."""
    chosen = {}
    for term in manual.split(","):
        if term.strip():
            chosen.setdefault(term.strip().casefold(), term.strip())
    for item in entries:
        if len(chosen) >= LIMIT:
            break
        chosen.setdefault(item["key"], item["spelling"])
    return ", ".join(chosen.values())


def hints(db, project, profile=None, manual=""):
    items = entries(db, project.id, profile) if project.dictionary_enabled else []
    return choose(items, manual)


def forget(db, project_id, profile=None, key=None):
    query = delete(LearnedTerm).where(LearnedTerm.project_id == project_id)
    if profile is not None:
        query = query.where(LearnedTerm.profile == profile, LearnedTerm.key == key)
    return db.execute(query).rowcount
