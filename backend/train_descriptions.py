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


def stamp(value):
    if not re.fullmatch(r"\d\d:[0-5]\d:[0-5]\d", value):
        raise ValueError("Waktu klip harus dalam format HH:MM:SS")
    h, m, s = map(int, value.split(":"))
    return h*3600 + m*60 + s


def records(path):
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def indexed(rows, *, legacy=False):
    result = {}
    for row in rows:
        meta = row["meta"] if legacy else row
        key = meta["video_id"], meta["id"]
        if key in result:
            raise ValueError("ID klip ganda dalam satu video")
        result[key] = row
    return result


def captions_for(directory, video):
    path = directory / f"{video}.source.json"
    if path.is_file():
        source = json.loads(path.read_text(encoding="utf-8"))
        if source.get("language") != "id":
            raise ValueError("Gunakan takarir Indonesia")
        return source.get("sentences") or source["segments"]
    import quick_clips
    return quick_clips.read_srt((directory / f"{video}.srt").read_text(encoding="utf-8-sig"))


def read_examples(directory, captions=None):
    v2 = captions is not None
    name = "deskripsi-klip-v2" if v2 else "deskripsi-klip"
    with (directory / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        csv_by_id = indexed(csv.DictReader(stream))
    inputs = indexed(records(directory / ("latih-deskripsi.jsonl" if v2 else "dataset-klip.jsonl")),
                     legacy=not v2)
    examples, sources, intervals = [], {}, set()
    for row in records(directory / (name + ".jsonl")):
        video = row["video_id"]
        key = video, row["id"]
        other = csv_by_id.pop(key, None)
        if not other or row != {k: v.replace("\r\n", "\n") for k, v in other.items()}:
            raise ValueError("CSV dan JSONL berbeda")
        item = inputs.pop(key, None)
        if not item:
            raise ValueError("Input pelatihan tidak tersedia")
        start, end = stamp(row["estimasi_mulai"]), stamp(row["estimasi_akhir"])
        if not 0 <= start < end <= 7200 or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            raise ValueError("Sumber klip tidak valid")
        if (video, start, end) in intervals:
            raise ValueError("Rentang pelatihan ganda")
        intervals.add((video, start, end))
        parts = [row[k] for k in ("hook_deskripsi", "isi", "ajakan", "hashtag")]
        caption = "\n\n".join(filter(None, parts))
        if (not all(v.strip() for v in (parts[0], parts[1], parts[3])) or parts[2] != parts[2].strip()
                or caption != row["deskripsi_siap_salin"] or len(caption) > 5000 or re.search("[<>]", caption)
                or len(parts[-1]) > 300 or not re.fullmatch(r"#\w+(?: +#\w+)*", parts[-1])):
            raise ValueError("Format deskripsi tidak valid")
        extra = {}
        if v2:
            topic, summary = item["input"]["topik"], item["input"]["ringkasan_sumber"]
            if (not topic.strip() or not summary.strip() or topic != row["topik"]
                    or summary != row["ringkasan_sumber"] or item["target"] != caption
                    or int(row["durasi_detik"]) != end-start):
                raise ValueError("Topik, ringkasan, target atau durasi v2 berbeda")
            if video not in sources:
                sources[video] = captions_for(captions, video)
            text = " ".join(s["text"] for s in sources[video] if start <= s["start"] < end)
            if len(dm.words(text)) < 45 or not dm.terms(text) & dm.terms(topic+" "+summary):
                raise ValueError(f"Periksa takarir dan rentang klip {key}")
            extra = dict(topic=topic, summary=summary)
        else:
            meta = item["meta"]
            if (start, end) != (meta["mulai_detik"], meta["akhir_detik"]):
                raise ValueError("Waktu deskripsi dan transkrip berbeda")
            text = item["input"]["transkrip_asr"]
        if not dm.bigrams(text):
            raise ValueError("Transkrip kosong")
        examples.append(dict(video=video, start=start*1000, end=end*1000, text=text,
                             hook=parts[0], body=parts[1], prompt=parts[2], hashtags=parts[3], **extra))
    if csv_by_id or (v2 and inputs) or len(examples) < 2:
        raise ValueError("Diperlukan setidaknya dua contoh yang cocok tanpa sisa data deskripsi")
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
        guide = example.get("topic" if role == "hook" else "summary", "")
        rows = [(relevance(line, example[role]) + .5*relevance(line, guide), features)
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
    return dict(version=2 if "summary" in examples[0] else 1, features=list(dm.FEATURES), hook=fit_role(examples, "hook"),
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


def held_out(examples):
    """One fold per whole video. Neither the transcript nor its reference is in the fold model."""
    videos = sorted({e["video"] for e in examples})
    if len(videos) < 2:
        raise ValueError("Uji lintas video memerlukan minimal dua video")
    for video in videos:
        model = fit([e for e in examples if e["video"] != video])
        model["references"] = []
        for e in examples:
            if e["video"] == video:
                yield e, model


def comparison(examples, previous):
    import upload_prep

    known = {e["video"] for e in previous}
    baseline = fit(previous)
    baseline["references"] = []
    for e, fold in held_out(examples):
        text = e["text"]
        variants, _ = upload_copy.variants(text, "", upload_prep._keywords(text))
        actual = dm.terms(e["hook"]+" "+e["body"])

        def predict(model):
            if not variants:
                return "", 0., "Tidak tersedia"
            variant = dm.suggest_with(model, text, variants[0]) or variants[0]
            predicted = dm.terms(variant["description"])
            score = 2*len(predicted & actual)/max(1, len(predicted)+len(actual))
            caption = "\n\n".join(filter(None, [variant["description"], variant["prompt"], variant["hashtags"]]))
            return caption, score, "Model" if variant["kind"] == "learned" else "Standar"

        new, score, method = predict(fold)
        old, old_score, _ = predict(baseline) if e["video"] not in known else ("", None, "")
        target = "\n\n".join(filter(None, [e["hook"], e["body"], e["prompt"], e["hashtags"]]))
        yield dict(video=e["video"], mulai=e["start"]/1000, akhir=e["end"]/1000,
                   tautan=f"https://youtu.be/{e['video']}?t={e['start']//1000}", topik=e["topic"],
                   acuan=target, hasil_v1=old, hasil_v2=new, metode_v2=method, f1_v1=old_score, f1_v2=score,
                   pilihan_pengguna="", catatan="")


def write_review(examples, previous, path):
    rows = list(comparison(examples, previous))
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "'"+v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                             for k, v in row.items()})
    paired = [r for r in rows if r["f1_v1"] is not None]
    if paired:
        print(f"{len(paired)} klip di luar data v1. F1 kosakata pembuka dan isi "
              f"{mean(r['f1_v1'] for r in paired):.3f} -> {mean(r['f1_v2'] for r in paired):.3f}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Folder contoh deskripsi")
    parser.add_argument("--captions", type=Path, help="Latih v2 dengan folder takarir Indonesia per ID video")
    parser.add_argument("--review", type=Path, help="Ekspor perbandingan v2 dengan data v1 ke CSV baru")
    args = parser.parse_args()
    if args.review and not args.captions:
        parser.error("--review memerlukan --captions")
    examples = read_examples(args.directory, args.captions)
    model = build_model(examples)
    if args.review:
        write_review(examples, read_examples(args.directory), args.review)
    dm.MODEL.parent.mkdir(exist_ok=True)
    temp = dm.MODEL.with_suffix(".tmp")
    temp.write_text(json.dumps(model, ensure_ascii=False), encoding="utf-8")
    temp.replace(dm.MODEL)
    print(f"{len(examples)} deskripsi unik, {len({e['video'] for e in examples})} video. Model tersimpan di {dm.MODEL.name}.")


if __name__ == "__main__":
    main()
