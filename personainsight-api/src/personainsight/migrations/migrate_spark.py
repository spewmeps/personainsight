"""One-time bootstrap. Existing accounts, including tombstones, are never reseeded."""

import json

from personainsight.core.config import DEMO_DATASETS, encode
from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values
from personainsight.repositories.spark import FEED, PROFILE, context, split


def migrate():
    with transaction() as c:
        for path in sorted((DEMO_DATASETS / "user_data").glob("*.json")):
            source = json.loads(path.read_text())
            uid = int(path.stem)
            if str(uid) != source["user_id"]:
                raise ValueError(path.name)
            portrait, feeds = split(source)
            identity = portrait["identity"]
            c.execute(f"SELECT 1 FROM {PROFILE} WHERE uid=%s", (uid,))
            if c.fetchone():
                print(uid, "已存在，跳过")
                continue
            c.execute(
                f"INSERT INTO {PROFILE}(uid,w3id,name,portrait_data) VALUES(%s,%s,%s,%s)",
                (
                    uid,
                    identity.get("w3id", ""),
                    identity.get("name", ""),
                    encode(portrait),
                ),
            )
            execute_values(
                c,
                f"INSERT INTO {FEED}(id,uid,type,uni_entity_id,source_id,feed_data,entity_context) VALUES %s",
                [(*r[:-1], encode(r[-1]), context(r[2], r[-1])) for r in feeds],
            )
            print(uid, "画像 1，行为", len(feeds))


if __name__ == "__main__":
    migrate()
