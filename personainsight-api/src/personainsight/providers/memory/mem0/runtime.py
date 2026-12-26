"""Process-local SDK state shared by CLI, tools and HTTP handlers."""

import json
import os
from copy import deepcopy
from threading import RLock

from personainsight.core.resources import flag
from personainsight.providers.memory.mem0.site_config import configuration
from personainsight.repositories.database import transaction

EDITABLE_SETTINGS = {"version", "custom_instructions"}
if flag("MEM0_ALLOW_MODEL_OVERRIDES", False):
    EDITABLE_SETTINGS.update({"llm", "embedder"})
_lock = RLock()
_memory = None
_pid = None


def _build(overrides):
    from mem0 import Memory

    from personainsight.providers.memory.mem0 import history
    from personainsight.providers.vector_store import register

    history.register()
    register()
    config = configuration()
    for key in EDITABLE_SETTINGS & overrides.keys():
        if key in ("llm", "embedder"):
            settings = dict(overrides[key].get("config", {}))
            if key == "embedder":
                # Older saved settings must not override the deployment's dimension policy.
                settings.pop("embedding_dims", None)
            config[key]["config"].update(settings)
        else:
            config[key] = overrides[key]
    return config, Memory.from_config(deepcopy(config))


def get_memory_instance():
    global _memory, _config, _overrides, _pid
    with _lock:
        if _memory is None or _pid != os.getpid():
            with transaction() as cur:
                cur.execute(
                    "SELECT value FROM spark_persona_core_system_config WHERE key='config_overrides'"
                )
                row = cur.fetchone()
            _overrides = json.loads(row[0]) if row else {}
            _config, _memory = _build(_overrides)
            _pid = os.getpid()
        return _memory


def get_current_config():
    with _lock:
        get_memory_instance()
        result = deepcopy(_config)
        for name in ("llm", "embedder"):
            settings = result[name]["config"]
            settings["credential_configured"] = bool(settings.pop("api_key", None))
        return result


def update_config(updates):
    global _memory, _config, _overrides
    if updates.keys() - EDITABLE_SETTINGS:
        raise ValueError("Unsupported setting")
    with _lock:
        get_memory_instance()
        saved = deepcopy(_overrides)
        for name, value in updates.items():
            if name in ("llm", "embedder"):
                saved.setdefault(name, {}).setdefault("config", {}).update(
                    value.get("config", {})
                )
            else:
                saved[name] = value
        config, memory = _build(saved)
        with transaction() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(2026,3)")
            cur.execute(
                "DELETE FROM spark_persona_core_system_config WHERE key='config_overrides'"
            )
            cur.execute(
                "INSERT INTO spark_persona_core_system_config(key,value,updated_at) VALUES('config_overrides',%s,current_timestamp)",
                (json.dumps(saved),),
            )
        _config, _memory, _overrides = config, memory, saved
