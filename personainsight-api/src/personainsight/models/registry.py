"""Load a single validated business taxonomy for the service and workers."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StringConstraints

from personainsight.core.config import ROOT, digest

Code = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]


class Definition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    code: Code
    name: str = Field(min_length=1)
    enabled: bool = True


class Source(Definition):
    id: PositiveInt
    groups: list[Code]
    sample_limit: PositiveInt | None = 4
    sample_chars: PositiveInt | None = None
    ttl_days: PositiveInt | None
    half_life: PositiveInt | None = None
    state_key: str | None = None
    feed_type: int | None = Field(default=None, ge=1, le=11)


class Observation(Definition):
    group: Code
    calculator: Code
    sources: list[Code] = Field(min_length=1)
    auxiliary: list[Code] = Field(default_factory=list)
    version: PositiveInt
    parameters: dict[str, PositiveInt | str] = Field(default_factory=dict)


class Profile(Definition):
    profile_type: Code
    prompt: str | None = Field(default=None, min_length=1)
    rule: str
    observations: list[Code]
    sources: list[Code] = Field(default_factory=list)
    generator: Literal["identity", "interests", "compose"] = "compose"
    max_chars: PositiveInt
    version: PositiveInt


INTEREST_INPUTS = {
    "browse",
    "favorite",
    "follow_academic",
    "follow_tech",
    "relation",
    "subscribe",
    "question",
}
PROMPT = {"prompt", "max_chars"}
PARAMS = {
    "technical_interest": PROMPT
    | {"window_days", "min_browse_days", "top_k", "min_events"},
    "content_preference": PROMPT
    | {"min_articles", "min_active_days", "min_reading_articles"},
    "experience": PROMPT,
    "cooperation": PROMPT,
    "achievement": PROMPT,
    "responsibility": PROMPT,
    "task": PROMPT,
    "interaction_preference": PROMPT,
    "active_days": {"window_days", "min_active_days"},
}


def load(folder: Path):
    def read(key, cls):
        raw = yaml.safe_load((folder / f"{key}.yaml").read_text(encoding="utf-8"))
        rows = [cls.model_validate(x) for x in raw[key]]
        for field in (
            "code",
            "name",
            *({"sources": ["id"], "profiles": ["profile_type"]}.get(key, [])),
        ):
            if len({getattr(x, field) for x in rows}) != len(rows):
                raise ValueError(f"{key} 重复 {field}")
        return raw.get("groups", {}), {x.code: x for x in rows}

    _, sources = read("sources", Source)
    groups, observations = read("observations", Observation)
    _, profiles = read("profiles", Profile)
    for group in groups.values():
        if not group.get("name") or not group.get("rule"):
            raise ValueError("观察分组缺少说明")
    if set(sources) & {"identity", "relation"} or any(
        set(s.groups) - groups.keys() for s in sources.values()
    ):
        raise ValueError("无效来源或分组")
    known = {*sources, "identity", "relation"}
    for o in observations.values():
        key = o.calculator
        if (
            o.group not in groups
            or set(o.sources) - known
            or len(set(o.sources)) != len(o.sources)
        ):
            raise ValueError(f"无效观察依赖 {o.code}")
        if key not in PARAMS or not set(o.auxiliary) < set(o.sources):
            raise ValueError(f"无效计算器或辅助来源 {o.code}")
        if "prompt" in PARAMS[key] and set(o.sources) - sources.keys():
            raise ValueError(f"无效观察来源 {o.code}")
        if set(o.parameters) != PARAMS.get(key, set()) or any(
            (not isinstance(v, str) or not v.strip())
            if k == "prompt"
            else type(v) is not int
            for k, v in o.parameters.items()
        ):
            raise ValueError(f"无效计算参数 {o.code}")
        if any(o.group not in sources[k].groups for k in o.sources if k in sources):
            raise ValueError(f"来源超出分组 {o.code}")
    if (
        "technical_interest" not in observations
        or observations["technical_interest"].calculator != "technical_interest"
    ):
        raise ValueError(
            "直接兴趣信号需要 technical_interest 定义，可通过 enabled 停用"
        )
    for calculator in ("task", "interaction_preference", "technical_interest"):
        if sum(o.calculator == calculator for o in observations.values()) > 1:
            raise ValueError(f"重复的专用计算器 {calculator}")
    for p in profiles.values():
        direct = {
            "identity": ["identity"],
            "interests": INTEREST_INPUTS,
            "compose": [],
        }
        if (
            set(p.observations) - observations.keys()
            or set(p.sources) != set(direct[p.generator])
            or len(set(p.observations)) != len(p.observations)
            or not (p.sources or p.observations)
        ):
            raise ValueError(f"无效画像依赖 {p.code}")
    return sources, groups, observations, profiles


SOURCES, GROUP_DEFS, OBSERVATIONS, PROFILES = load(ROOT / "config/memory")
BY_NAME = {s.name: s for s in SOURCES.values()}
PROFILE_TYPES = {k: p.profile_type for k, p in PROFILES.items() if p.enabled}
CONFIG_VERSION = digest(
    [
        [r.model_dump() for r in values.values()]
        for values in (SOURCES, OBSERVATIONS, PROFILES)
    ]
)
