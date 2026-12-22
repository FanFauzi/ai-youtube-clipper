"""Durable FIFO for one local server process. Never hold a DB session during inference."""

from contextlib import contextmanager
import logging
from pathlib import Path
import threading
import time

from fastapi import HTTPException
import psutil
from sqlalchemy import delete, select, update

import auto_clips
import clip_quality
import link_import
import refinement
import subtitles
from database_models import Project, QueueLimits, WorkItem
from transcription_checkpoint import recover_interrupted
from worker_limits import available_mb, threads

ACTIVE = ("waiting", "running", "cancelling")
_lock = threading.Lock()
_changed = threading.Event()
_stop = threading.Event()
_log = logging.getLogger(__name__)


def limits(db):
    return db.get(QueueLimits, 1) or QueueLimits(id=1, threads=2, reserve_mb=768)


def export_path(video, item_id):
    return Path(video).parent / "exports" / f"{item_id}.mp4"


def download_path(video, item, version):
    original = export_path(video, item.id)
    report = item.options.get("refinement") or {}
    return refinement.variant(original) if version == "best" and report.get("state") == "accepted" else original


def export_id(item, version="best"):
    if version == "original":
        return item.options.get("clip_id")
    return item.options.get("export_clip_id", item.options.get("clip_id"))


def assert_unlocked(db, project_id):
    if db.scalar(select(WorkItem.id).filter_by(project_id=project_id).where(WorkItem.state.in_(ACTIVE))):
        raise HTTPException(409, "Tunggu pekerjaan proyek selesai atau keluarkan dari antrean.")


def clear_project(db, project):
    assert_unlocked(db, project.id)
    exports = []
    if project.video_path:
        folder = Path(project.video_path).parent / "music"
        exports.extend(path for path in folder.glob("*.pcm")
                       if len(path.stem) == 64 and all(ch in "0123456789abcdef" for ch in path.stem))
    for item in db.scalars(select(WorkItem).filter_by(project_id=project.id, kind="render")):
        path = export_path(project.video_path, item.id)
        exports.append(path)
        if item.options.get("batch") or item.options.get("has_subtitles"):
            exports.append(path.with_suffix(".srt"))
        if item.options.get("batch"):
            trial = refinement.variant(path)
            exports.extend([trial, trial.with_suffix(".srt"), trial.with_suffix(".part.mp4")])
    db.execute(delete(WorkItem).filter_by(project_id=project.id))
    return exports


def fraction(project):
    progress = project.transcription_progress
    if not progress:
        return 0
    return min(.99, progress.processed / max(1, progress.total_samples))


def enqueue(db, project, kind, options, duration):
    db.flush()
    row = WorkItem(project_id=project.id, kind=kind, options=options,
                   seconds=max(.1, duration or 0),
                   start_fraction=fraction(project) if kind == "transcribe" else 0)
    db.add(row)
    db.flush()
    return row.id


def wake():
    _changed.set()


def retry_render(db, item_id):
    # Reuse the same row so a retry cannot create duplicate ranks or export paths.
    changed = db.execute(update(WorkItem).filter_by(id=item_id, kind="render", state="failed")
                         .values(state="waiting", started=None, finished=None, error=None, threads=None))
    if not changed.rowcount:
        raise HTTPException(409, "Render sudah diantrekan atau selesai.")
    db.commit()
    wake()


def thread_budget(item, config):
    if item.kind == "render" and item.options.get("economy"):
        return 1
    return config.threads


def cancel(db, item_id):
    item = db.get(WorkItem, item_id)
    if not item:
        raise HTTPException(404, "Pekerjaan tidak ditemukan.")
    if item.kind == "import":
        pending = db.execute(update(WorkItem).filter_by(id=item_id, state="waiting").values(state="cancelled"))
        if pending.rowcount:
            link_import.finish(db, item, "cancelled")
        elif not db.execute(update(WorkItem).filter_by(id=item_id, state="running")
                            .values(state="cancelling")).rowcount:
            raise HTTPException(409, "Impor sudah berakhir atau sedang dibatalkan.")
        db.commit()
        wake()
        return
    state = "paused" if item.kind == "transcribe" else "cancelled"
    changed = db.execute(update(WorkItem).filter_by(id=item_id, state="waiting").values(
        state=state, finished=time.time()))
    if not changed.rowcount:
        raise HTTPException(409, "Pekerjaan ini sudah keluar dari daftar tunggu.")
    if item.kind in ("transcribe", "focus"):
        item.options = {"mode": item.options["mode"], "automatic": item.options.get("automatic")}
        project = db.get(Project, item.project_id)
        if item.kind == "transcribe":
            project.status = "transcription_paused"
        else:
            project.status = "transcribed" if project.transcript_path else "video_uploaded"
    db.commit()
    wake()


def recover(db):
    # The previous process no longer owns its in-flight work. Retain pending
    # requests, leave interrupted speech resumable and redo incomplete exports.
    pending = select(WorkItem.project_id).where(WorkItem.state == "waiting",
                                                WorkItem.kind.in_(("transcribe", "focus")))
    recover_interrupted(db, exclude=pending)
    for item in db.scalars(select(WorkItem).where(WorkItem.state.in_(("running", "cancelling")))):
        if item.kind == "import" and item.state == "cancelling":
            link_import.finish(db, item, "cancelled")
        elif item.kind in ("render", "select", "import"):
            item.state, item.started = "waiting", None
            if item.kind == "import":
                item.options = dict(item.options, progress={"stage": "waiting", "bytes": 0, "total": None})
        else:
            project = db.get(Project, item.project_id)
            item.state = final_state(project)
            item.finished = time.time()
            item.error = project.transcription_error
            auto_clips.finish_transcription(db, item, project)


def final_state(project):
    return {"transcribed": "done", "transcription_paused": "paused"}.get(project.status, "failed")


def claim(factory):
    with factory.begin() as db:
        row = db.scalar(select(WorkItem).filter_by(state="waiting").order_by(WorkItem.id).limit(1))
        if not row:
            return None
        config = limits(db)
        if available_mb() < config.reserve_mb:
            return None
        count = thread_budget(row, config)
        changed = db.execute(update(WorkItem).filter_by(id=row.id, state="waiting").values(
            state="running", started=time.time(), threads=count))
        if not changed.rowcount:
            return None
        return row.id, row.project_id, row.kind, row.options, count


def render(factory, work_id, project_id, options):
    import main
    import vertical
    from transcription_service import _TRANSCRIPTION_LOCK

    clip_id, revision = options["clip_id"], options["revision"]
    with _TRANSCRIPTION_LOCK:
        with factory() as db:
            video, data, clip = main.saved_highlight(db, project_id, clip_id, revision)
        if options.get("fixed_seconds") or clip.get("fixed_seconds"):
            import quick_clips
            quick_clips.check_interval(clip, options.get("fixed_seconds", clip.get("fixed_seconds")))
            if clip["id"] != clip_id:
                raise HTTPException(409, "Klip berubah setelah diantrekan. Pilih ulang klip.")
        if options.get("batch"):
            # Release the rest of the transcript before launching FFmpeg. Keep
            # the possible refinement interval in the original source timeline.
            extension = options.get("extension") or clip
            left, right = min(clip["start"], extension["start"]), max(clip["end"], extension["end"])
            data = dict(duration=data["duration"], segments=[
                s for s in data["segments"] if s["end"] > left and s["start"] < right])
        path = export_path(video, work_id)
        path.parent.mkdir(exist_ok=True)
        temp = path.with_suffix(".part.mp4")
        try:
            settings = vertical.Settings(**options["settings"])
            camera, _ = vertical.produce(video, revision, clip, data["segments"], settings, destination=temp)
            cues = subtitles.cues(data["segments"], clip)
            quality = clip_quality.evaluate(temp, clip, data["segments"], cues, camera.effective(settings), camera.kind)
            with factory() as db:
                main.saved_highlight(db, project_id, clip_id, revision)
                reserve = limits(db).reserve_mb
            result = dict(options, camera=camera.kind, quality=quality, caption_action=camera.caption_action,
                          streamer=bool(camera.streamer), canvas_status=camera.canvas_status)
            if cues or options.get("batch"):
                text = subtitles.render(cues, "srt", offset_ms=round(clip["start"] * 1000))
                path.with_suffix(".srt").write_text(text, encoding="utf-8")
                result["has_subtitles"] = bool(cues)
            temp.replace(path)
            if options.get("batch") and options.get("refine"):
                if available_mb() < reserve or _stop.is_set():
                    report = dict(state="skipped", changes=[], reason="Pekerja berhenti atau RAM tidak cukup.")
                else:
                    try:
                        report = refinement.attempt(path, video, data, clip, options, settings, camera, quality)
                    except Exception:
                        _log.warning("Refinement failed for job %s", work_id, exc_info=True)
                        report = dict(state="failed", changes=[], reason="Perbaikan gagal. Versi awal dipertahankan.")
                with factory() as db:
                    main.saved_highlight(db, project_id, clip_id, revision)
                result["refinement"] = report
                if report["state"] == "accepted":
                    result.update(quality=report["after"], camera=report["camera"],
                                  caption_action=report.get("caption_action"), streamer=report.get("streamer", False),
                                  canvas_status=report.get("canvas_status"))
                    if report["bounds_changed"]:
                        updated = options["extension"]
                        result["export_clip_id"] = updated["id"]
                        result.update({k: updated[k] for k in ("start", "end", "potential", "story")})
            result.pop("extension", None)
            return result
        finally:
            temp.unlink(missing_ok=True)


def execute(factory, work_id, project_id, kind, options, count):
    import transcription_service

    token = threads.set(count)
    error = result = None
    try:
        if kind == "import":
            link_import.run(factory, work_id, project_id, options, _stop)
            return
        if kind == "select":
            auto_clips.select_clips(factory, work_id)
            return
        elif kind == "render":
            result = render(factory, work_id, project_id, options)
        else:
            interval = tuple(options["anchor"]) if options["anchor"] else None
            transcription_service.transcribe_project(
                project_id, interval, learned_terms=options["terms"], language_mode=options["mode"])
    except Exception as exc:
        if kind == "import":
            # Avoid logging exceptions containing signed URLs or SQL parameters.
            _log.error("Import worker failed for job %s", work_id)
            with factory.begin() as db:
                item = db.get(WorkItem, work_id)
                if item and item.state == "cancelling":
                    link_import.finish(db, item, "cancelled")
                elif item and item.state == "running":
                    link_import.finish(db, item, "failed", "Impor terputus. Periksa ruang disk dan coba lagi.")
            return
        _log.exception("Failed work item %s", work_id)
        error = str(exc.detail) if isinstance(exc, HTTPException) else "Pemrosesan lokal gagal."
    finally:
        threads.reset(token)
    with factory.begin() as db:
        item = db.get(WorkItem, work_id)
        item.finished = time.time()
        item.state = "failed" if error else "done"
        if result:
            item.options = result
        if kind in ("transcribe", "focus"):
            project = db.get(Project, project_id)
            if error and project.status == "transcribing":
                project.status = "transcription_failed"
                project.transcription_error = error
            item.state = final_state(project)
            error = error or project.transcription_error
            auto_clips.finish_transcription(db, item, project)
        item.error = error[:500] if error else None


def drain(factory):
    with _lock:
        while not _stop.is_set():
            work = claim(factory)
            if not work:
                return
            execute(factory, *work)


def run(factory):
    while not _stop.is_set():
        _changed.clear()
        try:
            drain(factory)
        except Exception:
            _log.exception("Queue unavailable, retrying")
        if not _stop.is_set():
            _changed.wait(5)


@contextmanager
def worker(factory):
    with factory.begin() as db:
        recover(db)
    _stop.clear()
    thread = threading.Thread(target=run, args=(factory,), name="media-queue", daemon=True)
    thread.start()
    try:
        yield
    finally:
        _stop.set()
        wake()
        with factory.begin() as db:
            running = db.scalar(select(WorkItem).filter_by(state="running", kind="transcribe"))
            if running:
                project = db.get(Project, running.project_id)
                if project and project.transcription_progress:
                    project.transcription_progress.pause_requested = True
        thread.join()
        _stop.clear()


def unit_cost(item, history, count):
    # Seconds of processing per second of source media, split by mode and threads.
    resolution = item.options.get("settings", {}).get("resolution", 720)
    samples = [row for row in history if row.kind == item.kind and row.threads == count
               and row.options.get("settings", {}).get("resolution", 720) == resolution
               and row.options.get("mode") == item.options.get("mode")
               and row.options.get("settings", {}).get("compact") == item.options.get("settings", {}).get("compact")
               and row.options.get("settings", {}).get("fast_encode", False)
               == item.options.get("settings", {}).get("fast_encode", False)
               and row.state == "done" and row.started and row.finished
               and row.seconds * (1 - row.start_fraction) >= 5][:5]
    if samples:
        return (sum(r.finished - r.started for r in samples) /
                sum(r.seconds * (1 - r.start_fraction) for r in samples))
    default = {"select": .25, "focus": 5, "render": (resolution / 720) ** 2,
               "transcribe": 4 if item.options.get("mode") == "dual" else 2}
    return default[item.kind] * 2 / count


def snapshot(db):
    config = limits(db)
    free = available_mb()
    active = list(db.scalars(select(WorkItem).where(WorkItem.state.in_(ACTIVE)).order_by(WorkItem.id)))
    recent = list(db.scalars(select(WorkItem).where(WorkItem.finished.is_not(None))
                             .order_by(WorkItem.finished.desc()).limit(50)))
    # Keep downloads discoverable even after newer transcriptions fill the history.
    older_exports = db.scalars(select(WorkItem).filter_by(kind="render")
                               .where(WorkItem.state.in_(("done", "failed", "cancelled")))
                               .where(WorkItem.id.not_in([row.id for row in recent[:10]]))
                               .order_by(WorkItem.finished.desc()))
    # A job may finish between the active and history queries.
    visible = {row.id: row for row in active + recent[:10] + list(older_exports)}.values()
    projects = {p.id: p for p in db.scalars(select(Project).where(
        Project.id.in_({r.project_id for r in visible})))}
    now = time.time()
    cumulative = 0
    rows = []
    for item in visible:
        project = projects.get(item.project_id)
        if not project:
            continue
        eta = None
        if item.state in ACTIVE and item.kind == "import":
            cumulative = None
        elif item.state in ACTIVE:
            rate = unit_cost(item, recent, item.threads or thread_budget(item, config))
            progress = fraction(project) if item.kind == "transcribe" else 0
            elapsed = max(0, now - item.started) if item.started else 0
            delta = progress - item.start_fraction
            if delta >= .05 and elapsed > 1:
                remaining = (.7 * elapsed / (item.seconds * delta) + .3 * rate) * item.seconds * (1 - progress)
            else:
                remaining = rate * item.seconds * (1 - item.start_fraction) - elapsed
            if (item.state == "waiting" and free < config.reserve_mb) or remaining <= 0:
                cumulative = None
            if cumulative is not None:
                cumulative += remaining
                eta = max(1, round(cumulative))
        rows.append(dict(id=item.id, project_id=item.project_id, title=project.title,
                         kind=item.kind, state=item.state, eta_seconds=eta, threads=item.threads,
                         economy=bool(item.options.get("economy")),
                         fast_encode=bool(item.options.get("settings", {}).get("fast_encode")),
                         resolution=item.options.get("settings", {}).get("resolution", 720) if item.kind == "render" else None,
                         custom_template=bool(item.options.get("custom_template")),
                         requested=item.options.get("requested"),
                         progress=item.options.get("progress") if item.kind == "import" else None,
                         clip_id=item.options.get("clip_id"), error=item.error,
                         export_clip_id=export_id(item),
                         automatic=item.options.get("automatic"), found=item.options.get("found"),
                         batch=item.options.get("batch"), rank=item.options.get("rank"),
                         potential=item.options.get("potential"), camera=item.options.get("camera"),
                         canvas_status=item.options.get("canvas_status"),
                         caption_action=item.options.get("caption_action"), streamer=item.options.get("streamer", False),
                         story=item.options.get("story"),
                         quality=item.options.get("quality"), quality_rank=None, best=False,
                         refinement=item.options.get("refinement"),
                         start=item.options.get("start"), end=item.options.get("end"),
                         has_subtitles=item.options.get("has_subtitles", bool(item.options.get("batch"))),
                         download=item.state == "done" and item.kind == "render"))
    clip_quality.rank_batches(rows)
    process = psutil.Process()
    rss = process.memory_info().rss
    for child in process.children(recursive=True):
        try:
            rss += child.memory_info().rss
        except psutil.Error:
            continue
    return dict(jobs=rows, threads=config.threads, reserve_mb=config.reserve_mb,
                available_mb=free, process_mb=round(rss / 2**20))
