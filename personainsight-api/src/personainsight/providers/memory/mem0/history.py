"""History and recent messages for the pinned Mem0 SDK."""

from datetime import UTC, datetime
from uuid import uuid4

from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values

HISTORY_URI = "opengauss://mem0/history"
FIELDS = (
    "memory_id",
    "old_memory",
    "new_memory",
    "event",
    "created_at",
    "updated_at",
    "is_deleted",
    "actor_id",
    "role",
)


class OpenGaussHistory:
    def __init__(self, path):
        if path != HISTORY_URI:
            raise ValueError("Expected the managed openGauss history store")

    def add_history(self, memory_id, old_memory, new_memory, event, **kwargs):
        self.batch_add_history(
            [
                dict(
                    memory_id=memory_id,
                    old_memory=old_memory,
                    new_memory=new_memory,
                    event=event,
                    **kwargs,
                )
            ]
        )

    def batch_add_history(self, records):
        with transaction() as cur:
            execute_values(
                cur,
                f"INSERT INTO spark_persona_core_memory_history(id,{','.join(FIELDS)}) VALUES %s",
                [
                    (
                        str(uuid4()),
                        *(
                            int(r.get(k, 0)) if k == "is_deleted" else r.get(k)
                            for k in FIELDS
                        ),
                    )
                    for r in records
                ],
            )

    def get_history(self, memory_id):
        with transaction() as cur:
            cur.execute(
                f"""SELECT id,{",".join(FIELDS)} FROM spark_persona_core_memory_history WHERE memory_id=%s
                ORDER BY created_at NULLS FIRST, updated_at NULLS FIRST, ordinal""",
                (memory_id,),
            )
            return [
                dict(zip(("id", *FIELDS), row), is_deleted=bool(row[7])) for row in cur
            ]

    def save_messages(self, messages, session_scope):
        if not messages:
            return
        with transaction() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(2012, hashtext(%s))", (session_scope,)
            )
            now = datetime.now(UTC).isoformat()
            execute_values(
                cur,
                "INSERT INTO spark_persona_core_memory_message(id,session_scope,role,content,name,created_at) VALUES %s",
                [
                    (
                        str(uuid4()),
                        session_scope,
                        m.get("role"),
                        m.get("content"),
                        m.get("name"),
                        now,
                    )
                    for m in messages
                ],
            )
            cur.execute(
                """DELETE FROM spark_persona_core_memory_message WHERE session_scope=%s AND id NOT IN
                (SELECT id FROM spark_persona_core_memory_message WHERE session_scope=%s ORDER BY ordinal DESC LIMIT 10)""",
                (session_scope, session_scope),
            )

    def get_last_messages(self, session_scope, limit=10):
        with transaction() as cur:
            cur.execute(
                """SELECT role,content,name,created_at FROM spark_persona_core_memory_message
                WHERE session_scope=%s ORDER BY ordinal DESC LIMIT %s""",
                (session_scope, limit),
            )
            return [
                dict(zip(("role", "content", "name", "created_at"), row))
                for row in reversed(cur.fetchall())
            ]

    def purge_history(self, memory_id):
        with transaction() as cur:
            cur.execute(
                "DELETE FROM spark_persona_core_memory_history WHERE memory_id=%s",
                (memory_id,),
            )

    def clear_session(self, scope):
        with transaction() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(2012, hashtext(%s))", (scope,))
            cur.execute(
                "DELETE FROM spark_persona_core_memory_message WHERE session_scope=%s",
                (scope,),
            )

    def reset(self):
        with transaction() as cur:
            cur.execute("DELETE FROM spark_persona_core_memory_history")
            cur.execute("DELETE FROM spark_persona_core_memory_message")

    def close(self):
        # Connections are scoped to individual transactions.
        pass


def register():
    # Mem0 2.2.1 resolves this name in both Memory.__init__ and Memory.reset.
    from mem0.memory import main

    main.SQLiteManager = OpenGaussHistory
