"""Periodically publish research profiles to the Spark source tables."""

import argparse
import json
import random
import sys
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from secrets import randbelow

if __package__ in (None, ""):
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[1] / "personainsight-api/src")
    )

from personainsight.core.config import DEMO_DATASETS, TZ
from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values, json_param
from personainsight.repositories.spark import FEED, PROFILE

DATA = DEMO_DATASETS / "spark_llm_users.json"


def batch(data, rng, batch_size=5):
    now = datetime.now(TZ)
    result = []
    for user in rng.sample(data["users"], batch_size):
        article, other = [
            data["articles"][key] for key in rng.sample(user["articles"], 2)
        ]
        uid = user["uid"]
        token = f"{uid}-{now.strftime('%Y%m%d%H%M%S%f')}"

        def at(seconds):
            return (now - timedelta(seconds=seconds)).isoformat()

        title = article["title"]
        portrait = {
            **user["portrait_data"],
            "搜索": {
                "query": article["topic"]
                + " "
                + rng.choice(["消融实验", "实现", "benchmark", "复现"]),
                "occurred_at": at(115),
            },
            "发布评论": {
                "record_id": token,
                "article_id": article["url"],
                "title_at_event": title,
                "content": article["comment"],
                "occurred_at": at(18),
            },
            "messages": [
                {
                    "session_id": token,
                    "message_id": "1",
                    "role": "user",
                    "consent": True,
                    "content": article["question"],
                    "occurred_at": at(45),
                }
            ],
        }
        contexts = {
            1: title + "｜" + article["topic"],
            2: other["title"] + "｜" + other["comment"],
            3: title,
            4: title,
            5: article["note"],
            6: title,
            **{int(k): v for k, v in user["feed_context"].items()},
        }
        feeds = []
        for kind, text in contexts.items():
            entity = other["url"] if kind == 2 else article["url"]
            if kind == 5:
                entity = f"post-{token}"
            if kind >= 7:
                entity = f"{uid}-{kind}"
            age = {1: 105, 2: 80, 3: 60, 4: 55, 5: 10, 6: 3}.get(kind, kind * 86400)
            feeds.append((1 + randbelow(2**63 - 1), uid, at(age), kind, entity, text))
        result.append(
            (
                uid,
                user["w3id"],
                user["name"],
                portrait,
                at(0),
                str(int(now.timestamp() * 1000)),
                feeds,
            )
        )
    return result


def write_batch(cur, rows):
    cur.execute(f"SELECT * FROM {FEED} LIMIT 0")
    source = any(c.name == "source_id" for c in cur.description)
    feeds = []
    added = 0
    for uid, w3id, name, portrait, updated, login, events in sorted(rows):
        cur.execute(
            f"SELECT uid,w3id,name,portrait_data,del_flag FROM {PROFILE} WHERE uid=%s OR w3id=%s FOR UPDATE",
            (uid, w3id),
        )
        found = cur.fetchall()
        if found:
            old_uid, old_id, old_name, old, deleted = found[0]
            if isinstance(old, str):
                old = json.loads(old)
            if (
                len(found) != 1
                or (uid, w3id, name) != (old_uid, old_id, old_name)
                or deleted
                or not isinstance(old, dict)
                or old.get("identity") != portrait["identity"]
            ):
                raise ValueError(
                    f"来源用户冲突或已删除，拒绝覆盖 uid={uid} w3id={w3id}"
                )
            cur.execute(
                f"UPDATE {PROFILE} SET portrait_data=%s,update_time=%s,last_login_time=%s,is_flash=0 WHERE uid=%s",
                (json_param(portrait), updated, login, uid),
            )
        else:
            cur.execute(f"SELECT 1 FROM {FEED} WHERE uid=%s LIMIT 1", (uid,))
            if cur.fetchone():
                raise ValueError(f"已有其他来源行为，拒绝占用 uid={uid}")
            cur.execute(
                f"INSERT INTO {PROFILE} (uid,w3id,name,portrait_data,update_time,last_login_time,is_flash,del_flag) VALUES (%s,%s,%s,%s,%s,%s,0,0)",
                (uid, w3id, name, json_param(portrait), updated, login),
            )
            added += 1
        for event in events:
            if found and event[3] >= 7:
                continue
            feeds.append((*event, 0, 0, *([str(event[0])] if source else [])))
    columns = "id,uid,update_time,type,uni_entity_id,entity_context,is_flash,del_flag"
    if source:
        columns += ",source_id"
    execute_values(cur, f"INSERT INTO {FEED} ({columns}) VALUES %s", feeds)
    return added, len(feeds)


def main():
    parser = argparse.ArgumentParser(
        description="随机抽取用户，立即写入 Spark 来源表并定时重复"
    )
    parser.add_argument(
        "--interval", type=int, default=120, help="执行间隔秒数，默认 120"
    )
    parser.add_argument("--batch-size", type=int, default=5, help="每轮人数，默认 5")
    parser.add_argument("--once", action="store_true", help="仅写入一批")
    parser.add_argument("--dry-run", action="store_true", help="预览一批，不连接数据库")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("间隔至少 1 秒")
    data = json.loads(DATA.read_text(encoding="utf-8"))
    if not 1 <= args.batch_size <= len(data["users"]):
        parser.error(f"每轮人数范围为 1 到 {len(data['users'])}")
    rng = random.Random()
    while True:
        start = time.monotonic()
        rows = batch(data, rng, args.batch_size)
        if args.dry_run:
            print(
                json.dumps(
                    [
                        {
                            "uid": u,
                            "w3id": w,
                            "name": n,
                            "portrait_data": p,
                            "feed": [
                                {
                                    "type": k,
                                    "uni_entity_id": e,
                                    "entity_context": t,
                                    "update_time": d,
                                }
                                for _, _, d, k, e, t in f
                            ],
                        }
                        for u, w, n, p, _, _, f in rows
                    ],
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return
        users = ", ".join(f"{r[1]}({r[0]})" for r in rows)
        print(
            f"{datetime.now(TZ):%F %T} 准备写入 {PROFILE} 和 {FEED}，用户 {users}",
            flush=True,
        )
        try:
            with transaction() as cur:
                added, count = write_batch(cur, rows)
        except Exception:
            if args.once:
                raise
            traceback.print_exc()
            print("本批失败，下轮重新抽取", flush=True)
        else:
            print(
                f"已提交，画像新增 {added}，更新 {len(rows) - added}，行为新增 {count}",
                flush=True,
            )
        if args.once:
            return
        time.sleep(max(1, args.interval - (time.monotonic() - start)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("已停止定时写入")
