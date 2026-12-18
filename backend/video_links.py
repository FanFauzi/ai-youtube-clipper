"""Import one public YouTube video or a direct HTTPS media file into local staging."""

import ipaddress
from pathlib import Path
import re
import socket
import time
from urllib.parse import parse_qs, unquote, urljoin, urlsplit

from fastapi import HTTPException
import urllib3

import video_service as video

YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
           "youtu.be", "www.youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com"}
INVALID = "Gunakan tautan satu video YouTube atau file HTTPS berformat MP4, MOV, MKV, WebM atau M4V."
TOO_LARGE = "Ukuran video melebihi 500 MB. Pilih video yang lebih kecil."
TOO_LONG = "Durasi video maksimal 2 jam."


def parse(value, *, redirect=False):
    value = value.strip()
    if not value or len(value) > 4096 or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        raise HTTPException(422, INVALID)
    try:
        url = urlsplit(value)
        host = url.hostname
        if not host or url.username is not None or url.password is not None or url.port not in (None, 443):
            raise ValueError()
    except ValueError:
        raise HTTPException(422, INVALID) from None
    if not redirect and host in YOUTUBE and url.scheme in ("http", "https"):
        path = url.path.strip("/")
        if host in ("youtu.be", "www.youtu.be"):
            key = path
        elif path == "watch":
            key = parse_qs(url.query).get("v", [""])[0]
        else:
            match = re.fullmatch(r"(?:shorts|embed|live)/([\w-]+)", path)
            key = match[1] if match else ""
        if not re.fullmatch("[a-zA-Z0-9_-]{11}", key):
            raise HTTPException(422, "Tempel tautan satu video YouTube, bukan kanal atau playlist.")
        return f"https://www.youtube.com/watch?v={key}", "youtube", f"YouTube {key}"
    if url.scheme != "https" or host in YOUTUBE or not re.fullmatch(r"[a-z0-9.-]+", host):
        raise HTTPException(422, INVALID)
    if "." not in host or host.rstrip(".").endswith((".local", ".localhost", ".internal")):
        raise HTTPException(422, "Alamat jaringan lokal tidak didukung.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not public(ip):
            raise HTTPException(422, "Alamat jaringan lokal tidak didukung.")
    name = unquote(url.path.rsplit("/", 1)[-1])
    ext = Path(name).suffix.lower()
    if not redirect and ext not in video.ALLOWED_EXTENSIONS:
        raise HTTPException(422, INVALID)
    return url._replace(fragment="").geturl(), ext, clean_title(Path(name).stem)


def clean_title(text):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text)
    return " ".join(name.split())[:120].strip(" .") or "Video"


def public(ip):
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback
                                or ip.is_link_local or ip.is_unspecified)


def connection(host):
    # Resolve each hop once. Connect to the checked address with TLS for the original host.
    addresses = {ipaddress.ip_address(info[4][0])
                 for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    if not addresses or not all(map(public, addresses)):
        raise HTTPException(422, "Tautan harus menuju server HTTPS publik.")
    address = min(addresses, key=lambda ip: ip.version)
    return urllib3.HTTPSConnectionPool(str(address), 443, server_hostname=host, assert_hostname=host,
                                       cert_reqs="CERT_REQUIRED", timeout=urllib3.Timeout(connect=12, read=25))


def direct(url, target, progress):
    for _ in range(6):
        parts = urlsplit(url)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        with connection(parts.hostname) as pool:
            response = pool.request("GET", path, headers={"Host": parts.hostname, "Accept-Encoding": "identity"},
                                    redirect=False, retries=False, preload_content=False, decode_content=False)
            try:
                if response.status in (301, 302, 303, 307, 308):
                    location = response.headers.get("Location")
                    if not location:
                        break
                    url, _, _ = parse(urljoin(url, location), redirect=True)
                    continue
                if response.status != 200:
                    raise HTTPException(422, f"Server video merespons HTTP {response.status}. Periksa akses tautan.")
                if response.headers.get("Content-Type", "").lower().startswith(("text/", "application/json")):
                    raise HTTPException(422, "Tautan membuka halaman web. Gunakan alamat file video langsung.")
                length = response.headers.get("Content-Length", "")
                total = int(length) if length.isdecimal() else None
                if total and total > video.MAX_VIDEO_BYTES:
                    raise HTTPException(413, TOO_LARGE)
                size = 0
                with target.open("xb") as out:
                    for chunk in response.stream(256 * 1024, decode_content=False):
                        size += len(chunk)
                        progress(size, total)
                        out.write(chunk)
                if not size or (total is not None and size != total):
                    raise HTTPException(422, "Unduhan kosong atau tidak lengkap. Coba lagi.")
                return
            finally:
                response.close()
    raise HTTPException(422, "Terlalu banyak pengalihan tautan.")


class Quiet:
    def debug(self, message):
        pass

    warning = error = debug


def youtube_tracks(formats, max_resolution=720):
    """yt-dlp supplies formats ranked from worst to best. Prefer the best pair that fits."""
    streams = [f for f in reversed(formats) if f.get("protocol") == "https" and not f.get("has_drm")]
    audio = [f for f in streams if f.get("ext") == "m4a" and f.get("vcodec") == "none"]
    too_large = False
    for stream in streams:
        if stream.get("ext") != "mp4" or not (stream.get("vcodec") or "").startswith("avc1"):
            continue
        # The shorter side is the resolution label for portrait Shorts.
        resolution = min(stream.get("width") or 9999, stream.get("height") or 9999)
        if resolution > max_resolution:
            continue
        for sound in audio if stream.get("acodec") == "none" else [None]:
            tracks = [stream, sound] if sound else [stream]
            sizes = [f.get("filesize") or f.get("filesize_approx") or 0 for f in tracks]
            if sum(sizes) <= video.MAX_VIDEO_BYTES:
                return tracks, sum(sizes) if all(sizes) else None
            too_large = True
    if too_large:
        raise HTTPException(413, TOO_LARGE)
    raise HTTPException(422, "YouTube tidak menyediakan format MP4 yang sesuai. Unggah file dari perangkat.")


def validate_youtube(info, *, incomplete=False):
    if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        raise HTTPException(422, "Siaran aktif atau terjadwal belum bisa diimpor. Tunggu rekaman selesai.")
    if info.get("duration") and info["duration"] > video.MAX_VIDEO_SECONDS:
        raise HTTPException(422, TOO_LONG)
    if info.get("availability") in ("private", "premium_only", "subscriber_only", "needs_auth", "unlisted"):
        raise HTTPException(422, "Video memerlukan akses khusus. Gunakan file video berizin dari perangkat.")


# Only direct HTTPS streams are eligible. Skip unused manifests and translations.
YOUTUBE_ARGS = {"youtube": {"skip": ["hls", "dash", "translated_subs"]}}


def youtube(url, folder, progress, max_resolution=720):
    try:
        from yt_dlp import YoutubeDL
        from yt_dlp.utils import DownloadError
    except ImportError:
        raise HTTPException(503, "Pasang dependensi yt-dlp di backend lalu mulai ulang aplikasi.") from None

    sizes = {}
    expected = None

    def select_format(context):
        nonlocal expected
        tracks, expected = youtube_tracks(context["formats"], max_resolution)
        if len(tracks) == 1:
            yield tracks[0]
        else:
            yield {"format_id": "+".join(f["format_id"] for f in tracks), "ext": "mp4",
                   "protocol": "https+https", "requested_formats": tracks}

    def hook(event):
        if event.get("status") not in ("downloading", "finished"):
            return
        sizes[event["filename"]] = event.get("downloaded_bytes") or 0
        size = sum(sizes.values())
        total = event.get("total_bytes") or event.get("total_bytes_estimate")
        combined = len(sizes) == 1 and event.get("info_dict", {}).get("acodec") != "none"
        progress(size, expected or (total if combined else None))

    options = {
        "logger": Quiet(), "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
        "outtmpl": str(folder / "video.%(ext)s"), "cachedir": False, "proxy": "",
        "js_runtimes": {"node": {}}, "socket_timeout": 20, "retries": 2, "extractor_retries": 1,
        "format": select_format,
        "merge_output_format": "mp4", "max_filesize": video.MAX_VIDEO_BYTES,
        "match_filter": validate_youtube, "progress_hooks": [hook], "overwrites": True,
        "extractor_args": YOUTUBE_ARGS,
    }
    try:
        with YoutubeDL(options) as client:
            info = client.extract_info(url, download=True, ie_key="Youtube")
    except DownloadError:
        raise HTTPException(422, "YouTube tidak menyediakan video ini untuk diimpor. "
                            "Periksa akses publik atau unggah file dari perangkat.") from None
    target = folder / "video.mp4"
    if not info or info.get("_type") == "playlist" or not target.is_file():
        raise HTTPException(422, "Unduhan YouTube belum lengkap. Periksa batas 500 MB dan ketersediaan video.")
    return target, clean_title(info.get("title") or "YouTube")


def fetch(value, folder, progress, *, max_resolution=720):
    url, kind, title = parse(value)
    started = time.monotonic()

    def tick(size, total=None):
        if size > video.MAX_VIDEO_BYTES:
            raise HTTPException(413, TOO_LARGE)
        if time.monotonic() - started > 1800:
            raise HTTPException(408, "Impor melebihi 30 menit. Periksa koneksi dan coba lagi.")
        progress("downloading", size, total)

    if kind == "youtube":
        target, title = youtube(url, folder, tick, max_resolution)
    else:
        target = folder / ("video" + kind)
        direct(url, target, tick)
    actual = target.stat().st_size
    if actual > video.MAX_VIDEO_BYTES:
        raise HTTPException(413, TOO_LARGE)
    progress("checking", actual, actual)
    # Reject playlist and text payloads before any local media tool reads them.
    with target.open("rb") as source:
        header = source.read(12)
    if not (header.startswith(b"\x1aE\xdf\xa3") or header[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free")):
        raise HTTPException(422, "Isi tautan bukan file video yang didukung.")
    duration, size = video.inspect_video(target)
    return target, title, duration, size
