"""Public read contract for one extended business user."""

from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from personainsight.models.registry import SOURCES

Dimension = Literal["raw_data", "panorama", "memories", "observations", "profiles"]
Uid = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{1,19}$")]
Cursor = Annotated[str, Field(min_length=1, max_length=128)]
State = Literal["active", "expired", "review", "ended", "superseded"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page(Input):
    limit: int = Field(20, ge=1, le=100, strict=True)
    cursor: Cursor | None = None


class Sources(Input):
    source_codes: list[str] | None = Field(None, min_length=1, max_length=50)

    @model_validator(mode="after")
    def known_sources(self) -> Self:
        if set(self.source_codes or []) - SOURCES.keys() - {"identity", "relation"}:
            raise ValueError("未知来源分类")
        return self


class RawOptions(Page, Sources):
    start: date | None = None
    end: date | None = None
    state: State | None = None

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.start and self.end and self.start >= self.end:
            raise ValueError("end 必须晚于 start")
        return self


class PanoramaOptions(Sources):
    limit: int = Field(10, ge=1, le=50, strict=True)
    cursors: dict[str, Cursor] = Field(default_factory=dict, max_length=50)

    @model_validator(mode="after")
    def validate_cursors(self) -> Self:
        if self.cursors.keys() - set(self.source_codes or [*SOURCES, "relation"]):
            raise ValueError("游标与来源分类不匹配")
        return self


class ObservationOptions(Page):
    group: str | None = None
    direction: str | None = None
    topic: str | None = None
    cross_article: bool | None = None
    min_evidence: int = Field(0, ge=0)
    updated_since: date | None = None


class Options(Input):
    raw_data: RawOptions = Field(default_factory=RawOptions)
    panorama: PanoramaOptions = Field(default_factory=PanoramaOptions)
    memories: Page = Field(default_factory=Page)
    observations: ObservationOptions = Field(default_factory=ObservationOptions)


class Query(Input):
    uid: Uid | None = None
    w3id: str | None = Field(
        None, min_length=1, max_length=128, pattern=r"^[^\s\x00]+$"
    )
    include: list[Dimension] = Field(
        default_factory=lambda: ["panorama", "memories", "observations", "profiles"],
        min_length=1,
        max_length=5,
    )
    options: Options = Field(default_factory=Options)
    expand_evidence: bool = Field(False, strict=True)

    @model_validator(mode="after")
    def validate_query(self) -> Self:
        if (self.uid is None) == (self.w3id is None):
            raise ValueError("uid 和 w3id 必须且只能提供一个")
        if len(set(self.include)) != len(self.include):
            raise ValueError("include 不能重复")
        if self.options.model_fields_set - set(self.include):
            raise ValueError("options 必须对应请求的维度")
        return self


class Pagination(BaseModel):
    limit: int
    has_more: bool
    next_cursor: str | None


class Record(BaseModel):
    id: str
    source_code: str
    source_name: str
    occurred_at: datetime | None
    state: State
    expires_at: datetime | None
    body: dict


class RawData(BaseModel):
    status: Literal["ready"]
    total: int
    active_count: int
    items: list[Record]
    pagination: Pagination


class Value(BaseModel):
    source_id: str
    value: dict
    occurred_at: datetime | None
    expires_at: datetime | None


class Validity(BaseModel):
    type: Literal["ttl", "review", "explicit", "until_changed"]
    ttl_days: int | None
    next_expiration_at: datetime | None


class Group(BaseModel):
    code: str
    name: str
    active_count: int
    validity: Validity
    items: list[Value]
    pagination: Pagination


class Summary(BaseModel):
    active_dimensions: int
    active_records: int
    next_expiration_at: datetime | None


class Panorama(BaseModel):
    status: Literal["ready"]
    identity: dict[str, str]
    summary: Summary
    dimensions: list[Group]


class Evidence(BaseModel):
    count: int
    source_ids: list[str]
    has_more: bool
    sources: dict[str, dict] | None = None


class Claim(BaseModel):
    id: str
    text: str
    updated_at: datetime
    evidence: Evidence
    evidence_count: int
    topic: str | None = None
    type: str | None = None
    extraction: str | None = None
    group: str | None = None
    direction: str | None = None
    direction_name: str | None = None
    article_count: int | None = None
    cross_article: bool | None = None
    profile_type: str | None = None
    model_key: str | None = None
    name: str | None = None


class Claims(BaseModel):
    status: Literal["ready", "pending", "stale", "failed"]
    items: list[Claim]
    total: int | None = None
    pagination: Pagination | None = None


class Data(BaseModel):
    raw_data: RawData | None = None
    panorama: Panorama | None = None
    memories: Claims | None = None
    observations: Claims | None = None
    profiles: Claims | None = None


class Snapshot(BaseModel):
    version: str
    is_current: bool
    sync_status: str
    published_at: datetime | None


class Result(BaseModel):
    request_id: str
    status: Literal["success", "partial"]
    as_of: datetime
    user: dict[str, str]
    snapshot: Snapshot
    data: Data
