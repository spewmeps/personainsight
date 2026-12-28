"""End-to-end test on disposable openGauss tables and a separate Mem0 subject."""

import os
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

from personainsight.core.config import configure, digest, encode
from personainsight.core.resources import SPARK_SCHEMA
from personainsight.models.registry import PROFILES
from personainsight.repositories.database import transaction
from personainsight.services.site import Site
from personainsight.workers import spark
from personainsight.workers.pools import Resources
from personainsight.workers.runner import Task
from personainsight.workers.scheduler import SyncQueue


def run():
    configure()
    tenant = "spark_test_" + uuid4().hex
    profile = tenant + "_p"
    feed = tenant + "_f"
    uid = "9912345678"
    owner = digest([tenant, "extended", None]) + ":" + uid
    with transaction() as cur:
        for name, original, field, kind in [
            (profile, spark.PROFILE, "del_flag", "profile"),
            (feed, spark.FEED, "entity_context,del_flag", "feed"),
        ]:
            cur.execute(f"CREATE TABLE {name} (LIKE {original} INCLUDING DEFAULTS)")
            cur.execute(
                f"CREATE TRIGGER dirty BEFORE UPDATE OF {field} ON {name} FOR EACH ROW EXECUTE PROCEDURE \"{SPARK_SCHEMA}\".mark_dirty('{kind}')"
            )
    with transaction() as c:
        c.execute(f"ALTER TABLE {feed} DROP COLUMN source_id")
    with (
        patch.dict(os.environ, MEM0_TENANT=tenant, MEM0_SOURCE_TENANT=tenant),
        patch.multiple(spark, PROFILE=profile, FEED=feed),
        Resources() as resources,
    ):
        queue = SyncQueue(resources)

        def sync():
            queue.next_scan = 0
            task = Task(*next(r for r in queue.discover() if r[0] == owner))
            result = queue.execute(task)
            queue.report(task, result)
            assert result["state"] == "succeeded", result
            return result

        try:
            data = {
                "关注的学术领域": ["深度学习", "GPU优化"],
                "接口专家领域": ["推理加速"],
                "擅长领域": ["模型训练"],
                "技术要素Owner": ["推理引擎"],
                "订阅品牌": ["AI前沿"],
                "加入的会战/突击队": ["训练加速突击队"],
                "搜索": ["模型并行"],
                "所在部门": "测试部",
            }
            with transaction() as c:
                c.execute(
                    f"INSERT INTO {profile}(uid,w3id,name,portrait_data) VALUES(%s,'test','测试',%s)",
                    (uid, encode(data)),
                )
                c.execute(
                    f"INSERT INTO {feed}(id,uid,type,uni_entity_id,entity_context) VALUES(1,%s,5,'A','文章标题'),(2,%s,5,'B','无关文章')",
                    (uid, uid),
                )
            sync()
            with transaction() as c:
                assert not spark.pending(c)
                c.execute(
                    f"UPDATE {feed} SET entity_context='文章标题｜第一次摘要' WHERE id=1"
                )
                assert spark.pending(c) == [(uid, 1)]
            assert not any(isinstance(r[2], tuple) for r in queue.discover())
            spark.stage(tenant, uid)
            with transaction() as c:
                c.execute(
                    f"UPDATE {feed} SET entity_context='文章标题｜第二次摘要' WHERE id=1"
                )
            site = Site(uid, "extended")
            with closing(site.db), closing(site.engine):
                with patch.object(
                    site.engine, "reconcile", side_effect=RuntimeError("injected")
                ):
                    try:
                        site.sync()
                    except RuntimeError as exc:
                        assert str(exc) == "injected"
                    else:
                        raise AssertionError("Expected a failed publication")
                with transaction() as c:
                    assert spark.pending(c) == [(uid, 1)]
                assert site.sync()["state"] == "succeeded"
                with transaction() as c:
                    assert spark.pending(c) == [(uid, 1)]
                result = sync()
                assert result["read_sources"] == 1 and result["computed"] == [], result
                assert result["changes"]["updated"] == 1, result
                assert site.visible()["activity:feed-1"]["summary"] == "第二次摘要"
                assert any("第二次摘要" in r["memory"] for r in site.engine.rows())
                # Deploy a single profile revision, then roll it back. Neither
                # publication should need any raw records or rewrite the index.
                with (
                    patch.object(PROFILES["preferences"], "version", 2),
                    patch(
                        "personainsight.engine.compute.CONFIG_VERSION", "profile-test"
                    ),
                    patch(
                        "personainsight.services.site.CONFIG_VERSION", "profile-test"
                    ),
                ):
                    result = site.sync()
                    assert result["computed"] == ["preferences"], result
                    assert result["read_sources"] == 0, result
                    assert result["changes"]["updated"] == 0, result
                assert site.sync()["computed"] == ["preferences"]
                with transaction() as c:
                    assert not spark.pending(c)
                    c.execute(f"UPDATE {feed} SET del_flag=1 WHERE id=1")
                    assert spark.pending(c) == [(uid, 0)]
                sync()
                assert "activity:feed-1" not in site.visible()
                assert "activity:feed-2" in site.visible()
                assert not any("第二次摘要" in r["memory"] for r in site.engine.rows())
                with transaction() as c:
                    c.execute(f"UPDATE {profile} SET del_flag=1")
                sync()
                assert not site.visible() and not list(site.engine.rows())
                with transaction() as c:
                    assert not spark.pending(c)
                print("PASS 新用户、字符串画像、定时扫描、并发补摘要、行为与用户软删除")
        finally:
            with transaction() as c:
                c.execute(f"DROP TABLE {profile},{feed}")
                for table in (
                    "spark_persona_core_source_change_log",
                    "spark_persona_core_sync_source_state",
                    "spark_persona_core_memory_delete_task",
                    "spark_persona_core_memory_source_ref",
                    "spark_persona_core_sync_audit_log",
                    "spark_persona_core_sync_task",
                    "spark_persona_core_source_record",
                    "spark_persona_core_sync_user_state",
                    "spark_persona_core_source_revision",
                    "spark_persona_core_sync_pending_user",
                ):
                    c.execute(f"DELETE FROM {table} WHERE owner_id=%s", (owner,))


if __name__ == "__main__":
    run()
