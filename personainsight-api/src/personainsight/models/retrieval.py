"""Validated options shared by MCP, the agent and the site API."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from personainsight.models.registry import PROFILE_TYPES

Group = Literal["day", "week", "topic"]
Sort = Literal["relevance", "popularity"]
Weight = Annotated[float, Field(ge=0, le=10, allow_inf_nan=False)]
Weights = Annotated[dict[str, Weight], Field(max_length=32)]
OutputField = Literal[
    "kind",
    "field",
    "refs",
    "text",
    "memory_id",
    "score",
    "quotes",
    "temporal",
    "evidence_start_at",
    "evidence_end_at",
    "document_id",
    "occurred_at",
    "source_type",
    "article_id",
    "title_at_event",
    "status",
    "source_name",
    "source_code",
    "topic",
    "model_key",
    "profile_type",
    "observation_direction",
    "sources",
    "popularity",
]
Fields = Annotated[list[OutputField], Field(min_length=1, max_length=32)]


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: date
    end: date

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError("结束日期应晚于开始日期")
        return self


Periods = Annotated[list[Period], Field(min_length=1, max_length=12)]


class Match(BaseModel):
    model_config = ConfigDict(extra="forbid")
    knowledge_level: Literal["fact", "memory", "observation", "profile"] | None = None
    source_type: str | None = None
    source_name: str | None = None
    source_code: str | None = None
    document_id: str | None = None
    article_id: str | None = None
    topic: str | None = None
    observation_direction: str | None = None
    model_key: Literal[tuple(PROFILE_TYPES)] | None = None
    profile_type: str | None = None
    status: Literal["active", "expired", "review", "ended", "superseded"] | None = None

    @model_validator(mode="after")
    def valid_values(self):
        if any(
            v.strip() in ("", "*")
            for v in self.model_dump(
                include=set(Match.model_fields), exclude_none=True
            ).values()
        ):
            raise ValueError("无效过滤值")
        return self


class Logic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    OR: list[Match] | None = Field(default=None, min_length=1, max_length=16)
    IN: dict[str, Annotated[list[str], Field(min_length=1, max_length=50)]] | None = (
        Field(default=None, min_length=1, max_length=12)
    )
    NOT: Match | None = None

    @model_validator(mode="after")
    def validate_logic(self):
        for branch in [*(self.OR or []), self.NOT]:
            if branch is not None and not branch.model_dump(exclude_none=True):
                raise ValueError("组合过滤条件不能为空")
        for key, values in (self.IN or {}).items():
            for value in values:
                Match.model_validate({key: value})
        return self


class Filters(Match, Logic):
    event_date: date | None = None

    def terms(self):
        return self.model_dump(include=set(Match.model_fields), exclude_none=True)

    def logic(self):
        return Logic.model_validate(
            self.model_dump(include=set(Logic.model_fields), exclude_none=True)
        )


class QueryFilters(Filters):
    """Only exact queries can address a published row by ID."""

    memory_id: str | None = Field(
        default=None, min_length=1, max_length=128, pattern=r"^\S+$"
    )
