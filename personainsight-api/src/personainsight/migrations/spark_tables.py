"""Version 3: rename owned relations in place, retaining OIDs and dependencies."""

import re

from psycopg2 import sql

ADMIN = ("users", "api_keys", "refresh_token_jtis", "settings", "request_logs")
HISTORY = ("history", "messages")
OLD_NAMES = {
    **{name: "spark_admin_" + name for name in ADMIN},
    **{name: "spark_memory_" + name for name in HISTORY},
    **{
        name: "spark_" + name
        for name in (
            "persona_migrations",
            "site_revision",
            "site_docs",
            "site_settings",
            "site_jobs",
            "site_pending",
            "site_change_log",
            "site_request_context",
            "site_request_payload",
            "memory_sync_state",
            "memory_compute_state",
            "memory_source_ref",
            "memory_delete_task",
            "memory_sync_audit",
            "profile_activity",
            "profile_batch",
            "profile_queue",
            "profile_execution",
            "profile_call",
            "profile_policy_revision",
            "profile_policy_runtime",
            "profile_lease",
            "legacy_history",
            "legacy_messages",
        )
    },
}


def rename_plan(tables):
    # Only upgrade a recognized PersonaInsight schema. Never claim generic tables
    # such as "users" on a fresh install or after a successful upgrade.
    if (
        "persona_migrations" not in tables
        and not {"site_revision", "site_docs"} <= tables
    ):
        return {}
    plan = {name: new for name, new in OLD_NAMES.items() if name in tables}
    for name in tables:
        if re.fullmatch(r"mem0_site_[a-f0-9]{12}(_entities)?", name):
            plan[name] = "spark_" + name
    conflicts = tables.intersection(plan.values())
    if conflicts:
        raise RuntimeError("新旧表名冲突，已取消迁移：" + ", ".join(sorted(conflicts)))
    return plan


def rename_tables(cur):
    cur.execute("SELECT current_schema()")
    schema = cur.fetchone()[0]
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname=%s", (schema,))
    for old, new in rename_plan({row[0] for row in cur.fetchall()}).items():
        cur.execute(
            sql.SQL("ALTER TABLE {}.{} RENAME TO {}").format(
                sql.Identifier(schema), sql.Identifier(old), sql.Identifier(new)
            )
        )
