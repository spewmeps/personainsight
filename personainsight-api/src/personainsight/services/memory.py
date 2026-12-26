"""Subject-scoped SDK operations for local execution and HTTP."""

from personainsight.providers.memory.mem0.runtime import get_memory_instance
from personainsight.providers.search import temporal_search
from personainsight.repositories.database import transaction


def add(**values):
    memory = get_memory_instance()
    if values.get("infer") is False:
        with transaction():
            return memory.add(**values)
    return memory.add(**values)


def search(query, filters, timing=None, **options):
    return temporal_search(get_memory_instance(), query, filters, options, timing)


def owned(mid, subject):
    row = get_memory_instance().get(mid)
    if not row or (subject is not None and row.get("user_id") != subject):
        raise KeyError("Memory not found")
    return row


def history(mid, subject):
    owned(mid, subject)
    return get_memory_instance().history(memory_id=mid)


def mutate(mid, subject, changes=None, *, publisher=False):
    memory = get_memory_instance()
    with transaction():
        row = owned(mid, subject)
        if not publisher and (row.get("metadata") or {}).get("write_key"):
            raise PermissionError("受管记忆需要通过来源更新或撤回")
        if changes is not None:
            return memory.update(memory_id=mid, **changes)
        memory.delete(memory_id=mid)
        memory.db.purge_history(mid)
        return {"message": "Memory deleted successfully"}


def clear_experiment(subject):
    import re

    from mem0.memory.main import _build_session_scope

    if not re.fullmatch("infer-[0-9a-f]{32}", subject):
        raise ValueError("Invalid experiment")
    get_memory_instance().db.clear_session(_build_session_scope({"user_id": subject}))
    return {"cleared": True}
