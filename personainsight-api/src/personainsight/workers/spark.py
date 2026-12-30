"""Pull a user's source snapshot, then acknowledge exactly the versions published."""

import json
import os
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from uuid import uuid4

from personainsight.core.config import TZ, digest, encode, number
from personainsight.core.daily import SUBJECTS
from personainsight.engine.articles import parse_context
from personainsight.engine.ingestion import ACTIONS, activity_records
from personainsight.engine.lifecycle.policy import DAYS
from personainsight.repositories import changes
from personainsight.repositories.local import LocalStore
from personainsight.repositories.spark import (
    FEED,
    FIELDS,
    KINDS,
    PROFILE,
    TYPES,
    snapshot,
)
from personainsight.workers.diagnostics import Issues

INTERVAL = number("MEM0_SOURCE_INTERVAL", 600, 86400 * 365)


def enabled(tenant):
    return tenant == os.getenv("MEM0_SOURCE_TENANT", "demo")


def pending_counts(cur):
    cur.execute(f"""SELECT uid,min(priority),sum(profile_row),count(*)-sum(profile_row) FROM (
        SELECT uid,1-coalesce(del_flag,0) priority,1 profile_row FROM {PROFILE} WHERE is_flash=0 OR is_flash IS NULL
        UNION ALL SELECT uid,1-coalesce(del_flag,0),0 FROM {FEED} WHERE is_flash=0 OR is_flash IS NULL
    ) q GROUP BY uid ORDER BY 2,uid""")
    return [(str(uid), rank, profiles, feeds) for uid, rank, profiles, feeds in cur]


def pending(cur):
    return [(uid, rank) for uid, rank, _, _ in pending_counts(cur)]


def local_time(raw):
    if not raw:
        raise ValueError("空的来源时间")
    if isinstance(raw, datetime):
        dt = raw
    else:
        value = str(raw).strip()
        if len(value) in (10, 13) and value.isascii() and value.isdecimal():
            seconds = int(value) / 1000 if len(value) == 13 else int(value)
            return datetime.fromtimestamp(seconds, TZ).isoformat()
        dt = datetime.fromisoformat(value)
    return (dt if dt.tzinfo else dt.replace(tzinfo=TZ)).astimezone(TZ).isoformat()


def profile_rows(data, updated, groups):
    counts = defaultdict(int)
    for kind, values in data.items():
        if kind == "订阅品牌":
            kind = "订阅品牌/技术方向"
        if kind in ("identity", "messages", "follows", "events"):
            continue
        # 类型 2 同时对应评论内容和发布评论，画像可显式区分后者。
        if kind not in DAYS or (kind in TYPES and kind != "发布评论"):
            raise ValueError("未知画像分类")
        for value in values if isinstance(values, list) else [values]:
            if isinstance(value, str):
                row = {SUBJECTS.get(kind, "topic"): value}
            else:
                row = dict(value)
            if kind == "订阅品牌/技术方向" and not row.get("brand"):
                row["brand"] = row.get("direction") or row.get("topic")
            if not row.get("record_id"):
                token = digest([kind, row])
                counts[token] += 1
                row["record_id"] = f"profile-{token}-{counts[token]}"
            row["occurred_at"] = local_time(row.get("occurred_at") or updated)
            groups[kind].append(row)
    for msg in data.get("messages", []):
        groups["AI助手提问"].append(
            dict(msg, record_id=f"{msg['session_id']}-{msg['message_id']}")
        )


def feed_row(fid, kind, entity, source, text, updated):
    if not text or not text.strip():
        raise ValueError("缺少 entity_context")
    category = KINDS[kind]
    row = {
        "record_id": source if fid < 0 and source else f"feed-{fid}",
        "occurred_at": local_time(updated),
        "entity_context": text,
    }
    if fid < 0 and text.startswith('{"persona_snapshot_v1":'):
        payload = snapshot(kind, json.loads(text)["persona_snapshot_v1"])
        for key in (
            "activity_type",
            "action",
            "record_id",
            "event_id",
            "article_id",
            "uni_entity_id",
            "occurred_at",
        ):
            payload.pop(key, None)
        row.pop("entity_context")
        row.update(payload)
    elif kind in (7, 8, 9, 10, 11) and text.lstrip().startswith("{"):
        try:
            details = json.loads(text)
        except ValueError:
            details = None
        if isinstance(details, dict):
            allowed = {
                *FIELDS[kind],
                "domain",
                "topic",
                "project",
                "direction",
                "role",
                "contribution",
                "participation",
                "outcome",
                "description",
                "status",
                "task_id",
                "stage",
                "technical_elements",
            }
            row.update(
                {
                    k: v
                    for k, v in details.items()
                    if k in allowed and isinstance(v, str)
                }
            )
            if len(row) > 3:
                row.pop("entity_context")
    elif kind == 9 and text.count("｜") == 2:
        row["root"], row["activity"], row["role"] = text.split("｜")
    elif kind in (9, 10, 11) and text.count("｜") == len(FIELDS[kind]) - 1:
        row.update(zip(FIELDS[kind], text.split("｜"), strict=True))
    if category == "报名":
        if "entity_context" not in row:
            details = row
        elif text.lstrip().startswith("{"):
            details = json.loads(text)
            row.pop("entity_context")
        else:
            details = {"activity": text.partition("｜")[0]}
        for key in (
            "activity",
            "activity_name",
            "event_name",
            "title",
            "subject",
            "name",
        ):
            value = details.get(key)
            if isinstance(value, str) and value.strip():
                row["activity"] = value.strip()
                break
        else:
            raise ValueError("缺少报名活动名称")
        if isinstance(details.get("status"), str):
            row["status"] = details["status"]
    title, sep, detail = text.partition("｜")
    if "entity_context" in row and kind in (1, 2, 3, 4, 5, 6):
        if kind != 2 or sep:
            row["title" if kind == 5 else "title_at_event"] = title
        if kind == 2:
            row["content"] = detail if sep else text
        elif sep and kind in (1, 5):
            row["excerpt" if kind == 1 else "summary"] = detail
    if "entity_context" in row and kind in (1, 3, 4, 5, 6):
        article = parse_context(text)
        title = article.pop("title", None)
        if title:
            row["title" if kind == 5 else "title_at_event"] = title
        elif text.lstrip().startswith("{"):
            row.pop("title_at_event", None)
            row.pop("title", None)
        row.update(article)
    if category in ACTIONS:
        row["article_id"] = entity or f"feed-{fid}"
    elif entity:
        row["uni_entity_id"] = entity
    return category, row


def read(site, *, delta=False, feed_keys=None, issues=None, invalid=None):
    issues = issues or Issues()
    invalid = invalid if invalid is not None else set()
    groups = defaultdict(list)
    docs = {}
    marks = {}
    uid = int(site.uid)
    portrait = (
        "CASE WHEN coalesce(is_flash,0)=0 THEN portrait_data END"
        if delta
        else "portrait_data"
    )
    profile = site.execute(
        f"""SELECT w3id,name,{portrait},last_login_time,update_time,del_flag,is_flash,xmin::text
        FROM {PROFILE} WHERE uid=%s""",
        (uid,),
    ).fetchone()
    deleted = False
    if profile:
        w3id, name, data, login, updated, deleted, flag, version = profile
        if not flag:
            marks["profile"] = version
        if not deleted and (not delta or not flag):
            try:
                if isinstance(data, str):
                    data = json.loads(data)
                if data is not None and not isinstance(data, dict):
                    raise ValueError("portrait_data 必须是 JSON 对象")
                local_time(updated)
                data = data or {}
                identity = dict(data.get("identity", {}))
                identity.pop("name", None)
                if name:
                    identity["name"] = name
                if w3id:
                    identity["w3id"] = w3id
                if login is not None:
                    identity["last_login_time"] = str(login)
                if isinstance(data.get("所在部门"), str):
                    identity["department"] = data["所在部门"]
                docs[site.identity_id] = identity or {"uid": site.uid}
                profile_rows(data, updated, groups)
                for key, item in activity_records(site, groups):
                    if key in docs:
                        raise ValueError("重复的来源编号")
                    docs[key] = item
            except (
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                OverflowError,
            ) as exc:
                docs.clear()
                marks.pop("profile", None)
                invalid.add("profile")
                issues.skip(PROFILE, uid, "portrait_data/update_time", exc)
    # Real deployments need only the columns in the business DDL.
    columns = {
        d.name for d in site.execute(f"SELECT * FROM {FEED} LIMIT 0", ()).description
    }
    source_col = "source_id" if "source_id" in columns else "NULL"
    condition = " AND coalesce(is_flash,0)=0" if delta else ""
    scanned = 0
    for (
        fid,
        kind,
        entity,
        source,
        text,
        updated,
        removed,
        flag,
        version,
    ) in site.execute(
        f"""SELECT id,type,uni_entity_id,{source_col},entity_context,update_time,del_flag,is_flash,xmin::text
        FROM {FEED} WHERE uid=%s{condition} ORDER BY id""",
        (uid,),
    ):
        if issues.report and scanned and scanned % 100 == 0:
            issues.report(f"已检查行为 {scanned} 条")
        scanned += 1
        if not flag:
            marks[str(fid)] = version
        if not removed and not deleted:
            try:
                if kind not in KINDS:
                    raise ValueError("无法识别的 feed.type")
                category, row = feed_row(fid, kind, entity, source, text, updated)
                if (
                    not isinstance(row.get("record_id"), str)
                    or not row["record_id"].strip()
                ):
                    raise ValueError("缺少来源记录 ID")
                key, item = next(activity_records(site, {category: [row]}))
                if key in docs:
                    raise ValueError("重复的来源编号")
                docs[key] = item
                if feed_keys is not None:
                    feed_keys[str(fid)] = [
                        key,
                        row.get("article_id") if category in ACTIONS else None,
                    ]
            except (
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                OverflowError,
            ) as exc:
                marks.pop(str(fid), None)
                invalid.add(str(fid))
                issues.skip(FEED, uid, f"id={fid} type={kind}", exc)
    if issues.report:
        mode = "增量" if delta else "全量"
        issues.report(
            f"{mode}读取完成，检查行为 {scanned} 条，待确认 {len(marks)} 条，异常 {issues.count} 条"
        )
    return docs, marks, deleted


def catalog(docs, uid):
    articles = {}
    for key, row in docs.items():
        if not key.startswith("event:"):
            continue
        aid = row["article_id"]
        if aid not in articles or row["action"] == "view":
            articles[aid] = {
                "article_id": aid,
                "title": row.get("title_at_event", ""),
                "body": row.get("excerpt", ""),
                **{
                    k: row[k]
                    for k in (
                        "summary",
                        "author",
                        "authors",
                        "url",
                        "column",
                        "technical_elements",
                    )
                    if row.get(k)
                },
                "topics": [row[k] for k in ("field", "topic") if row.get(k)],
                "format": "overview"
                if row.get("format") in ("原理解析", "技术综述")
                else "case",
                "readers": [uid],
            }
    return articles


def stage(tenant, uid, *, initial=False, manual=False, issues=None):
    if not enabled(tenant) or not uid.isdecimal():
        raise ValueError("无效的同步用户或租户")
    site = LocalStore(
        digest([tenant, "extended", None]), uid, extended=True, staging=True
    )
    with closing(site.db), site.write():
        # Map each upstream feed ID to its previous logical key. An omitted row
        # in a delta is unchanged. Only a tombstone or a changed key removes it.
        prior = site.get("spark_feed_keys")
        delta = (
            prior is not None and not initial and not site.get("spark_deleted", False)
        )
        fresh = {}
        invalid = set()
        docs, marks, deleted = read(
            site, delta=delta, feed_keys=fresh, issues=issues, invalid=invalid
        )
        # A requested snapshot must repair local state even when all upstream
        # rows were already acknowledged. Never infer deletion from an empty read.
        snapshot = initial or (manual and prior is None)
        if not marks and not (
            snapshot and (docs or deleted) and (manual or not site.get("instance"))
        ):
            # False denotes an entirely invalid batch. None means no fresh rows.
            return False if invalid else None
        if not site.get("instance"):
            site.set("instance", "spark_" + uuid4().hex)
        managed = set(site.get("spark_keys", []))
        affected = set()
        if delta and not deleted:
            touched = {v[0] for k, v in prior.items() if k in marks}
            if "profile" in marks:
                touched.update(managed - {v[0] for v in prior.values()})
            affected = {v[1] for k, v in prior.items() if k in marks and v[1]}
            affected.update(v[1] for v in fresh.values() if v[1])
            fresh = {k: v for k, v in prior.items() if k not in marks} | fresh
            if (managed - touched).intersection(docs):
                raise ValueError("重复的来源编号")
            keys = tuple(touched | docs.keys()) or ("",)
            rows = site.execute(
                "SELECT id,body FROM spark_persona_core_source_record WHERE owner_id=%s AND id IN %s",
                (site.owner, keys),
            )
        else:
            touched = managed
            rows = site.execute(
                "SELECT id,body FROM spark_persona_core_source_record WHERE owner_id=%s",
                (site.owner,),
            )
        old = {k: json.loads(v) for k, v in rows}
        # Invalid input is not a deletion. Keep the previous published source
        # and article mapping during full scans, too.
        if invalid and not delta and not deleted:
            previous = prior or {}
            keep = {v[0] for k, v in previous.items() if k in invalid}
            if "profile" in invalid:
                keep.update(managed - {v[0] for v in previous.values()})
            fresh.update({k: v for k, v in previous.items() if k in invalid})
            for key in keep & old.keys():
                docs.setdefault(key, old[key])
        withdrawn = set(site.get("withdrawn", []))
        removed = set(site.get("spark_removed", []))
        # Respect explicit local withdrawals. Only a source tombstone may be undone.
        for key in withdrawn - removed:
            docs.pop(key, None)
        restore = removed & docs.keys()
        drop = (old.keys() if deleted else touched & old.keys()) - docs.keys()
        if restore or drop:
            site.set("withdrawn", sorted((withdrawn - restore) | drop))
            site.set("cleaned", sorted(set(site.get("cleaned", [])) - restore))
            site.set("spark_removed", sorted((removed - restore) | drop))
        if drop:
            site.execute(
                "DELETE FROM spark_persona_core_source_record WHERE owner_id=%s AND id IN %s",
                (site.owner, tuple(drop)),
            )
            for key in sorted(drop):
                changes.record(site, key, "DELETE")
        for index, (key, item) in enumerate(docs.items()):
            if issues and issues.report and index and index % 100 == 0:
                issues.report(f"暂存进度 {index}/{len(docs)} 个来源对象（待提交）")
            if old.get(key) == item:
                continue
            site.execute(
                """INSERT INTO spark_persona_core_source_record(owner_id,id,body) VALUES(%s,%s,%s)
                ON DUPLICATE KEY UPDATE body=excluded.body""",
                (site.owner, key, encode(item)),
            )
            op = "UPDATE" if key in old else "INSERT"
            changes.record(site, key, op, item, changes.current(site, key) + 1)
        if delta and not deleted:
            if affected:
                articles = site.get("spark_articles", {})
                for aid in affected:
                    articles.pop(aid, None)
                keys = [
                    fresh[f][0]
                    for f in sorted(fresh, key=int)
                    if fresh[f][1] in affected
                ]
                rows = site.execute(
                    "SELECT id,body FROM spark_persona_core_source_record WHERE owner_id=%s AND id IN %s",
                    (site.owner, tuple(keys) or ("",)),
                )
                index = {k: json.loads(v) for k, v in rows}
                articles.update(catalog({k: index[k] for k in keys if k in index}, uid))
                site.set("spark_articles", articles)
        else:
            site.set("spark_articles", catalog(docs, uid))
        site.set("spark_deleted", bool(deleted))
        site.set("spark_feed_keys", fresh)
        site.set("spark_keys", sorted((managed - touched) | docs.keys()))
        site.set("spark_ack", marks)
        site.changed(urgent=bool(drop or deleted))
        return True


def acknowledge(site):
    # Called under the publication transaction. Never hold these locks across HTTP.
    marks = site.get("spark_ack")
    if not marks or not enabled(site.tenant):
        return
    uid = int(site.uid)
    if "profile" in marks:
        site.execute(
            f"UPDATE {PROFILE} SET is_flash=1 WHERE uid=%s AND xmin::text=%s AND coalesce(is_flash,0)=0",
            (uid, marks["profile"]),
        )
    ids = [int(k) for k in marks if k != "profile"]
    if ids:
        rows = site.execute(
            f"SELECT id,xmin::text FROM {FEED} WHERE uid=%s AND id IN %s AND coalesce(is_flash,0)=0 ORDER BY id FOR UPDATE",
            (uid, tuple(ids)),
        )
        same = tuple(i for i, v in rows if marks[str(i)] == v)
        if same:
            site.execute(
                f"UPDATE {FEED} SET is_flash=1 WHERE uid=%s AND id IN %s", (uid, same)
            )
    site.set("spark_ack", None)
