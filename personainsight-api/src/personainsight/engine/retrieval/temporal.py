"""Shared date boundaries and explicit, model-selected recency controls."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from personainsight.models.retrieval import Logic, Sort, Weights

Mode = Literal["semantic", "balanced", "recent"]
DEFAULTS = {"semantic": (0.0, 14), "balanced": (0.3, 14), "recent": (0.7, 7)}


class SearchTime(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    as_of: date
    logic: Logic | None = None
    min_score: float = Field(default=0, ge=0, le=1)
    behavior_weights: Weights | None = None
    sort_by: Sort = "relevance"
    start: date | None = None
    end: date | None = None
    temporal_mode: Mode = "semantic"
    half_life_days: int | None = Field(default=None, ge=1, le=3650)
    time_weight: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_options(self):
        if self.start and self.end and self.start >= self.end:
            raise ValueError("结束日期应晚于开始日期")
        if self.temporal_mode == "semantic" and self.time_weight:
            raise ValueError("无效参数，正时间权重请选 balanced 或 recent")
        return self

    @property
    def weight(self):
        return (
            DEFAULTS[self.temporal_mode][0]
            if self.time_weight is None
            else self.time_weight
        )

    @property
    def half_life(self):
        return self.half_life_days or DEFAULTS[self.temporal_mode][1]

    @property
    def rerank(self):
        return bool(
            self.weight or self.behavior_weights or self.sort_by == "popularity"
        )

    def rank(self, rows, popularity=None):
        rows[:] = [row for row in rows if row["score"] >= self.min_score]
        for row in rows:
            meta = row.get("metadata") or {}
            when = meta.get("occurred_at") or meta.get("evidence_end_at")
            age = (
                max(0, (self.as_of - date.fromisoformat(when[:10])).days)
                if when
                else None
            )
            factor = (
                1.0
                if age is None
                else (1 - self.weight) + self.weight * 2 ** (-age / self.half_life)
            )
            row["temporal"] = {
                "mode": self.temporal_mode,
                "as_of": self.as_of.isoformat(),
                "reference_at": when,
                "age_days": age,
                "time_weight": self.weight,
                "half_life_days": self.half_life,
                "base_score": row["score"],
                "factor": factor,
            }
            multiplier = (self.behavior_weights or {}).get(meta.get("source_type"), 1.0)
            if self.behavior_weights:
                row["temporal"]["behavior_weight"] = multiplier
            row["score"] *= factor * multiplier
            if self.sort_by == "popularity":
                row["popularity"] = (popularity or {}).get(meta.get("article_id"), 0)
        if self.rerank:
            rows.sort(key=lambda r: (r.get("popularity", 0), r["score"]), reverse=True)
