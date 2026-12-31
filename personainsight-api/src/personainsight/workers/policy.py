"""Validated scheduling policy. Local times use half-open intervals."""

import os
from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from personainsight.core.config import ROOT

Cap = Annotated[int, Field(ge=0, le=64)]
Mode = Literal["fast", "balanced", "offpeak", "bootstrap", "custom"]
LANES = ("realtime", "normal", "compensation", "initialization")


def minute(s):
    if len(s) != 5 or s[2] != ":":
        raise ValueError("时间格式必须为 HH:mm")
    if s == "24:00":
        return 1440
    t = datetime.strptime(s, "%H:%M")
    return t.hour * 60 + t.minute


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Window(Strict):
    days: list[Annotated[int, Field(ge=1, le=7)]] = Field(min_length=1)
    start: str
    end: str
    # Older windows specified a single concurrency limit.
    workers: int = Field(default=1, ge=1, le=64)
    concurrency: Cap
    enabled: bool = True

    @model_validator(mode="after")
    def capacity(self):
        if self.workers * self.concurrency > 64:
            raise ValueError("时段 Worker 数 × 单个 Worker 并发数不能超过 64")
        return self


class Plan(Strict):
    mode: Mode
    enabled: bool = True
    custom: list[Window] = Field(max_length=100)

    @model_validator(mode="after")
    def valid(self):
        slots = set()
        for w in self.custom:
            a, b = minute(w.start), minute(w.end)
            if a >= b:
                raise ValueError("窗口必须按自然日切分")
            if not w.enabled:
                continue
            for d in w.days:
                for i in range(a, b):
                    if (d, i) in slots:
                        raise ValueError("时间段重叠")
                    slots.add((d, i))
        return self


class Init(Plan):
    batch_id: str = Field(min_length=1, max_length=100)
    lookback_days: PositiveInt
    include_other_employees: bool


class Daily(Plan):
    scan_minutes: PositiveInt
    source_workers: int = Field(default=5, ge=1, le=64)
    users_per_worker: int = Field(default=100, ge=1, le=10000)
    recent_agent_hours: PositiveInt
    agent_boost: bool
    custom_merge_minutes: PositiveInt
    max_merge_minutes: PositiveInt


class Model(Strict):
    uid_limit_10m: PositiveInt = 300
    max_concurrency: Annotated[int, Field(ge=1, le=64)]
    hourly_limit: PositiveInt | None
    minute_limit: PositiveInt = 6
    token_budget_per_minute: PositiveInt = 120000
    peak_emergency_cap: Cap
    p0_wait_trigger_minutes: PositiveInt


class Preset(Strict):
    caps: list[Cap]
    weekend: Cap
    merge_minutes: PositiveInt = 120
    weekday_urgent_only: list[str] = []


class Scheduler(Strict):
    share_percent: dict[str, dict[str, PositiveInt]]
    deadlines_minutes: dict[str, PositiveInt | None]
    compensation_at_percent: int = Field(gt=0, lt=100)
    forecast_minutes: list[PositiveInt]
    retry_minutes: list[PositiveInt]
    reload_seconds: PositiveInt


RunMode = Literal["launch", "stable", "stop", "custom"]


class Settings(Strict):
    model: Model
    initialization: Init
    daily: Daily

    @model_validator(mode="after")
    def check_plans(self):
        if (
            self.initialization.mode not in ("bootstrap", "custom")
            or self.daily.mode == "bootstrap"
        ):
            raise ValueError("计划模式不匹配")
        return self


class Policy(Settings):
    timezone: str
    active_mode: RunMode | None = None
    mode_settings: dict[RunMode, Settings] = Field(default_factory=dict)

    scheduler: Scheduler
    boundaries: list[int]
    presets: dict[str, Preset]

    @property
    def stopped(self):
        return self.active_mode == "stop" or not (
            self.initialization.enabled or self.daily.enabled
        )

    @model_validator(mode="after")
    def valid(self):
        try:
            ZoneInfo(self.timezone)
        except KeyError as exc:
            raise ValueError("无效时区") from exc
        b = self.boundaries
        if not b or b != sorted(set(b)) or b[0] != 0 or b[-1] != 1440:
            raise ValueError("时段边界错误")
        for k in ("bootstrap", "fast", "balanced", "offpeak"):
            if k not in self.presets:
                raise ValueError("缺少内置模式")
            p = self.presets[k]
            if len(p.caps) != len(b) - 1:
                raise ValueError("并发数与时段不匹配")
            for s in p.weekday_urgent_only:
                a, z = map(minute, s.split("-"))
                if a >= z:
                    raise ValueError("高峰时段错误")
        for k in ("bootstrap", "daily"):
            weights = self.scheduler.share_percent.get(k, {})
            if set(weights) != set(LANES) or sum(weights.values()) != 100:
                raise ValueError("队列份额必须合计 100")
        for i in range(7):
            if f"P{i}" not in self.scheduler.deadlines_minutes or (
                not self.scheduler.deadlines_minutes[f"P{i}"] and i != 6
            ):
                raise ValueError("缺少时限")
        return self

    @property
    def model_plan(self):
        # Saved policies with only one enabled queue keep its existing schedule.
        return self.daily if self.daily.enabled else self.initialization

    def window(self, init, now):
        workers, concurrency, urgent = self.worker_limits(now)
        enabled = self.initialization.enabled if init else self.daily.enabled
        if not enabled or (init and urgent):
            return 0, False
        return workers * concurrency, urgent

    def worker_limits(self, now):
        plan = self.model_plan
        if self.stopped:
            return 1, 0, False
        t = now.astimezone(ZoneInfo(self.timezone))
        day, m = t.isoweekday(), t.hour * 60 + t.minute
        if plan.mode == "custom":
            return next(
                (
                    (w.workers, w.concurrency, False)
                    for w in plan.custom
                    if w.enabled
                    and day in w.days
                    and minute(w.start) <= m < minute(w.end)
                ),
                (1, 0, False),
            )
        p = self.presets[plan.mode]
        if day >= 6:
            return 1, p.weekend, False
        urgent = any(
            minute(s.split("-")[0]) <= m < minute(s.split("-")[1])
            for s in p.weekday_urgent_only
        )
        return (
            1,
            p.caps[next(i for i, end in enumerate(self.boundaries[1:]) if m < end)],
            urgent,
        )

    @property
    def merge(self):
        p = self.presets.get(self.daily.mode)
        return (
            min(
                self.daily.max_merge_minutes,
                p.merge_minutes if p else self.daily.custom_merge_minutes,
            )
            * 60
        )


def file_policy():
    raw = yaml.safe_load(
        (ROOT / os.getenv("SCHEDULE_CONFIG_FILE", "config/schedule.yaml")).read_text()
    )
    raw["boundaries"] = list(map(minute, raw["presets"].pop("weekday_boundaries")))
    return Policy.model_validate(raw)


ENV_FIELDS = [
    ("SYNC_UID_LIMIT_10M", "model", "uid_limit_10m"),
    ("MODEL_MAX_CONCURRENCY", "model", "max_concurrency"),
    ("MODEL_MINUTE_LIMIT", "model", "minute_limit"),
    ("MODEL_TOKEN_BUDGET_PER_MINUTE", "model", "token_budget_per_minute"),
    ("MODEL_HOURLY_LIMIT", "model", "hourly_limit"),
    ("INIT_SCHEDULE_MODE", "initialization", "mode"),
    ("INIT_ENABLED", "initialization", "enabled"),
    ("INIT_BATCH", "initialization", "batch_id"),
    ("DAILY_SCHEDULE_MODE", "daily", "mode"),
    ("DAILY_ENABLED", "daily", "enabled"),
    ("SCAN_INTERVAL_MINUTES", "daily", "scan_minutes"),
    ("CONFIG_RELOAD_SECONDS", "scheduler", "reload_seconds"),
]


def overrides():
    return [
        section + "." + key for env, section, key in ENV_FIELDS if env in os.environ
    ]


def effective(p):
    raw = p.model_dump()
    for env, section, key in ENV_FIELDS:
        if env in os.environ:
            raw[section][key] = os.environ[env]
    if p.active_mode == "stop":
        raw["initialization"]["enabled"] = raw["daily"]["enabled"] = False
    return Policy.model_validate(raw)


def load():
    return effective(file_policy())
