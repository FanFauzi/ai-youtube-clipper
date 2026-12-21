"""Local smoke benchmark. Synthetic dialogues test ranking, real fixtures stay on disk."""

import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from highlights import candidates, rank


def dialogue():
    scenes = [
        ["Halo teman semua, gimana kabarnya hari ini?", "Wah, makasih sudah masuk sambil menunggu.",
         "Tapi kita masih menunggu teman yang belum datang.", "Nanti kita lanjut setelah semuanya siap."],
        ["Kenapa layar laptopku tiba-tiba mati saat final?", "Kupikir listriknya putus, ternyata kabelnya longgar.",
         "Aku sambung lagi, sisa waktu tinggal dua detik.", "Gila, gol terakhir kita masuk tepat waktu!"],
        ["Kumaha carana nyimpen daun supaya teu layu?", "Cuci sampai bersih lalu keringkan dulu.",
         "Bungkus dengan tisu dan taruh dalam wadah tertutup.", "Akhirnya daun bisa tahan berhari-hari."],
    ]
    return dict(duration=110, segments=[
        dict(start=i * 40 + j * 7, end=i * 40 + j * 7 + 6, text=line)
        for i, scene in enumerate(scenes) for j, line in enumerate(scene)])


if __name__ == "__main__":
    for name in ("comparison_data", "comparison_data/alternate", "selection_result"):
        path = Path(__file__).parent / name / "game" / "transcript.json"
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            start = perf_counter()
            clips = candidates(data)
            print(name, [c["id"] for c in clips], round(perf_counter() - start, 4), flush=True)
    clips = candidates(dialogue())
    print("rules", [c["start"] for c in clips], flush=True)
    for label, inputs in [("original", clips), ("rotated", clips[1:] + clips[:1])]:
        start = perf_counter()
        ordered, method = rank(inputs)
        print(label, method, [c["start"] for c in ordered], round(perf_counter() - start, 2),
              flush=True)
