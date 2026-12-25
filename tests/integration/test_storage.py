"""Check openGauss writes in an isolated tenant without model calls."""

import os
from unittest.mock import patch
from uuid import uuid4

from personainsight.core.config import configure
from personainsight.providers.memory.mem0.history import HISTORY_URI, OpenGaussHistory
from personainsight.repositories.database import transaction
from personainsight.services.site import Site


def run():
    configure()
    token = uuid4().hex
    history = OpenGaussHistory(HISTORY_URI)
    with patch.dict(os.environ, MEM0_TENANT="storage-" + token):
        site = Site()
        other = Site()
    try:
        assert site.subject == other.subject
        job = site.job()
        assert job["state"] == "queued" and other.job() == job
        assert site.sync_status(job["version"])["priority"] == 1
        before = other.revision()
        message = {
            "session_id": token,
            "message_id": "1",
            "role": "user",
            "content": "存储验证",
            "consent": True,
            "occurred_at": "2026-12-20T12:00:00+08:00",
        }
        key = site.chat_id(message)
        try:
            with site.write():
                site.put(key, message)
                assert key not in other.visible()
                raise ValueError("rollback")
        except ValueError as exc:
            assert str(exc) == "rollback"
        assert other.revision() == before and key not in site.visible()
        assert site.ingest_message(message)["stored"]
        assert not other.ingest_message(message)["stored"]
        assert other.revision() > before and other.document(key) == message
        assert other.job()["version"] != job["version"]
        other.withdraw(key)
        assert key not in site.visible() and key in site.get("withdrawn")
        with other.write():
            other.changed()
        assert site.sync_status(site.version())["priority"] == 0
        history.add_history(token, None, "a", "ADD")
        history.batch_add_history(
            [
                {
                    "memory_id": token,
                    "event": "DELETE",
                    "old_memory": "a",
                    "is_deleted": 1,
                }
            ]
        )
        assert [r["is_deleted"] for r in history.get_history(token)] == [False, True]
        history.save_messages(
            [{"role": "user", "content": str(i)} for i in range(13)], token
        )
        assert [r["content"] for r in history.get_last_messages(token)] == list(
            map(str, range(3, 13))
        )
    finally:
        site.engine.close()
        other.engine.close()
        site.db.close()
        other.db.close()
        history.clear_session(token)
        history.purge_history(token)
        with transaction() as cur:
            for table in (
                "spark_persona_core_source_change_log",
                "spark_persona_core_sync_source_state",
                "spark_persona_core_sync_task",
                "spark_persona_core_source_record",
                "spark_persona_core_sync_pending_user",
                "spark_persona_core_sync_user_state",
                "spark_persona_core_source_revision",
            ):
                cur.execute(f"DELETE FROM {table} WHERE owner_id=%s", (site.owner,))
    assert not history.get_history(token) and not history.get_last_messages(token)
    print(
        "PASS site writes, rollback, deduplication, withdrawal, history and message retention"
    )


if __name__ == "__main__":
    run()
