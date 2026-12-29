"""openGauss sample store, user settings and input policy."""

import json
import os
import re
from contextlib import contextmanager

from personainsight.core.config import (
    ACCOUNTS,
    DEFAULT_USER,
    DEMO_DATASETS,
    data_dir,
    encode,
    timestamp,
)
from personainsight.core.daily import group_index
from personainsight.engine.ingestion import (
    activity_articles,
    normalize_activity,
)
from personainsight.engine.lifecycle.clock import clock_token, current_time
from personainsight.repositories import changes, demo_data
from personainsight.repositories.database import connect, owner_id
from personainsight.repositories.db_driver import atomic


class UserNotOnboarded(ValueError):
    """Safe to surface to the caller without internal storage details."""

    def __init__(self, uid):
        super().__init__(
            f"未找到工号 {uid} 的已接入数据。请核对工号，若工号正确，请先同步该用户的来源数据。"
        )


def record_visible(uid, articles, revoked, key, item):
    return item.get("article_id") not in revoked and (
        not key.startswith("event:")
        or uid in articles.get(item["article_id"], {}).get("readers", [])
    )


class LocalStore:
    def __init__(
        self,
        scope,
        user=DEFAULT_USER,
        *,
        extended=False,
        live=False,
        staging=False,
        progress=None,
        restore_demo=False,
    ):
        if (data_dir() / f"{scope}.sqlite").exists():
            raise RuntimeError(
                "发现旧业务数据，请先停服并运行 python -m personainsight.migrations.migrate_sqlite"
            )
        if not user:
            raise ValueError("请指定已接入的业务用户")
        self.uid = user if extended and user.isdecimal() else ACCOUNTS[user]
        self.extended = extended
        self.owner = owner_id(scope, self.uid)
        report = progress or (lambda _: None)
        report(f"连接数据库，读取用户 {self.uid} 的初始化状态")
        self.db = connect()
        self.db.autocommit = True
        if not self.execute(
            "SELECT 1 FROM spark_persona_core_source_revision WHERE owner_id=%s",
            (self.owner,),
        ).fetchone():
            # A lookup for an unknown business UID must not create a revision.
            if not staging and user not in ACCOUNTS:
                self.db.close()
                raise UserNotOnboarded(self.uid)
            self.execute(
                "INSERT INTO spark_persona_core_source_revision(owner_id) VALUES(%s) ON DUPLICATE KEY UPDATE NOTHING",
                (self.owner,),
            )
        self.identity_id = "profile:P01:v1"
        catalog = self.get("spark_articles") if extended else None
        if staging or catalog is not None:
            report("使用已有 Spark 数据，跳过示例注入")
            self.articles = catalog or {}
            self.unified = self.live = True
            fixed = os.getenv("DEMO_AS_OF") or self.get("clock")
            self._now = timestamp(fixed) if fixed else None
            self.undated_at = self.today
            return
        if user not in ACCOUNTS:
            self.db.close()
            raise UserNotOnboarded(self.uid)
        data = json.loads((DEMO_DATASETS / "fixtures/baseline.json").read_text())
        self.articles = {a["article_id"]: a for a in data["articles"]}
        self.undated_at = timestamp(data["now"]).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        self.live = live
        fixed = os.getenv("DEMO_AS_OF") or self.get("clock")
        self._now = None if live and not fixed else timestamp(fixed or data["now"])
        self.extended = extended = extended or bool(self.get("activity_imported"))
        self.unified = extended
        initial = not self.get("instance")
        if not initial and not extended and not restore_demo:
            report("已有基础数据，跳过示例注入")
            return
        path = DEMO_DATASETS / "user_data" / f"{self.uid}.json"
        if self.uid == "100001" and not extended:
            path = DEMO_DATASETS / "fixtures/100001_baseline.json"
        source = json.loads(path.read_text(encoding="utf-8"))
        if source["user_id"] != self.uid:
            raise ValueError(f"{path.name} 中的用户 ID 与文件名不符")
        if extended:
            for aid, article in activity_articles(
                source["categories"], self.uid
            ).items():
                self.articles.setdefault(aid, article)
            if not initial and self.get("activity_imported") and not restore_demo:
                report("已有扩展数据，跳过示例注入")
                return

        report("等待用户写入锁")
        try:
            with self.write():
                count = demo_data.seed(self, source, extended, restore_demo, report)
        except BaseException:
            self.db.close()
            raise
        report(f"事务已提交，本次注入 {count} 条示例记录")

    def execute(self, sql, params):
        cur = self.db.cursor()
        cur.execute(sql, params)
        return cur

    @contextmanager
    def write(self):
        # Serialize source changes and publication for the same tenant/dataset/user.
        with atomic(self.db):
            self.execute(
                "SELECT revision FROM spark_persona_core_source_revision WHERE owner_id=%s FOR UPDATE",
                (self.owner,),
            )
            yield

    def revision(self):
        return self.execute(
            "SELECT revision FROM spark_persona_core_source_revision WHERE owner_id=%s",
            (self.owner,),
        ).fetchone()[0]

    def changed(self, enqueue=True, *, urgent=False, count=1):
        self.execute(
            "UPDATE spark_persona_core_source_revision SET revision=revision+%s WHERE owner_id=%s",
            (count, self.owner),
        )
        if enqueue:
            self.execute(
                """INSERT INTO spark_persona_core_sync_pending_user(owner_id,changed_at,priority)
                VALUES(%s, clock_timestamp() AT TIME ZONE 'UTC',%s)
                ON DUPLICATE KEY UPDATE changed_at=excluded.changed_at,
                priority=least(spark_persona_core_sync_pending_user.priority,excluded.priority)""",
                (self.owner, 0 if urgent else 1),
            )

    def clock_token(self, docs):
        return clock_token(docs, self.now)

    @property
    def now(self):
        return self._now or current_time()

    @now.setter
    def now(self, value):
        self._now = value

    def get(self, key, default=None):
        row = self.execute(
            "SELECT value FROM spark_persona_core_sync_user_state WHERE owner_id=%s AND key=%s",
            (self.owner, key),
        ).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        self.execute(
            "INSERT INTO spark_persona_core_sync_user_state VALUES(%s,%s,%s) ON DUPLICATE KEY UPDATE value=excluded.value",
            (self.owner, key, encode(value)),
        )

        urgent = key in {"blocked", "withdrawn", "revoked", "organization"}
        self.changed(urgent or key == "clock", urgent=urgent)

    def put(self, key, item, *, original=None):
        if original is None:
            original = item
        if self.unified:
            item = normalize_activity(self, key, item)
        if self.execute(
            "SELECT body FROM spark_persona_core_source_record WHERE owner_id=%s AND id=%s",
            (self.owner, key),
        ).fetchone():
            if self.document(key) != item:
                raise ValueError("VersionConflict")
            return False
        if key in self.get("withdrawn", []):
            raise ValueError("已撤回的编号不可重用")
        self.execute(
            "INSERT INTO spark_persona_core_source_record(owner_id,id,body) VALUES(%s,%s,%s)",
            (self.owner, key, encode(item)),
        )
        changes.record(self, key, "INSERT", original)
        self.changed()
        return True

    def visible(self, keys=None):
        if keys is not None and not keys:
            return {}
        condition = "" if keys is None else " AND id IN %s"
        rows = self.execute(
            "SELECT id,body FROM spark_persona_core_source_record WHERE owner_id=%s"
            + condition
            + " ORDER BY ordinal",
            (self.owner,) if keys is None else (self.owner, tuple(keys)),
        )
        docs = {}
        revoked = set(self.get("revoked", []))
        for key, raw in rows:
            item = json.loads(raw)
            if not record_visible(self.uid, self.articles, revoked, key, item):
                continue
            docs[key] = item
        return docs

    def readable(self, aid):
        return aid not in self.get("revoked", []) and self.uid in self.articles.get(
            aid, {}
        ).get("readers", [])

    def document(self, key):
        docs = self.visible()
        if key in docs:
            return docs[key]
        if self.extended and (keys := group_index(docs).get(key)):
            return {"records": {k: docs[k] for k in keys}}
        raise LookupError("DocumentNotFound")

    @staticmethod
    def chat_id(item):
        return f"chat:{item['session_id']}:{item['message_id']}"

    def validate_change(self, key, item):
        """Validate full replacements, including extended site record types."""
        if key == self.identity_id:
            previous = self.document(key)
            if (
                set(item) != set(previous)
                or item.get("employee_id") != previous.get("employee_id")
                or not all(isinstance(v, str) for v in item.values())
            ):
                raise ValueError("身份字段或工号不合法")
            return item
        if key.startswith("relation:"):
            if (
                set(item) != {"target", "active"}
                or not isinstance(item["target"], str)
                or type(item["active"]) is not bool
            ):
                raise ValueError("关系记录不合法")
            return item
        if "activity_type" not in item:
            return self.validate_source(key, item)
        if not self.extended:
            raise ValueError("扩展记录需要 extended 数据集")
        from personainsight.engine.ingestion import ACTIONS

        category = item["activity_type"]
        record_id = item.get("record_id", "")
        if not isinstance(record_id, str) or not re.fullmatch(r"[\w-]+", record_id):
            raise ValueError("原始记录编号不合法")
        if category in ACTIONS:
            if (
                item.get("action") != ACTIONS[category]
                or item.get("event_id") != record_id
            ):
                raise ValueError("事件和来源类型不符")
            self.validate_source(
                key,
                {
                    k: item[k]
                    for k in (
                        "event_id",
                        "action",
                        "article_id",
                        "occurred_at",
                        "title_at_event",
                    )
                },
            )
        elif category == "AI助手提问":
            self.validate_source(
                key,
                {
                    k: item[k]
                    for k in (
                        "session_id",
                        "message_id",
                        "role",
                        "content",
                        "occurred_at",
                        "consent",
                    )
                },
            )
        elif key != "activity:" + record_id:
            raise ValueError("来源编号不符")
        timestamp(item["occurred_at"])
        if self.get("spark_articles") is not None:
            raise ValueError("请在 Spark 源表修改记录")
        # Imported records use the category schema from this user's fixture.
        samples = json.loads(
            (DEMO_DATASETS / "user_data" / f"{self.uid}.json").read_text()
        )["categories"].get(category, [])
        row = {
            k: v
            for k, v in item.items()
            if k != "activity_type"
            and not (category in ACTIONS and k in ("action", "event_id"))
        }
        if not any(
            sample.keys() == row.keys()
            and all(type(sample[k]) is type(v) for k, v in row.items())
            for sample in samples
        ):
            raise ValueError("扩展来源字段与类型不符")
        return item

    def validate_source(self, key, item):
        if key.startswith("chat:"):
            if (
                item.get("consent") is not True
                or item.get("role") != "user"
                or self.chat_id(item) != key
            ):
                raise ValueError("仅接受本人明确授权的用户消息，编号不得更改")
            if (
                "long_term_preference" in item
                and type(item["long_term_preference"]) is not bool
            ):
                raise ValueError("长期偏好标志必须为布尔值")
            if set(item) - {"long_term_preference"} != {
                "session_id",
                "message_id",
                "role",
                "occurred_at",
                "content",
                "consent",
            }:
                raise ValueError("消息字段不合法")
            for field in ("session_id", "message_id"):
                if not re.fullmatch(r"[\w-]+", item[field]):
                    raise ValueError("消息编号不合法")
            timestamp(item["occurred_at"])
            if re.search(
                r"sk-[\w.-]{8,}|api[_ -]?key\s*[:=]", item["content"], re.IGNORECASE
            ):
                raise ValueError("禁止写入凭据")
        elif key.startswith("event:"):
            if set(item) != {
                "action",
                "event_id",
                "article_id",
                "title_at_event",
                "occurred_at",
            }:
                raise ValueError("事件字段不合法")
            if item["action"] not in (
                "view",
                "favorite",
                "unfavorite",
                "like",
                "publish",
                "share",
                "comment",
            ):
                raise ValueError("不支持的动作")
            timestamp(item["occurred_at"])
            if not self.readable(item["article_id"]) or not re.fullmatch(
                r"[\w-]+", item["event_id"]
            ):
                raise ValueError("文章不可读或事件编号不合法")
            if key != "event:" + item["event_id"]:
                raise ValueError("事件编号不得更改")
        else:
            raise ValueError("新增和更新仅支持 event 和 chat 来源")
        return normalize_activity(self, key, item) if self.unified else item

    def ingest_message(self, item):
        if item.get("consent") is not True or item.get("role") != "user":
            return {"stored": False}
        key = self.chat_id(item)
        with self.write():
            self.validate_source(key, item)
            return {"stored": self.put(key, item), "document_id": key}

    def ingest_events(self, items):
        if not 1 <= len(items) <= 100:
            raise ValueError("每批 1–100 条")
        count = 0
        with self.write():
            for item in items:
                key = "event:" + item.get("event_id", "")
                self.validate_source(key, item)
                count += self.put(key, item)
        return {"accepted": count, "duplicates": len(items) - count}

    def remove(self, key):
        removed = self.get("withdrawn", [])
        if key not in removed:
            if (
                self.execute(
                    "DELETE FROM spark_persona_core_source_record WHERE owner_id=%s AND id=%s",
                    (self.owner, key),
                ).rowcount
                != 1
            ):
                raise LookupError("DocumentNotFound")
            changes.record(self, key, "DELETE")
            self.set("withdrawn", removed + [key])
        return {"blocked": True, "document_id": key}

    def withdraw(self, key):
        with self.write():
            return self.remove(key)

    def revoke(self, aid):
        if aid not in self.articles:
            raise ValueError("未知文章")
        with self.write():
            self.set("revoked", sorted(set(self.get("revoked", [])) | {aid}))
        return {"article_id": aid, "readable": False}

    def correct(self, topic):
        if topic not in {
            t
            for a in self.articles.values()
            if self.uid in a["readers"]
            for t in a["topics"]
        }:
            raise ValueError("未知主题")
        with self.write():
            self.set("blocked", sorted(set(self.get("blocked", [])) | {topic}))
        return {"blocked": True, "topic": topic}

    @property
    def today(self):
        return self.now.replace(hour=0, minute=0, second=0, microsecond=0)
