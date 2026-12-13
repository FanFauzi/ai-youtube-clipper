"""Download nine Google FLEURS validation utterances for the comparison (CC BY 4.0)."""

import io
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

import soundfile as sf

CACHE = Path(__file__).resolve().parent / "fleurs_validation"
# Fixed row index -> expected sentence ID. Fail rather than silently change the test.
ROWS = {
    "id_id": {0: 1515, 1: 1537, 2: 1598, 3: 1561, 6: 1531},
    "en_us": {0: 1548, 2: 1510, 3: 1578, 4: 1652},
}


def download(url):
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname != "datasets-server.huggingface.co":
        raise ValueError("Unexpected dataset URL")
    with urlopen(url, timeout=45) as response:
        data = response.read(4_000_001)
    if len(data) > 4_000_000:
        raise ValueError("Unexpected response size")
    return data


def main():
    CACHE.mkdir(exist_ok=True)
    manifest = {}
    for language, expected in ROWS.items():
        url = ("https://datasets-server.huggingface.co/rows?dataset=google%2Ffleurs"
               f"&config={language}&split=validation&offset=0&length=24")
        rows = json.loads(download(url))["rows"]
        for index, sentence_id in expected.items():
            record = rows[index]["row"]
            if record["id"] != sentence_id:
                raise ValueError(f"FLEURS row changed: {language}/{index}")
            name = f"{language}_{index}"
            path = CACHE / f"{name}.wav"
            data = download(record["audio"][0]["src"])
            info = sf.info(io.BytesIO(data))
            if info.samplerate != 16000 or info.channels != 1 or info.frames != record["num_samples"]:
                raise ValueError(f"Unexpected audio format: {info}")
            path.write_bytes(data)
            manifest[name] = {"id": sentence_id, "text": record["transcription"]}
            print(name, sentence_id, info.duration, flush=True)
    (CACHE / "references.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
