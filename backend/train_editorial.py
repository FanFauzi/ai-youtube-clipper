"""Train a local L2-regularized pairwise logistic ranker from reviewed alternatives."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
import time

import editorial_rank as rank
import highlights


def pairs_from(dataset, review):
    with review.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    indexed = {r["id"]: r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError("ID CSV ganda")
    groups = defaultdict(dict)
    verified = 0
    with dataset.open(encoding="utf-8-sig") as stream:
        for line in stream:
            item = json.loads(line)
            meta, target = item["meta"], item["target"]
            text = item["input"]["transkrip_asr"]
            row = indexed.pop(meta["id"], None)
            if not row or not isinstance(text, str) or not text.strip():
                raise ValueError("ID tidak cocok atau teks kosong")
            a, b = meta["mulai_detik"], meta["akhir_detik"]
            if not (0 <= a < b and b-a == meta["durasi_detik"] and 60 <= b-a <= 120):
                raise ValueError("Periksa durasi dan batas klip")
            scores = [target[k] for k in ("skor_hook", "skor_nilai", "skor_konteks")]
            proposed = target["label_usulan"]
            if (any(type(s) is not int or not 0 <= s <= 2 for s in scores)
                    or type(proposed) is not int or proposed != int(min(scores) == 2)):
                raise ValueError("Skor dan label usulan tidak sesuai")
            for key in ("video_id", "pasangan", "mulai_detik", "akhir_detik", "durasi_detik"):
                if not row[key] or str(meta[key]) != row[key]:
                    raise ValueError("Metadata CSV dan JSONL berbeda")
            for key in ("skor_hook", "skor_nilai", "skor_konteks", "label_usulan"):
                if str(target[key]) != row[key]:
                    raise ValueError("Skor CSV dan JSONL berbeda")
            label = item["label_manusia"]
            if label is None:
                label = proposed
            elif type(label) is not int or label not in (0, 1) or item["waktu_presisi_terverifikasi"] is not True:
                raise ValueError("Label manusia perlu waktu yang sudah diverifikasi")
            else:
                verified += 1
            pair = groups[meta["video_id"], meta["pasangan"]]
            if label in pair:
                raise ValueError("Setiap pasangan perlu satu contoh positif dan satu negatif")
            pair[label] = text.strip()
    if indexed or len(groups) < 2 or any(len(p) != 2 or p[0] == p[1] for p in groups.values()):
        raise ValueError("Butuh minimal dua pasangan lengkap dan berbeda")
    return groups, verified


def fit(pairs):
    # Optimize log(1+exp(-w·(preferred - alternative))) with L2 shrinkage.
    differences = [tuple(x-y for x, y in zip(rank.features(p[1]), rank.features(p[0]))) for p in pairs]
    weights = [0.] * len(rank.FEATURES)
    for _ in range(150):
        gradient = [.15*w for w in weights]
        for vector in differences:
            scale = (rank.predict(vector, weights)-1) / len(differences)
            for i, x in enumerate(vector):
                gradient[i] += scale*x
        weights = [w-.5*g for w, g in zip(weights, gradient)]
    return weights


def baseline(text):
    words = highlights.WORD.findall(text.casefold())
    # Hold coverage and duration constant for the existing dialogue score.
    return highlights._dialogue(text, words, set(words), 60, 1)["score"]


def evaluate(groups):
    videos = {key[0] for key in groups}
    by_video = len(videos) > 1
    results = {"baseline": [0, 0, 0], "model": [0, 0, 0]}
    folds = videos if by_video else groups.keys()
    for fold in folds:
        def held(key):
            return (key[0] if by_video else key) == fold
        weights = fit([p for k, p in groups.items() if not held(k)])
        for key, pair in groups.items():
            if held(key):
                for method, score in (("baseline", baseline), ("model", lambda t: rank.predict(rank.features(t), weights))):
                    margin = score(pair[1]) - score(pair[0])
                    results[method][0 if margin > 0 else 1 if margin == 0 else 2] += 1
    return dict(split="video" if by_video else "pair", wins_ties_losses=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    start = time.process_time()
    groups, verified = pairs_from(args.dataset, args.review)
    results = evaluate(groups)
    weights = fit(list(groups.values()))
    data = dict(version=rank.VERSION, features=rank.FEATURES, weights=weights, pairs=len(groups),
                videos=len({key[0] for key in groups}), verified=verified)
    rank.MODEL.parent.mkdir(exist_ok=True)
    temp = rank.MODEL.with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    temp.replace(rank.MODEL)
    print(json.dumps(dict(**results, **data, cpu_seconds=round(time.process_time()-start, 4))))


if __name__ == "__main__":
    main()
