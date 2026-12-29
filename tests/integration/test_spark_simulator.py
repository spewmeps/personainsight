import json
import os
import random
import re
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import patch

from personainsight.models.registry import BY_NAME
from personainsight.repositories.local import LocalStore
from personainsight.workers import spark

from example import spark_simulator as sim


class SimulatorTests(TestCase):
    def setUp(self):
        self.data = json.loads(sim.DATA.read_text(encoding="utf-8"))

    def test_catalog(self):
        users = self.data["users"]
        self.assertEqual(len(users), 100)
        for key in ("name", "uid", "w3id"):
            self.assertEqual(len({u[key] for u in users}), 100)
        self.assertTrue(all(re.fullmatch(r"w[0-9]{6}", u["w3id"]) for u in users))
        for start in range(0, 100, 5):
            batch = sim.batch(
                {**self.data, "users": users[start : start + 5]}, random.Random(start)
            )
            self.assertEqual(len({row[0] for row in batch}), 5)
            for *_, login, events in batch:
                self.assertRegex(login, r"^[0-9]{13}$")
                self.assertEqual({e[3] for e in events}, set(range(1, 12)))
                self.assertTrue(all(0 < len(e[-1]) <= 255 for e in events))

    @skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
    def test_round_trip(self):
        tables = {"PROFILE": "llm_users_test", "FEED": "llm_feed_test"}
        with (
            sim.transaction() as cur,
            patch.multiple(sim, **tables),
            patch.multiple(spark, **tables),
        ):
            cur.execute("""CREATE TEMP TABLE llm_users_test(uid bigint primary key,w3id varchar,name varchar,
            portrait_data jsonb,update_time varchar,last_login_time varchar(255),is_flash smallint,del_flag smallint)""")
            cur.execute("""CREATE TEMP TABLE llm_feed_test(id bigint primary key,uid bigint,update_time varchar,type smallint,
            uni_entity_id varchar(255),entity_context varchar(255),is_flash smallint,del_flag smallint)""")
            rows = sim.batch(self.data, random.Random(15))
            self.assertEqual(sim.write_batch(cur, rows), (5, 55))

            def execute(sql, params):
                cur.execute(sql, params)
                return cur

            for uid, *_ in rows:
                site = SimpleNamespace(
                    uid=str(uid),
                    identity_id="identity",
                    chat_id=LocalStore.chat_id,
                    execute=execute,
                )
                docs, marks, _ = spark.read(site, delta=True)
                self.assertEqual(len(marks), 12)
                self.assertRegex(docs["identity"]["last_login_time"], r"^[0-9]{13}$")
                self.assertEqual(
                    {
                        doc["activity_type"]
                        for key, doc in docs.items()
                        if key != "identity"
                    },
                    set(BY_NAME),
                )
            cur.execute("ALTER TABLE llm_feed_test ADD COLUMN source_id varchar")
            cur.execute("UPDATE llm_users_test SET is_flash=1")
            self.assertEqual(
                sim.write_batch(cur, sim.batch(self.data, random.Random(15))), (0, 30)
            )
            cur.execute("SELECT count(*) FROM llm_users_test WHERE is_flash=0")
            self.assertEqual(cur.fetchone()[0], 5)
            cur.execute("UPDATE llm_users_test SET portrait_data='{}'")
            with self.assertRaisesRegex(ValueError, "拒绝覆盖"):
                sim.write_batch(cur, rows)
            cur.execute("DROP TABLE llm_feed_test,llm_users_test")
