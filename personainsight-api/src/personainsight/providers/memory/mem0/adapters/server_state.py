"""Application state for the local openGauss deployment."""

import json
from copy import deepcopy
from threading import RLock

from db import Base, engine
from mem0 import Memory
from models import Settings

from personainsight.core.resources import flag
from personainsight.migrations.spark_tables import ADMIN, OLD_NAMES
from personainsight.providers.memory.mem0.site_config import configuration

# Keep the upstream metadata keys for ForeignKey("users.id") resolution.
# SQLAlchemy renders Table.name for DDL and ORM queries.
for logical_name in ADMIN:
    Base.metadata.tables[logical_name].name = OLD_NAMES[logical_name]

EDITABLE_SETTINGS = {"version", "custom_instructions"}
if flag("MEM0_ALLOW_MODEL_OVERRIDES", False):
    EDITABLE_SETTINGS.update({"llm", "embedder"})
_lock = RLock()


def set_session_factory(factory):
    global _sessions
    _sessions = factory


def _configured(overrides):
    config = configuration()
    for key in EDITABLE_SETTINGS & overrides.keys():
        if key in ("llm", "embedder"):
            config[key]["config"].update(overrides[key].get("config", {}))
        else:
            config[key] = overrides[key]
    return config


def initialize_admin():
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS spark_persona_console_auth_account_single_role_idx ON spark_persona_console_auth_account(role) WHERE role='admin'"
        )


def initialize_state(default_config):
    global _config, _memory, _overrides
    initialize_admin()
    with _sessions() as session:
        row = session.get(Settings, "config_overrides")
        _overrides = json.loads(row.value) if row else {}
    _config = _configured(_overrides)
    _memory = Memory.from_config(_config)


def update_config(updates):
    global _config, _memory, _overrides
    if updates.keys() - EDITABLE_SETTINGS:
        raise ValueError("Storage settings are managed on the server.")
    with _lock:
        saved = deepcopy(_overrides)
        for name, value in updates.items():
            if name in ("llm", "embedder"):
                saved.setdefault(name, {}).setdefault("config", {}).update(
                    value.get("config", {})
                )
            else:
                saved[name] = value
        config = _configured(saved)
        memory = Memory.from_config(config)
        with _sessions.begin() as session:
            session.merge(Settings(key="config_overrides", value=json.dumps(saved)))
        _config, _memory, _overrides = config, memory, saved
        return deepcopy(config)


def get_current_config():
    with _lock:
        return deepcopy(_config)


def get_memory_instance():
    with _lock:
        return _memory
