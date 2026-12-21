"""Fit two sentence rankers from paired clip transcripts and editorial descriptions."""
import argparse
import csv
import json
import math
from pathlib import Path
import re
from statistics import mean, median

import description_model as dm
import upload_copy


def read_examples(directory):
    with (directory / "deskripsi-klip.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    csv_by_id = {(row["video_id"], row["id"]): row for row in rows}
    if len(rows) != len(csv_by_id):
        raise ValueError("ID CSV ganda")
    transcripts = {}
    with (directory / "dataset-klip.jsonl").open(encoding="utf-8-sig") as stream:
        for line in stream:
            item = json.loads(line)
            key = item["meta"]["video_id"], item["meta"]["id"]
            if key in transcripts:
                raise ValueError("ID transkrip ganda")
            transcripts[key] = item
    examples = []
    with (directory / "deskripsi-klip.jsonl").open(encoding="utf-8-sig") as stream:
        for line in stream:
            row = json.loads(line)
            other = csv_by_id.pop((row["video_id"], row["id"]), None)
            if not other or row != {k: v.replace("\r\n", "\n") for k, v in other.items()}:
                raise ValueError("CSV dan JSONL berbeda")
            transcript = transcripts.get((row["video_id"], row["id"]))
            if not transcript:
                raise ValueError("Transkrip pasangan tidak tersedia")
            meta = transcript["meta"]
            start, end = meta["mulai_detik"], meta["akhir_detik"]
            if not 0 <= start < end <= 7200 or not re.fullmatch(r"[A-Za-z0-9_-]{11}", row["video_id"]):
                raise ValueError("Sumber klip tidak valid")
            for key, seconds in (("estimasi_mulai", start), ("estimasi_akhir", end)):
                h, m, s = map(int, row[key].split(":"))
                if h*3600+m*60+s != seconds:
                    raise ValueError("Waktu deskripsi dan transkrip berbeda")
            parts = [row[k] for k in ("hook_deskripsi", "isi", "ajakan", "hashtag")]
            caption = "\n\n".join(parts)
            if (not all(v.strip() for v in parts) or caption != row["deskripsi_siap_salin"]
                    or len(caption) > 5000 or "<" in caption or ">" in caption
                    or len(parts[-1]) > 300 or not re.fullmatch(r"#\w+(?: +#\w+)*", parts[-1])):
                raise ValueError("Format deskripsi tidak valid")
            text = transcript["input"]["transkrip_asr"]
            if not dm.bigrams(text):
                raise ValueError("Transkrip kosong")
            examples.append(dict(video=row["video_id"], start=round(start*1000), end=round(end*1000),
                                 text=text, hook=parts[0], body=parts[1], prompt=parts[2], hashtags=parts[3]))
    if csv_by_id or len(examples) < 2:
        raise ValueError("Diperlukan setidaknya dua contoh yang cocok")
    return examples


def relevance(text, target):
    """Weak supervision from content words and consecutive phrase matches."""
    a, b = dm.terms(text), dm.terms(target)
    if not a or not b:
        return 0.
    return 2*len(a & b)/(len(a)+len(b)) + min(.4, .1*len(dm.bigrams(text) & dm.bigrams(target)))


def fit_role(examples, role):
    differences = []
    for example in examples:
        rows = [(relevance(line, example[role]), features)
                for _, line, features in dm.sentences(example["text"])]
        if not rows:
            continue
        high, best = max(rows, key=lambda r: r[0])
        worse = [x for value, x in rows if value < high-.05]
        if worse:
            # One comparison per clip keeps verbose speakers from dominating training.
            differences.append([a-mean(col) for a, col in zip(best, zip(*worse))])
    if not differences:
        raise ValueError("Contoh belum cukup untuk melatih " + role)
    weights = [0.] * len(dm.FEATURES)
    for _ in range(80):
        gradient = [.15*w for w in weights]
        for diff in differences:
            margin = sum(x*w for x, w in zip(diff, weights))
            scale = 1 / ((1 + math.exp(margin))*len(differences))
            for i, x in enumerate(diff):
                gradient[i] -= scale*x
        weights = [w-.5*g for w, g in zip(weights, gradient)]
    return weights


def fit(examples):
    return dict(version=1, features=list(dm.FEATURES), hook=fit_role(examples, "hook"),
                body=fit_role(examples, "body"),
                length=int(median(len(e["body"]) for e in examples)),
                sentences=int(median(len(upload_copy._sentences(e["body"])) for e in examples)),
                tags=int(median(len(e["hashtags"].split()) for e in examples)))


def build_model(examples):
    model = fit(examples)
    model["references"] = [
        dict(video=e["video"], start=e["start"], end=e["end"], bigrams=sorted(dm.bigrams(e["text"])),
             description=e["hook"]+"\n\n"+e["body"], prompt=e["prompt"], hashtags=e["hashtags"])
        for e in examples
    ]
    return model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Folder deskripsi-klip.csv, deskripsi-klip.jsonl dan dataset-klip.jsonl")
    examples = read_examples(parser.parse_args().directory)
    model = build_model(examples)
    dm.MODEL.parent.mkdir(exist_ok=True)
    temp = dm.MODEL.with_suffix(".tmp")
    temp.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
    temp.replace(dm.MODEL)
    print(f"{len(examples)} deskripsi unik, {len({e['video'] for e in examples})} video. Model tersimpan di {dm.MODEL.name}.")


if __name__ == "__main__":
    main()
