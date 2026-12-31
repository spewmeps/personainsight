"""Versioned policy shared by dashboard replicas and the elected worker."""

from time import time

from personainsight.core.config import digest, encode
from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import driver, sqlstate
from personainsight.workers import policy


class Conflict(Exception):
    pass


def current(cur, tenant):
    cur.execute(
        """SELECT revision,config_text FROM spark_persona_core_schedule_policy_revision
        WHERE tenant_id=%s ORDER BY revision DESC LIMIT 1""",
        (tenant,),
    )
    row = cur.fetchone()
    if not row:
        return 0, policy.file_policy()
    return row[0], policy.Policy.model_validate_json(row[1])


def read(tenant):
    with transaction() as cur:
        version, p = current(cur, tenant)
        return version, policy.effective(p)


def report(tenant, revision, active, error=None):
    with transaction() as c:
        c.execute(
            """INSERT INTO spark_persona_core_schedule_policy_runtime(tenant_id,revision,config_text,checked_at,error_message,overrides)
            VALUES(%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
            revision=excluded.revision,config_text=excluded.config_text,
            checked_at=excluded.checked_at,error_message=excluded.error_message,overrides=excluded.overrides""",
            (
                tenant,
                revision,
                active.model_dump_json(),
                time(),
                error,
                encode(policy.overrides()),
            ),
        )


def snapshot(tenant):
    import json

    with transaction() as c:
        version, p = current(c, tenant)
        c.execute(
            """SELECT revision,actor,saved_at,restored_from,config_text
        FROM spark_persona_core_schedule_policy_revision WHERE tenant_id=%s ORDER BY revision DESC LIMIT 25""",
            (tenant,),
        )
        history = [
            {
                "revision": v,
                "actor": a,
                "at": t,
                "restored_from": r,
                "config": policy.Policy.model_validate_json(raw).model_dump(),
            }
            for v, a, t, r, raw in c
        ]
        c.execute(
            """SELECT revision,config_text,checked_at,error_message,overrides
        FROM spark_persona_core_schedule_policy_runtime WHERE tenant_id=%s""",
            (tenant,),
        )
        row = c.fetchone()
        runtime = None
        if row:
            v, raw, at, error, overrides = row
            cfg = policy.Policy.model_validate_json(raw).model_dump()
            runtime = {
                "revision": v,
                "config": cfg,
                "at": at,
                "error": error,
                "overrides": json.loads(overrides),
                "fresh": time() - at
                < max(120, cfg["scheduler"]["reload_seconds"] * 2 + 10),
            }
        return {
            "revision": version,
            "fingerprint": digest(p.model_dump()),
            "config": p.model_dump(),
            "runtime": runtime,
            "history": history,
            "overrides": policy.overrides(),
            "effective": policy.effective(p).model_dump(),
        }


def publish(tenant, actor, expected, fingerprint, config=None, restore=None):
    try:
        with transaction() as c:
            version, old = current(c, tenant)
            if version != expected or digest(old.model_dump()) != fingerprint:
                raise Conflict()
            if restore is not None:
                c.execute(
                    "SELECT config_text FROM spark_persona_core_schedule_policy_revision WHERE tenant_id=%s AND revision=%s",
                    (tenant, restore),
                )
                row = c.fetchone()
                if not row:
                    raise ValueError("找不到指定历史版本")
                config = policy.Policy.model_validate_json(row[0])
            if config is None:
                raise ValueError("缺少配置")
            if any(
                getattr(old, k) != getattr(config, k)
                for k in ("timezone", "presets", "boundaries", "scheduler")
            ):
                raise ValueError("内置模板、时区及底层调度参数不可通过此页面修改")
            if (
                config.initialization.mode not in ("bootstrap", "custom")
                or config.daily.mode == "bootstrap"
            ):
                raise ValueError("计划模式不匹配")
            if not config.initialization.batch_id.strip():
                raise ValueError("批次标识不能为空")
            if version and config == old:
                raise ValueError("配置没有变化")
            policy.effective(config)
            sql = """INSERT INTO spark_persona_core_schedule_policy_revision(tenant_id,revision,config_text,actor,saved_at,restored_from)
            VALUES(%s,%s,%s,%s,%s,%s)"""
            if version == 0:
                c.execute(
                    sql,
                    (
                        tenant,
                        0,
                        old.model_dump_json(),
                        "首次发布前的文件配置",
                        time(),
                        None,
                    ),
                )
            c.execute(
                sql,
                (tenant, version + 1, config.model_dump_json(), actor, time(), restore),
            )
            return version + 1
    except driver().IntegrityError as exc:
        # The unique (tenant,revision) key arbitrates concurrent writers, including first publish.
        if sqlstate(exc) == "23505":
            raise Conflict() from exc
        raise
