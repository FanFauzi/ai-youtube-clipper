"""Optional keyframe-aligned, seekable YouTube excerpts. No transcoding or proxy server."""
from collections import OrderedDict
from contextlib import ExitStack
from heapq import merge
from itertools import chain
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import av
from fastapi import HTTPException

import video_links
import video_service

BLOCK = 1024 * 1024


def windows(plan):
    selected = set(plan["choice"]["ids"])
    spans = []
    for c in sorted(plan["clips"], key=lambda row: row["start"]):
        if c["id"] not in selected:
            continue
        a, b = c["start"], c["end"]
        if spans and a <= spans[-1][1]+5:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    return spans


class Unsupported(Exception):
    """A source is not a good fit for partial download."""


class Blocks:
    """Share bounded HTTP blocks between audio and video demuxers."""
    def __init__(self, client, track, tick):
        self.client, self.track, self.tick = client, track, tick
        self.size = track.get("filesize")
        self.cache = OrderedDict()
        url = urlsplit(track["url"])
        if (not self.size or url.scheme != "https" or not (url.hostname or "").endswith(".googlevideo.com")
                or url.username or url.password or url.port not in (None, 443)):
            raise Unsupported

    def block(self, index):
        from yt_dlp.networking import Request

        if index in self.cache:
            self.cache.move_to_end(index)
            return self.cache[index]
        first = index*BLOCK
        last = min(first+BLOCK, self.size)-1
        headers = dict(self.track.get("http_headers") or {})
        headers.update({"Range": f"bytes={first}-{last}", "Accept-Encoding": "identity"})
        with self.client.urlopen(Request(self.track["url"], headers=headers)) as reply:
            if reply.status != 206 or reply.headers.get("Content-Range") != f"bytes {first}-{last}/{self.size}":
                raise Unsupported
            data = reply.read(last-first+1)
        self.tick(len(data))
        if len(data) != last-first+1:
            raise Unsupported
        if len(self.cache) >= 4:
            self.cache.popitem(last=False)
        self.cache[index] = data
        return data


class Reader:
    def __init__(self, blocks):
        self.blocks, self.pos = blocks, 0

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.blocks.size)[whence]+offset
        if self.pos < 0:
            raise Unsupported
        return self.pos

    def tell(self):
        return self.pos

    def read(self, count):
        if self.pos >= self.blocks.size:
            return b""
        index, start = divmod(self.pos, BLOCK)
        data = self.blocks.block(index)[start:start+count]
        self.pos += len(data)
        return data


def packets(source, stream, start, end):
    source.seek(int(start/stream.time_base), stream=stream, backward=True)
    for packet in source.demux(stream):
        if packet.dts is None or packet.pts is None:
            continue
        if float(packet.dts*packet.time_base) > end+.5:
            break
        yield packet


def extract(video, audio, spans, folder):
    """Remux from the preceding keyframe. The index records its absolute timestamp."""
    result = []
    with ExitStack() as stack:
        def open_track(blocks, kind):
            media = stack.enter_context(av.open(Reader(blocks), format="mov", options={"enable_drefs": "0"}))
            stream = getattr(media.streams, kind)[0]
            if abs(float((stream.start_time or 0)*stream.time_base)) > .05:
                raise Unsupported
            return media, stream
        vs, v = open_track(video, "video")
        sound, s = open_track(audio, "audio")
        if not v.duration or not s.duration:
            raise Unsupported
        duration = float(v.duration*v.time_base)
        if duration > video_service.MAX_VIDEO_SECONDS or abs(duration-float(s.duration*s.time_base)) > 1:
            raise Unsupported
        for index, (a, b) in enumerate(spans):
            if b > duration:
                raise Unsupported
            frames = packets(vs, v, max(0, a-.6), b)
            head = next(frames)
            origin = head.pts*head.time_base
            if not head.is_keyframe or not 0 <= origin <= a or a-float(origin) > 15:
                raise Unsupported
            samples = packets(sound, s, float(origin), b)
            path = Path(folder) / f"part-{index}.mp4"
            with av.open(str(path), "w", format="mp4") as output:
                out = {v: output.add_stream_from_template(v), s: output.add_stream_from_template(s)}
                for packet in merge(chain([head], frames), samples, key=lambda p: p.dts*p.time_base):
                    if packet.stream == s and packet.pts*packet.time_base < origin:
                        continue
                    base = round(origin/packet.time_base)
                    packet.pts -= base
                    packet.dts -= base
                    packet.stream = out[packet.stream]
                    output.mux(packet)
            with av.open(str(path)) as check:
                for stream in (check.streams.video[0], check.streams.audio[0]):
                    if (not stream.duration or float(stream.duration*stream.time_base)+.04 < b-float(origin)
                            or abs(float((stream.start_time or 0)*stream.time_base)) > .05):
                        raise Unsupported
            result.append(dict(start=a, end=b, origin=round(float(origin), 6), size=path.stat().st_size))
    return duration, result


def fetch(url, folder, plan, progress):
    from yt_dlp import YoutubeDL

    spans = windows(plan)
    if not spans or sum(b-a+5 for a, b in spans) > plan["source"]["duration"]*.6:
        return None
    started = time.monotonic()
    received = 0
    pending = None

    def tick(count):
        nonlocal received, pending
        received += count
        if received > video_service.MAX_VIDEO_BYTES or time.monotonic()-started > 600:
            raise Unsupported
        try:
            progress("downloading", received, None)
        except Exception as error:
            pending = error
            raise

    options = dict(quiet=True, logger=video_links.Quiet(), no_warnings=True, noplaylist=True,
                   cachedir=False, proxy="", socket_timeout=12, retries=0, extractor_retries=0,
                   js_runtimes={"node": {}}, extractor_args=video_links.YOUTUBE_ARGS)
    try:
        with YoutubeDL(options) as client:
            # Processing populates protocols and sorts formats as in the full importer.
            info = client.extract_info(url, download=False, ie_key="Youtube")
            video_links.validate_youtube(info)
            if info.get("availability") != "public":
                return None
            tracks, size = video_links.youtube_tracks(info["formats"], plan["choice"]["max_resolution"])
            if not size:
                return None
            sources = [Blocks(client, track, tick) for track in tracks]
            duration, parts = extract(sources[0], sources[-1], spans, folder)
            actual = sum(p["size"] for p in parts)
            if actual > video_service.MAX_VIDEO_BYTES or received >= size:
                return None
            return video_links.clean_title(info["title"]), duration, actual, parts, received
    except HTTPException:
        raise
    except Exception:
        # The normal importer re-checks public access, protocol, duration and size.
        return None
    finally:
        if pending:
            raise pending


def require_full(project):
    if project and project.ranges_only:
        raise HTTPException(409, "Proyek berisi rentang pilihan. Gunakan video lengkap untuk fungsi ini.")


def media_path(project, clip):
    original = Path(project.video_path)
    if not project.ranges_only:
        return project.video_path
    match = re.fullmatch(r"parts-(\d+)-0\.mp4", original.name)
    if match and type(clip.get("part")) is int and 0 <= clip["part"] < 10:
        path = original.with_name(f"parts-{match[1]}-{clip['part']}.mp4")
        if not path.is_symlink() and path.is_file() and path.stat().st_size == clip["part_bytes"]:
            return str(path)
    raise HTTPException(409, "Bagian video tidak tersedia. Impor ulang dari sumber lengkap.")
