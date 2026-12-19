"""Create independent vertical exports from one immutable transcript revision."""

from itertools import islice
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from database_models import HighlightSelection, MomentAnalysis, Project, WorkItem
import batch_render
import highlights
import moments
import refinement
import subtitles


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    count: int = Field(default=3, ge=1, le=batch_render.MAX_RENDER, strict=True)
    layout: Literal["portrait", "gaming"] = "portrait"
    refine: bool = Field(default=True, strict=True)
    captions: subtitles.Options | None = None
    render_plan: batch_render.Plan | None = None

    @model_validator(mode="after")
    def validate_plan(self):
        if self.render_plan:
            self.render_plan.check_count(self.count)
        return self


def pending_settings(db, project_id):
    previous = db.scalar(select(WorkItem).filter_by(project_id=project_id, kind="transcribe")
                         .order_by(WorkItem.id.desc()).limit(1))
    return previous.options.get("automatic") if previous else None


def finish_transcription(db, item, project):
    """Persist the next step in the same commit as the final transcription state."""
    import job_queue

    settings = item.options.get("automatic")
    item.options = {"mode": item.options["mode"], "automatic": settings}
    if settings and item.state == "done":
        job_queue.enqueue(db, project, "select", {"automatic": settings}, project.video_duration_seconds)


def select_clips(factory, item_id):
    """Commit selection, all render requests and completion together, or none."""
    import job_queue
    import main
    from transcription_service import _TRANSCRIPTION_LOCK

    with factory() as db:
        item = db.get(WorkItem, item_id)
        project = db.get(Project, item.project_id)
        data, revision = main.highlight_source(project, item.options.get("revision"))
        video = project.video_path
        manual = item.options.get("analysis_only", False)
        config = None if manual else Settings(**item.options["automatic"])
        saved = db.get(HighlightSelection, project.id)
        keep = saved.clip_ids if manual and saved and saved.revision == revision else []
    pinned = [c for c in highlights.candidates(data) if c["id"] in keep] if keep else []
    data.pop("_ranked", None)
    for clip in pinned:
        clip["reasons"] = ["Pilihan tersimpan"]
    with _TRANSCRIPTION_LOCK:
        scan = moments.scan(video, data["duration"])
        timeline = moments.Timeline(scan) if scan["events"] else None
        limit = max(highlights.MAX_CLIPS, config.count) if config else highlights.MAX_CLIPS
        candidates = highlights.candidates(data, timeline, pinned, contextual=True, limit=limit)
    compact = [{k: v for k, v in clip.items() if k != "text"} for clip in candidates]
    if not manual:
        eligible = (c for c in candidates if subtitles.cues(data["segments"], c))
        clips = list(islice(eligible, config.count))
        extensions = refinement.extensions(data, clips, timeline) if config.refine else {}

    with factory.begin() as db:
        item = db.get(WorkItem, item_id)
        project = db.get(Project, item.project_id)
        main.highlight_source(project, revision)
        db.merge(MomentAnalysis(project_id=project.id, revision=revision,
                               channels=scan["channels"], clips=compact))
        item.state = "done"
        item.finished = time.time()
        if manual:
            return
        if clips:
            db.merge(HighlightSelection(project_id=project.id, revision=revision,
                                        clip_ids=[clip["id"] for clip in clips]))
        plan = config.render_plan or batch_render.Plan()
        for rank, clip in enumerate(clips, 1):
            options = dict(clip_id=clip["id"], revision=revision, requested=config.count,
                           **plan.options(rank, config.layout, config.captions),
                           refine=config.refine, extension=extensions.get(clip["id"]),
                           batch=item.id, rank=rank, potential=clip["potential"],
                           story=clip["story"], start=clip["start"], end=clip["end"])
            job_queue.enqueue(db, project, "render", options, clip["end"] - clip["start"])
        item.options = dict(item.options, found=len(clips))
