"""Shared render policy for selected intervals and automatically ranked clips."""

from pydantic import BaseModel, ConfigDict, Field

import clip_effects
import subtitles
import vertical

MAX_RENDER = 10


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    economy: bool = Field(default=False, strict=True)
    resolution: vertical.Resolution = 720
    effects: clip_effects.Preset = Field(default_factory=clip_effects.Preset)
    templates: list[subtitles.Options | None] = Field(default_factory=list, max_length=MAX_RENDER)

    def check_count(self, count):
        if len(self.templates) > count:
            raise ValueError("Nomor klip untuk template melebihi jumlah klip.")

    def options(self, rank, layout, default):
        # Rank is the initial selection order, independent of post-render quality.
        override = self.templates[rank - 1] if rank <= len(self.templates) else None
        captions = override or default or subtitles.Options()
        settings = vertical.Settings(layout=layout, resolution=self.resolution,
                                     effects=self.effects.model_dump(), **captions.model_dump())
        return dict(settings=settings.model_dump(), economy=self.economy,
                    custom_template=override is not None)
