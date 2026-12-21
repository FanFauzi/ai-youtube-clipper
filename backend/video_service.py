from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

from fastapi import HTTPException, UploadFile

MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_VIDEO_SECONDS = 7200
ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
STORAGE_ROOT = Path(__file__).resolve().parent / "storage" / "projects"


def inspect_video(path: Path) -> tuple[float, int]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise HTTPException(
            status_code=503,
            detail="FFprobe belum ditemukan. Instal FFmpeg dan tambahkan folder bin ke PATH, lalu restart backend.",
        )

    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v", "error",
                "-protocol_whitelist", "file",
                "-show_entries", "format=duration",
                "-show_entries", "stream=codec_type",
                "-of", "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(status_code=422, detail="Pemeriksaan video melewati batas waktu.") from exc

    if result.returncode != 0:
        raise HTTPException(status_code=422, detail="File tidak dapat dibaca FFprobe atau bukan video yang valid.")

    try:
        metadata = json.loads(result.stdout)
        duration = float(metadata.get("format", {}).get("duration", 0))
        has_video = any(stream.get("codec_type") == "video" for stream in metadata.get("streams", []))
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail="Metadata video tidak valid.") from exc

    if not has_video or not math.isfinite(duration) or duration <= 0:
        raise HTTPException(status_code=422, detail="File tidak memiliki stream video yang valid.")
    if duration > MAX_VIDEO_SECONDS:
        raise HTTPException(status_code=422, detail="Durasi video maksimal 2 jam.")

    return duration, path.stat().st_size


async def save_upload(upload: UploadFile, project_id: str) -> tuple[Path, str, float, int]:
    original_name = Path(upload.filename or "video").name
    extension = Path(original_name).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail="Format belum didukung. Gunakan MP4, MOV, MKV, WEBM, atau M4V.",
        )

    project_dir = STORAGE_ROOT / project_id
    project_dir.mkdir(parents=True, exist_ok=True)
    temporary_path = project_dir / "upload.tmp"
    final_path = project_dir / f"source{extension}"
    total = 0

    try:
        with temporary_path.open("wb") as destination:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail="Ukuran file maksimal 500 MB.")
                destination.write(chunk)

        if total == 0:
            raise HTTPException(status_code=422, detail="File video kosong.")

        duration, actual_size = inspect_video(temporary_path)
        temporary_path.replace(final_path)
        return final_path, original_name, duration, actual_size
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()
