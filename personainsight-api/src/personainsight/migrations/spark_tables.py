"""Version 4: rename owned relations in place, retaining OIDs and dependencies."""

import re

from personainsight.repositories.db_driver import sql_module

ADMIN = ("users", "api_keys", "refresh_token_jtis", "settings", "request_logs")
HISTORY = ("history", "messages")
V3_NAMES = {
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


V4_NAMES = {
    "spark_admin_users": "spark_persona_console_auth_account",
    "spark_admin_api_keys": "spark_persona_core_auth_api_key",
    "spark_admin_refresh_token_jtis": "spark_persona_console_auth_refresh_token",
    "spark_admin_settings": "spark_persona_core_system_config",
    "spark_admin_request_logs": "spark_persona_core_audit_request_log",
    "spark_memory_history": "spark_persona_core_memory_history",
    "spark_memory_messages": "spark_persona_core_memory_message",
    "spark_persona_migrations": "spark_persona_core_schema_version",
    "spark_site_revision": "spark_persona_core_source_revision",
    "spark_site_docs": "spark_persona_core_source_record",
    "spark_site_settings": "spark_persona_core_sync_user_state",
    "spark_site_jobs": "spark_persona_core_sync_task",
    "spark_site_pending": "spark_persona_core_sync_pending_user",
    "spark_site_change_log": "spark_persona_core_source_change_log",
    "spark_site_request_context": "spark_persona_core_audit_request_context",
    "spark_site_request_payload": "spark_persona_core_audit_request_payload",
    "spark_memory_sync_state": "spark_persona_core_sync_source_state",
    "spark_memory_compute_state": "spark_persona_core_profile_compute_state",
    "spark_memory_source_ref": "spark_persona_core_memory_source_ref",
    "spark_memory_delete_task": "spark_persona_core_memory_delete_task",
    "spark_memory_sync_audit": "spark_persona_core_sync_audit_log",
    "spark_profile_activity": "spark_persona_core_profile_user_activity",
    "spark_profile_batch": "spark_persona_core_schedule_batch",
    "spark_profile_queue": "spark_persona_core_schedule_queue",
    "spark_profile_execution": "spark_persona_core_schedule_execution",
    "spark_profile_call": "spark_persona_core_schedule_model_call",
    "spark_profile_policy_revision": "spark_persona_core_schedule_policy_revision",
    "spark_profile_policy_runtime": "spark_persona_core_schedule_policy_runtime",
    "spark_profile_lease": "spark_persona_core_schedule_lease",
    "spark_legacy_history": "spark_persona_core_archive_history",
    "spark_legacy_messages": "spark_persona_core_archive_messages",
}
OLD_NAMES = {key: V4_NAMES[value] for key, value in V3_NAMES.items()}
COLUMN_NAMES = {
    "accessed": "accessed_at",
    "attempt": "attempt_count",
    "batch": "batch_id",
    "calls": "model_call_count",
    "consumed": "consumed_at",
    "due": "due_at",
    "error": "error_message",
    "expires": "expires_at",
    "failures": "failure_count",
    "finished": "finished_at",
    "first_seen": "first_seen_at",
    "last_seen": "last_seen_at",
    "level_no": "priority_level",
    "next_retry": "next_retry_at",
    "ready": "ready_at",
    "started": "started_at",
    "tenant": "tenant_id",
    "uid": "user_id",
}
INDEX_NAMES = {
    "audit_by_owner": "spark_persona_core_sync_audit_log_owner_idx",
    "audit_by_time": "spark_persona_core_sync_audit_log_owner_time_idx",
    "change_by_owner": "spark_persona_core_source_change_log_event_idx",
    "changes_by_time": "spark_persona_core_source_change_log_owner_time_idx",
    "history_by_memory": "spark_persona_core_memory_history_memory_idx",
    "ix_users_email": "spark_persona_console_auth_account_email_idx",
    "memory_compute_due": "spark_persona_core_profile_compute_state_due_idx",
    "messages_by_session": "spark_persona_core_memory_message_session_idx",
    "only_admin": "spark_persona_console_auth_account_single_role_idx",
    "profile_batch_runs": "spark_persona_core_schedule_execution_batch_idx",
    "profile_call_time": "spark_persona_core_schedule_model_call_time_idx",
    "profile_dirty_agent": "spark_persona_core_profile_user_activity_dirty_idx",
    "profile_due": "spark_persona_core_schedule_queue_due_idx",
    "profile_expiry": "spark_persona_core_schedule_lease_expiry_idx",
    "profile_init_order": "spark_persona_core_schedule_queue_init_idx",
    "profile_p0_service": "spark_persona_core_schedule_execution_p0_idx",
    "profile_runs": "spark_persona_core_schedule_execution_runs_idx",
    "profile_user_runs": "spark_persona_core_schedule_execution_user_idx",
    "ref_by_memory": "spark_persona_core_memory_source_ref_memory_idx",
    "site_request_by_task": "spark_persona_core_audit_request_context_task_idx",
    "site_request_by_user": "spark_persona_core_audit_request_context_subject_idx",
}


def rename_plan(tables):
    legacy = "persona_migrations" in tables or {"site_revision", "site_docs"} <= tables
    v3 = "spark_persona_migrations" in tables
    if not (legacy or v3):
        return {}
    if legacy and v3:
        raise RuntimeError("新旧表名冲突，已取消迁移：spark_persona_migrations")
    mapping = OLD_NAMES if legacy else V4_NAMES
    plan = {name: mapping[name] for name in tables & mapping.keys()}
    for name in tables:
        match = re.fullmatch(r"(?:spark_)?mem0_site_([a-f0-9]{12}(?:_entities)?)", name)
        if match:
            plan[name] = "spark_persona_core_memory_vector_" + match[1]
    conflicts = tables.intersection(plan.values())
    if legacy:
        conflicts.update(tables.intersection(V3_NAMES.values()))
    if conflicts or len(set(plan.values())) != len(plan):
        raise RuntimeError("新旧表名冲突，已取消迁移：" + ", ".join(sorted(conflicts)))
    return plan


def _rename_objects(cur, schema, new):
    # Derive names only for objects attached to this table. Older installations
    # may retain pre-v3 names after a previous table rename.
    sql = sql_module()
    table = sql.Identifier(schema, new)
    cur.execute(
        """SELECT c.oid FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname=%s AND c.relname=%s""",
        (schema, new),
    )
    oid = cur.fetchone()[0]
    cur.execute(
        "SELECT attname FROM pg_attribute WHERE attrelid=%s AND attnum>0 AND NOT attisdropped",
        (oid,),
    )
    columns = {r[0] for r in cur}
    if new.startswith(
        (
            "spark_persona_core_schedule_",
            "spark_persona_core_sync_",
            "spark_persona_core_profile_user_activity",
            "spark_persona_core_audit_request_payload",
        )
    ):
        for field in sorted(columns & COLUMN_NAMES.keys()):
            cur.execute(
                sql.SQL("ALTER TABLE {} RENAME COLUMN {} TO {}").format(
                    table, sql.Identifier(field), sql.Identifier(COLUMN_NAMES[field])
                )
            )
    cur.execute("SELECT conname,contype FROM pg_constraint WHERE conrelid=%s", (oid,))
    for name, kind in cur.fetchall():
        if kind == "p":
            suffix = "pkey"
        elif (
            kind == "u"
            and new.endswith("_source_change_log")
            and name.endswith("_source_id_source_version_key")
        ):
            suffix = "version_key"
        else:
            suffix = next(
                (
                    s
                    for s in (
                        "owner_id_key",
                        "owner_id_fkey",
                        "user_id_fkey",
                        "created_by_fkey",
                        "request_id_fkey",
                        "object_type_check",
                        "rule_version_check",
                        "status_check",
                    )
                    if name.endswith("_" + s)
                ),
                None,
            )
        if suffix and name != new + "_" + suffix:
            cur.execute(
                sql.SQL("ALTER TABLE {} RENAME CONSTRAINT {} TO {}").format(
                    table, sql.Identifier(name), sql.Identifier(new + "_" + suffix)
                )
            )
    cur.execute(
        "SELECT c.relname FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE i.indrelid=%s",
        (oid,),
    )
    for (name,) in cur.fetchall():
        target = INDEX_NAMES.get(name)
        if new.startswith("spark_persona_core_memory_vector_") and name.endswith(
            ("_bm", "_scope")
        ):
            target = new + "_" + name.rsplit("_", 1)[1]
        if target and target != name:
            cur.execute(
                sql.SQL("ALTER INDEX {} RENAME TO {}").format(
                    sql.Identifier(schema, name), sql.Identifier(target)
                )
            )
    cur.execute(
        """SELECT c.relname,a.attname FROM pg_depend d JOIN pg_class c ON d.objid=c.oid
                   JOIN pg_attribute a ON a.attrelid=d.refobjid AND a.attnum=d.refobjsubid
                   WHERE d.refobjid=%s AND d.deptype='a' AND c.relkind IN ('S','z')
                   AND d.classid='pg_class'::regclass AND d.refclassid='pg_class'::regclass""",
        (oid,),
    )
    for name, column in cur.fetchall():
        cur.execute(
            sql.SQL("ALTER SEQUENCE {} RENAME TO {}").format(
                sql.Identifier(schema, name),
                sql.Identifier(new + "_" + column + "_seq"),
            )
        )


def rename_tables(cur):
    sql = sql_module()
    cur.execute("SELECT current_schema()")
    schema = cur.fetchone()[0]
    cur.execute("SELECT tablename FROM pg_tables WHERE schemaname=%s", (schema,))
    for old, new in sorted(rename_plan({row[0] for row in cur}).items()):
        cur.execute(
            sql.SQL("ALTER TABLE {} RENAME TO {}").format(
                sql.Identifier(schema, old), sql.Identifier(new)
            )
        )
        _rename_objects(cur, schema, new)
