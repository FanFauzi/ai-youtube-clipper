"""Durable, single-video imports for draft projects."""

from pathlib import Path
from tempfile import TemporaryDirectory
import time

from fastapi import HTTPException
from sqlalchemy import update

from database_models import Project, WorkItem
import video_links
import video_service


class Cancelled(Exception):
    pass


def enqueue(db, project, link, automatic, *, name_from_video=False):
    import job_queue

    url, kind, _ = video_links.parse(link)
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
        if stage == "downloading" and now-last < .5:
            return
        last = now
        data = dict(stage=stage, bytes=int(size), total=int(total) if total else None)
        with factory.begin() as db:
            changed = db.execute(update(WorkItem).filter_by(id=job_id, state="running")
                                 .values(options=dict(options, progress=data)))
            if not changed.rowcount:
                raise Cancelled

    saved = None
    try:
        progress("connecting", 0, None)
        root = video_service.STORAGE_ROOT / project_id
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="import-", dir=root) as folder:
            path, title, duration, size = video_links.fetch(options["url"], Path(folder), progress)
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
                dest = root / f"source-{job_id}{path.suffix}"
                path.replace(dest)
                saved = dest
                project.video_path = str(dest)
                project.video_filename = title + path.suffix
                project.video_size_bytes = size
                project.video_duration_seconds = max(1, round(duration))
                if options["name_from_video"]:
                    project.title = title
                project.status = "video_uploaded"
                db.flush()
                if options["automatic"]:
                    main.schedule_transcription(db, project, automatic=options["automatic"])
            saved = None
        return
    except Cancelled:
        error = None
    except HTTPException as exc:
        error = str(exc.detail)[:500]
    except Exception:
        # Library exceptions can contain signed URLs. Keep them out of logs and API results.
        error = "Impor terputus. Periksa koneksi, ruang disk, dan akses ke video lalu coba lagi."
    if saved:
        saved.unlink(missing_ok=True)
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
