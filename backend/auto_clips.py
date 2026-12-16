"""Create independent vertical exports from one immutable transcript revision."""

import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from database_models import HighlightSelection, Project, WorkItem
import highlights
import subtitles
import vertical


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    count: int = Field(default=3, ge=1, le=highlights.MAX_CLIPS, strict=True)
    layout: Literal["portrait", "gaming"] = "portrait"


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
        job_queue.enqueue(db, project, "select", {"automatic": settings}, 1)


def select_clips(factory, item_id):
    """Commit selection, all render requests and completion together, or none."""
    import job_queue
    import main

    with factory.begin() as db:
        item = db.get(WorkItem, item_id)
        project = db.get(Project, item.project_id)
        data, revision = main.highlight_source(project, item.options.get("revision"))
        config = Settings(**item.options["automatic"])
        ranked = sorted(highlights.candidates(data),
                        key=lambda c: (-c["potential"]["score"], c["start"]))
        clips = [c for c in ranked if subtitles.cues(data["segments"], c)][:config.count]
        if clips:
            db.merge(HighlightSelection(project_id=project.id, revision=revision,
                                        clip_ids=[clip["id"] for clip in clips]))
        settings = vertical.Settings(layout=config.layout, auto=True, full_game=True, burn=True)
        for rank, clip in enumerate(clips, 1):
            options = dict(clip_id=clip["id"], revision=revision, settings=settings.model_dump(),
                           batch=item.id, rank=rank, potential=clip["potential"],
                           start=clip["start"], end=clip["end"])
            job_queue.enqueue(db, project, "render", options, clip["end"] - clip["start"])
        item.options = dict(item.options, found=len(clips))
        item.state = "done"
        item.finished = time.time()
