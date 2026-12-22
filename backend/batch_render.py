"""Shared render policy for selected intervals and automatically ranked clips."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

import clip_effects
from motion_planner import Automation
import subtitles
import vertical

MAX_RENDER = 10


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    economy: bool = Field(default=False, strict=True)
    fast_encode: bool = Field(default=False, strict=True)
    caption_mode: Literal["auto", "add", "source"] = "add"
    resolution: vertical.Resolution = 720
    effects: clip_effects.Preset = Field(default_factory=clip_effects.Preset)
    motion: Automation | None = None
    motions: list[Automation | Literal["off"] | None] = Field(default_factory=list, max_length=MAX_RENDER)
    templates: list[subtitles.Options | None] = Field(default_factory=list, max_length=MAX_RENDER)

    def check_count(self, count):
        if max(len(self.templates), len(self.motions)) > count:
            raise ValueError("Nomor klip untuk template melebihi jumlah klip.")

    def options(self, rank, layout, default):
        # Rank is the initial selection order, independent of post-render quality.
        override = self.templates[rank - 1] if rank <= len(self.templates) else None
        captions = override or default or subtitles.Options()
        motion = self.motions[rank - 1] if rank <= len(self.motions) else None
        motion = motion or self.motion
        graphics = dict(automatic=motion) if isinstance(motion, Automation) else None
        settings = vertical.Settings(layout=layout, fast_encode=self.fast_encode, resolution=self.resolution, graphics=graphics,
                                     burn=self.caption_mode != "source", detect_embedded=self.caption_mode == "auto",
                                     effects=self.effects.model_dump(), **captions.model_dump())
        return dict(settings=settings.model_dump(), economy=self.economy,
                    custom_template=override is not None)
