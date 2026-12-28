"""Shared environment, subject validation and serialization."""

import json
import math
import os
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values, load_dotenv

ROOT = Path(
    os.environ.get("PERSONA_ROOT")
    or next(
        (
            p
            for p in Path(__file__).resolve().parents
            if (p / "config/schedule.yaml").is_file()
        ),
        Path.cwd(),
    )
).resolve()
load_dotenv(ROOT / ".env", override=False)
# Only use database defaults from the template. Never import sample credentials.
if (ROOT / ".env.example").is_file():
    _defaults = dotenv_values(ROOT / ".env.example", interpolate=False)
    for _key in (
        "MEM0_DB_NAME",
        "MEM0_DB_USER",
        "MEM0_DB_SCHEMA",
        "MEM0_SPARK_SCHEMA",
        "MEM0_DB_PORT",
        "MEM0_DB_TIMEOUT",
    ):
        if _defaults.get(_key):
            os.environ.setdefault(_key, _defaults[_key])
TZ = ZoneInfo("Asia/Shanghai")
DEMO_DATASETS = ROOT / "example/datasets"
DEMO = os.getenv("PERSONA_DEMO") == "1" and (DEMO_DATASETS / "fixtures").is_dir()
ACCOUNTS = {"zhang": "100001", "yi": "100002"} if DEMO else {}
DEFAULT_USER = "zhang" if DEMO else ""


def valid_subject(user, dataset):
    return dataset in ("baseline", "extended") and (
        user in ACCOUNTS
        or (
            dataset == "extended"
            and user.isascii()
            and user.isdecimal()
            and len(user) <= 19
        )
    )


def number(key, default, maximum=65535):
    value = os.getenv(key, str(default))
    if not value.isdecimal() or not 1 <= int(value) <= maximum:
        raise ValueError(f"{key} 必须为 1–{maximum} 的整数")
    return int(value)


def seconds(key, default):
    value = float(os.getenv(key, str(default)))
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{key} 必须为正数")
    return value


def timestamp(value):
    dt = datetime.fromisoformat(value)
    if not dt.tzinfo:
        raise ValueError("时间必须包含时区")
    return dt.astimezone(TZ)


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def configure(*, agent_only=False):
    extra = os.getenv("MEM0_ENV_FILE")
    if extra:
        path = ROOT / extra
        if not path.is_file():
            raise FileNotFoundError(path)
        for k, v in dotenv_values(path).items():
            if (
                (
                    k.startswith(("LLM_", "EMBEDDING_", "TAVILY_"))
                    or k == "VECTOR_DIMENSION"
                )
                and v
                and not os.getenv(k)
            ):
                os.environ[k] = v
    if not os.getenv("TAVILY_API_KEY") and os.getenv("TAVILY_ENV_FILE"):
        key = dotenv_values(ROOT / os.environ["TAVILY_ENV_FILE"]).get("TAVILY_API_KEY")
        if key:
            os.environ["TAVILY_API_KEY"] = key
    number("VECTOR_DIMENSION", 1024)
    for key, default in (
        ("LLM_TIMEOUT", 180),
        ("TAVILY_TIMEOUT", 25),
        ("MEM0_API_TIMEOUT", 180),
    ):
        seconds(key, default)
    os.environ["MEM0_TELEMETRY"] = "false"
    required = ["LLM_MODEL", "LLM_BASE_URL", "LLM_API_KEY"]
    if not agent_only:
        required.append("EMBEDDING_MODEL")
    for k in required:
        if not os.getenv(k):
            raise ValueError("缺少配置 " + k)


def data_dir():
    path = ROOT / os.getenv("MEM0_DATA_DIR", ".demo-data")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path
