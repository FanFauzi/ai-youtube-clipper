"""Optional CPU models. Downloads occur only when running this file explicitly."""

import hashlib
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent / "models" / "moments"
FILES = {
    "yamnet": ("audiomagic/yamnet-onnx/resolve/f25b741c2f0bdc6d7e6db24b5fddda23347dbafd/yamnet.onnx",
               "d3835ffbbd4a1bb3e777f0ca217b5007907f5171dd5d17c4236b95b2af8f908e"),
    "yunet": ("opencv/face_detection_yunet/resolve/3cc26e7f1014a5ee5d74a42acee58bafc9d0a310/"
              "face_detection_yunet_2023mar.onnx",
              "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "expression": ("opencv/facial_expression_recognition/resolve/b473270576eabddaacffd08adb4bed27b3fc54e6/"
                   "facial_expression_recognition_mobilefacenet_2022july.onnx",
                   "4f61307602fc089ce20488a31d4e4614e3c9753a7d6c41578c854858b183e1a9"),
}


def verified(name):
    path = ROOT / (name + ".onnx")
    try:
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() == FILES[name][1]:
                return str(path)
    except OSError:
        pass
    return None


def install():
    ROOT.mkdir(parents=True, exist_ok=True)
    failures = []
    for name, (url, digest) in FILES.items():
        try:
            if not verified(name):
                with urlopen("https://huggingface.co/" + url, timeout=90) as response:
                    data = response.read(20_000_000)
                if hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("SHA-256 tidak sesuai")
                temp = ROOT / (name + ".part")
                temp.write_bytes(data)
                temp.replace(ROOT / (name + ".onnx"))
            print(name, "OK", flush=True)
        except (OSError, ValueError) as exc:
            print(name, type(exc).__name__, str(exc)[:100], flush=True)
            failures.append(name)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(install())
