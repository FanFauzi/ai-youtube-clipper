"""Replay simulated spelling corrections and score later, disjoint audio on CPU."""

import json
from pathlib import Path

import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from benchmark_natural_dialogue import RATE, timed
from adaptive_vocabulary import hints, learn, words
from database_models import Base, Project
from dialogue_asr import load_model, suggest
from dialogue_review import Correction


# Exploratory cases selected by hand. One vocabulary per recording.
CASES = [
    ("natural_id3", "jv", "referral", (16.8, 19.7), (21.9, 23.6)),
    ("gap_sparse_4", "su", "sereh", (5, 8), (17, 20)),
    ("gap_sparse_9", "jv", "batire", (9.2, 11.1), (20.8, 23.6)),
]


def replay(model, db, case, reverse):
    source, profile, term, first, later = case
    path = Path(source + ".npy")
    audio = np.load(path, allow_pickle=False)
    project = Project(title=source, video_path=str(path))
    db.add(project)
    db.flush()

    def decode(interval, terms=""):
        start, end = interval
        clip = audio[round(start * RATE):round(end * RATE)]
        return suggest(clip, profile, lambda: model, terms=terms)

    draft, _ = decode(first)
    change = Correction(start=first[0], end=first[1], profile=profile, revision="0" * 64,
                        draft=draft, text=term, learn_terms=[term])
    learn(db, project, change, "")
    db.commit()
    learned = hints(db, project, profile)
    if learned != term:
        raise ValueError(f"Check first draft and correction for {source}")
    result = dict(source=source, term=term)
    for mode in (("adaptive", "plain") if reverse else ("plain", "adaptive")):
        terms = learned if mode == "adaptive" else ""
        (text, reason), timing = timed(lambda: decode(later, terms))
        result[mode] = dict(hit=term in words(text), reason=reason, cpu=timing["cpu"])
    return result


if __name__ == "__main__":
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    model = load_model()
    with Session(engine) as db:
        for i, case in enumerate(CASES):
            print(json.dumps(replay(model, db, case, i % 2)), flush=True)
