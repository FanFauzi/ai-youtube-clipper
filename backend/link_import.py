"""Durable, single-video imports for draft projects."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time

from fastapi import HTTPException
from sqlalchemy import select, update

from database_models import Project, WorkItem
import quick_clips
import range_import
import video_links
import video_service


class Cancelled(Exception):
    pass


def local_source(project, url):
    """Only reuse a completed URL import, never a manually replaced upload."""
    if not project or project.source_url != url or not project.video_path:
        return None
    path = Path(project.video_path)
    root = video_service.STORAGE_ROOT / project.id
    if (not re.fullmatch(r"source-\d+\.mp4", path.name) or path.parent != root or not path.is_file()
            or path.is_symlink() or path.stat().st_size != project.video_size_bytes):
        return None
    return path


def existing(db, url):
    for project in db.scalars(select(Project).filter_by(source_url=url).order_by(Project.created_at.desc())):
        if local_source(project, url):
            return dict(id=project.id, title=project.title)


def reuse(factory, source_id, url, folder, progress):
    with factory() as db:
        source = db.get(Project, source_id)
        path = local_source(source, url)
        if not path:
            raise HTTPException(409, "Video lokal sudah berubah. Cari ulang atau pilih unduhan baru.")
        title, size = Path(source.video_filename).stem, source.video_size_bytes
    target = folder / "video.mp4"
    with path.open("rb") as src, target.open("xb") as dst:
        while chunk := src.read(1024 * 1024):
            dst.write(chunk)
            if dst.tell() > min(size, video_service.MAX_VIDEO_BYTES):
                raise HTTPException(409, "Berkas lokal berubah selama penyalinan.")
            progress("copying", dst.tell(), size)
    duration, actual = video_service.inspect_video(target)
    if actual != size:
        raise HTTPException(409, "Salinan video lokal tidak lengkap.")
    return target, title, duration, actual


def enqueue(db, project, link, automatic, *, name_from_video=False, quick=None):
    import job_queue

    url, kind, _ = video_links.parse(link)
    if quick and automatic:
        raise HTTPException(422, "Pilih satu jalur pemrosesan.")
    plan = quick_clips.resolve(url, quick) if quick else None
    if quick and quick.reuse_project and not local_source(db.get(Project, quick.reuse_project), url):
        raise HTTPException(409, "Video lokal tidak cocok. Cari momen ulang.")
    job_queue.assert_unlocked(db, project.id)
    # Keep signed query strings out of project listings and completed job history.
    reference = url if kind == "youtube" else url.split("?", 1)[0]
    claimed = db.execute(update(Project).where(
        Project.id == project.id, Project.video_path.is_(None), Project.status != "importing"
    ).values(status="importing", source_url=reference))
    if not claimed.rowcount:
        raise HTTPException(409, "Gunakan proyek kosong untuk mengimpor tautan baru.")
    options = dict(url=url, automatic=automatic, name_from_video=name_from_video,
                   progress={"stage": "waiting", "bytes": 0, "total": None})
    if plan:
        options["quick"] = plan
    return job_queue.enqueue(db, project, "import", options, 0)


def finish(db, item, state, message=None):
    item.state, item.finished, item.error = state, time.time(), message
    item.options = {"automatic": item.options.get("automatic")}
    project = db.get(Project, item.project_id)
    if project.status == "importing":
        project.status = "draft" if state == "cancelled" else "import_failed"


def run(factory, job_id, project_id, options, stop):
    import main

    last = 0

    def progress(stage, size, total):
        nonlocal last
        now = time.monotonic()
        if stop.is_set():
            raise Cancelled
        if stage in ("downloading", "copying") and now-last < (2 if options.get("quick") else .5):
            return
        last = now
        data = dict(stage=stage, bytes=int(size), total=int(total) if total else None)
        with factory.begin() as db:
            changed = db.execute(update(WorkItem).filter_by(id=job_id, state="running")
                                 .values(options=dict(options, progress=data)))
            if not changed.rowcount:
                raise Cancelled

    saved = []
    try:
        progress("connecting", 0, None)
        root = video_service.STORAGE_ROOT / project_id
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="import-", dir=root) as folder:
            plan = options.get("quick")
            download = {"max_resolution": plan["choice"]["max_resolution"]} if plan else {}
            subset = None
            if plan and plan["choice"].get("ranges_only"):
                subset = range_import.fetch(options["url"], Path(folder), plan, progress)
            if subset:
                title, duration, size, parts, received = subset
                plan = dict(plan, parts=parts)
            elif plan and plan["choice"].get("reuse_project"):
                path, title, duration, size = reuse(factory, plan["choice"]["reuse_project"], options["url"],
                                                   Path(folder), progress)
            else:
                path, title, duration, size = video_links.fetch(options["url"], Path(folder), progress, **download)
            progress("checking", size, size)
            with factory.begin() as db:
                claimed = db.execute(update(WorkItem).filter_by(id=job_id, state="running")
                                     .values(state="done", finished=time.time(),
                                             options={"automatic": options["automatic"]}))
                if not claimed.rowcount:
                    raise Cancelled
                project = db.get(Project, project_id)
                if not project or project.status != "importing" or project.video_path:
                    raise HTTPException(409, "Proyek sudah berubah. Impor dihentikan.")
                if subset:
                    for index in range(len(parts)):
                        dest = root / f"parts-{job_id}-{index}.mp4"
                        (Path(folder) / f"part-{index}.mp4").replace(dest)
                        saved.append(dest)
                    item = db.get(WorkItem, job_id)
                    item.options = dict(item.options, range_bytes=received, ranges=len(parts))
                else:
                    dest = root / f"source-{job_id}{path.suffix}"
                    path.replace(dest)
                    saved.append(dest)
                project.video_path = str(saved[0])
                project.video_filename = title + saved[0].suffix
                project.video_size_bytes = size
                project.video_duration_seconds = max(1, round(duration))
                if options["name_from_video"]:
                    project.title = title
                project.status = "video_uploaded"
                db.flush()
                if plan:
                    quick_clips.schedule(db, project, job_id, plan, duration)
                elif options["automatic"]:
                    main.schedule_transcription(db, project, automatic=options["automatic"])
            saved = []
        return
    except Cancelled:
        error = None
    except HTTPException as exc:
        error = str(exc.detail)[:500]
    except Exception:
        # Library exceptions can contain signed URLs. Keep them out of logs and API results.
        error = "Impor terputus. Periksa koneksi, ruang disk, dan akses ke video lalu coba lagi."
    if saved:
        for path in saved:
            path.unlink(missing_ok=True)
        if options.get("quick"):
            (saved[0].parent / "transcript.json").unlink(missing_ok=True)
    with factory.begin() as db:
        item = db.get(WorkItem, job_id)
        if not item or item.state == "done":
            return
        if item.state == "cancelling":
            finish(db, item, "cancelled")
        elif stop.is_set():
            item.state, item.started = "waiting", None
        else:
            finish(db, item, "failed", error)
