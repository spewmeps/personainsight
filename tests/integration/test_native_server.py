"""End-to-end service boundaries on a temporary openGauss schema, no model network."""

import os
from contextlib import closing
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from personainsight.cli.bootstrap_admin import register_initial_admin
from personainsight.providers.memory.mem0 import runtime
from personainsight.providers.memory.mem0.client import Engine
from personainsight.repositories import database
from sqlalchemy.pool import QueuePool


@skipUnless(os.getenv("TEST_PROFILE_DB") == "1", "requires openGauss")
class NativeServerTests(TestCase):
    def setUp(self):
        from personainsight.api.http_api import create_app

        schema = "native_test_" + uuid4().hex
        admin = self.enterContext(closing(database.connect()))
        admin.autocommit = True
        cur = self.enterContext(admin.cursor())
        cur.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(cur.execute, f"DROP SCHEMA {schema} CASCADE")

        def connect():
            conn = database.connect()
            with conn.cursor() as cursor:
                cursor.execute(f"SET search_path TO {schema}")
            conn.commit()
            return conn

        self.enterContext(patch("personainsight.repositories.local.connect", connect))
        pool = QueuePool(connect)
        self.addCleanup(pool.dispose)
        self.enterContext(patch.object(database, "pool", return_value=pool))
        self.enterContext(
            patch.dict(
                os.environ,
                MEM0_SERVER_URL="",
                MEM0_JWT_SECRET=uuid4().hex,
                MEM0_SERVER_KEY=uuid4().hex,
                LLM_MODEL="test",
                LLM_BASE_URL="http://127.0.0.1:1",
                LLM_API_KEY="test",
                EMBEDDING_MODEL="test",
                VECTOR_DIMENSION="1024",
            )
        )
        self.enterContext(patch.multiple(runtime, _memory=None, _pid=None))
        self.client = self.enterContext(
            TestClient(create_app(), base_url="http://127.0.0.1:8000")
        )
        embedder = runtime.get_memory_instance().embedding_model
        vector = [1.0] + [0.0] * 1023
        self.enterContext(patch.object(embedder, "embed", return_value=vector))
        self.enterContext(
            patch.object(
                embedder, "embed_batch", side_effect=lambda texts: [vector] * len(texts)
            )
        )
        self.credentials = {"email": "owner@example.com", "password": uuid4().hex}
        messages = []
        with patch.dict(
            os.environ,
            ADMIN_USERNAME="Console Owner",
            ADMIN_EMAIL=self.credentials["email"],
            ADMIN_PASSWORD=self.credentials["password"],
        ):
            register_initial_admin(self.client, messages.append)
        self.assertNotIn(self.credentials["password"], str(messages))
        response = self.client.post("/auth/login", json=self.credentials)
        self.assertEqual(response.status_code, 200, response.text)
        self.tokens = response.json()
        self.auth = {"Authorization": "Bearer " + self.tokens["access_token"]}

    def test_user_insights(self):
        from personainsight.core.config import digest, encode
        from personainsight.engine.knowledge import annotate, manifest_entry
        from personainsight.repositories.local import LocalStore
        from personainsight.services.site import Site

        tenant = uuid4().hex
        self.enterContext(
            patch.dict(os.environ, MEM0_TENANT=tenant, INSIGHTS_GRANTS="{}")
        )
        scope = digest([tenant, "extended", None])
        uid = "1789"
        store = LocalStore(scope, uid, extended=True, staging=True)
        with closing(store.db):
            store.set("instance", uuid4().hex)
            store.set("spark_articles", {})
            store.set("spark_keys", [store.identity_id, "activity:a"])
            store.put(store.identity_id, {"w3id": "account17", "name": "测试用户"})
            store.put(
                "activity:a", {"activity_type": "关注的技术要素", "topic": "计算"}
            )
        site = Site(uid, "extended")
        with closing(site.db), closing(site.engine):
            claims = [
                {"kind": "memory", "field": "interests", "text": "明确关注计算"},
                {
                    "kind": "observation",
                    "field": "technical_interest",
                    "group": "reading",
                    "article_count": 1,
                    "text": "观察到计算兴趣",
                },
                {"kind": "profile", "field": "interests", "text": "兴趣画像"},
            ]
            for claim in claims:
                claim["refs"] = ["activity:a"]
            annotate(site, claims, None, site.visible())
            entries = {site.engine.write(c): manifest_entry(c) for c in claims}
            site.set(
                "published",
                {
                    "version": site.version(),
                    "summary_inputs": {"profiles": {}},
                    "as_of": site.now.isoformat(),
                    "memories": entries,
                },
            )
            url = "/api/v1/users/insights"
            sections = ["raw_data", "panorama", "memories", "observations", "profiles"]

            def query(headers, **kwargs):
                return self.client.post(url, headers=headers, json=kwargs)

            result = (
                query(self.auth, uid=uid, include=sections).raise_for_status().json()
            )
            self.assertEqual(result["status"], "success")
            self.assertEqual(
                result["data"],
                query(self.auth, w3id="account17", include=sections).json()["data"],
            )
            for section in sections[2:]:
                self.assertEqual(result["data"][section]["total"], 1)
            self.assertEqual(query(self.auth, w3id="account").status_code, 404)
            key = (
                self.client.post(
                    "/api-keys", headers=self.auth, json={"label": "insights"}
                )
                .raise_for_status()
                .json()
            )
            headers = {"X-API-Key": key["key"]}
            self.assertEqual(
                query(headers, uid=uid, include=["profiles"]).status_code, 403
            )
            grant = {
                "tenant": tenant,
                "uids": [uid],
                "scopes": ["insights:profile:read"],
            }
            with patch.dict(os.environ, INSIGHTS_GRANTS=encode({key["id"]: grant})):
                self.assertEqual(
                    query(headers, w3id="account17", include=["profiles"]).status_code,
                    200,
                )
                self.assertEqual(
                    query(headers, uid=uid, include=["raw_data"]).status_code, 403
                )
                grant["uids"] = ["999"]
                with patch.dict(os.environ, INSIGHTS_GRANTS=encode({key["id"]: grant})):
                    self.assertEqual(
                        query(
                            headers, w3id="account17", include=["profiles"]
                        ).status_code,
                        404,
                    )
            site.set("blocked", ["计算"])
            data = query(self.auth, uid=uid).json()["data"]
            self.assertEqual(data["profiles"]["status"], "stale")
            self.assertEqual(data["panorama"]["dimensions"], [])
            site.set("spark_deleted", True)
            self.assertEqual(query(self.auth, uid=uid).status_code, 404)

    def test_repeat_bootstrap_preserves_account(self):
        messages = []
        with patch.dict(
            os.environ,
            ADMIN_USERNAME="New",
            ADMIN_EMAIL="new@example.com",
            ADMIN_PASSWORD=uuid4().hex,
        ):
            register_initial_admin(self.client, messages.append)
        self.assertIn("跳过", messages[0])
        self.client.post("/auth/login", json=self.credentials).raise_for_status()
        profile = (
            self.client.get("/auth/me", headers=self.auth).raise_for_status().json()
        )
        self.assertEqual(profile["email"], self.credentials["email"])
        self.assertEqual(profile["name"], "Console Owner")
        self.assertEqual(profile["role"], "admin")

    def test_credentials(self):
        c = self.client
        self.assertEqual(c.get("/memories").status_code, 401)
        self.assertEqual(c.get("/requests", headers=self.auth).status_code, 404)
        self.assertEqual(
            c.get("/site/console/options", headers=self.auth).status_code, 200
        )
        self.assertNotIn("api_key", c.get("/configure", headers=self.auth).text)
        self.assertEqual(
            c.post(
                "/auth/register", json={**self.credentials, "name": "Next"}
            ).status_code,
            403,
        )
        refreshed = {"refresh_token": self.tokens["refresh_token"]}
        renewed = c.post("/auth/refresh", json=refreshed)
        self.assertEqual(renewed.status_code, 200)
        self.assertEqual(c.post("/auth/refresh", json=refreshed).status_code, 401)
        self.assertEqual(c.get("/auth/me", headers=self.auth).status_code, 401)
        c.post(
            "/auth/logout", json={"refresh_token": renewed.json()["refresh_token"]}
        ).raise_for_status()
        self.assertEqual(
            c.get(
                "/auth/me",
                headers={"Authorization": "Bearer " + renewed.json()["access_token"]},
            ).status_code,
            401,
        )
        auth = {
            "Authorization": "Bearer "
            + c.post("/auth/login", json=self.credentials).json()["access_token"]
        }
        c.post(
            "/auth/change-password",
            headers=auth,
            json={
                "current_password": self.credentials["password"],
                "new_password": uuid4().hex,
            },
        ).raise_for_status()
        self.assertEqual(c.get("/auth/me", headers=auth).status_code, 401)
        self.assertEqual(c.post("/auth/login", json=self.credentials).status_code, 401)

    def test_key_scope_and_crud(self):
        c = self.client
        key = (
            c.post("/api-keys", headers=self.auth, json={"label": "app"})
            .raise_for_status()
            .json()
        )
        headers = {"X-API-Key": key["key"]}
        self.assertNotIn(key["key"], c.get("/api-keys", headers=self.auth).text)
        self.assertEqual(
            c.get("/site/console/options", headers=headers).status_code, 403
        )
        self.assertEqual(
            c.get("/memories?user_id=another", headers=headers).status_code, 403
        )
        body = {"messages": [{"role": "user", "content": "alpha"}], "infer": False}
        mid = (
            c.post("/memories", headers=headers, json=body)
            .raise_for_status()
            .json()["results"][0]["id"]
        )
        self.assertEqual(
            c.get("/memories/" + mid, headers=headers).json()["memory"], "alpha"
        )
        c.put(
            "/memories/" + mid, headers=headers, json={"text": "beta"}
        ).raise_for_status()
        self.assertTrue(c.get("/memories/" + mid + "/history", headers=headers).json())
        self.assertTrue(
            c.post("/search", headers=headers, json={"query": "beta"})
            .raise_for_status()
            .json()["results"]
        )
        self.assertEqual(
            c.get("/entities", headers=headers).json()[0]["total_memories"], 1
        )
        c.delete("/memories/" + mid, headers=headers).raise_for_status()
        self.assertEqual(c.get("/memories/" + mid, headers=headers).status_code, 404)
        c.delete("/api-keys/" + key["id"], headers=self.auth).raise_for_status()
        self.assertEqual(c.get("/memories", headers=headers).status_code, 401)

    def test_admin_listing_excludes_other_tenant(self):
        Engine("123-extended-0123456789abcdef").add(
            "private", {"write_key": "hidden"}, False
        )
        Engine("plain").add("public", {"topic": "work"}, False)
        for path in ["/site/index/dashboard", "/memories?topic=work"]:
            page = self.client.get(path, headers=self.auth).raise_for_status().json()
            self.assertEqual([item["memory"] for item in page["results"]], ["public"])
        self.assertEqual(
            self.client.get("/memories?topic=other", headers=self.auth).json()["count"],
            0,
        )
        rows = self.client.get("/entities", headers=self.auth).raise_for_status().json()
        self.assertEqual([item["id"] for item in rows], ["plain"])

    def test_direct_engine(self):
        engine = Engine("test-subject")
        with patch.object(
            Engine, "request", side_effect=AssertionError("unexpected HTTP")
        ):
            mid = engine.add(
                "alpha", {"knowledge_level": "fact", "write_key": "test"}, False
            )["results"][0]["id"]
            self.assertEqual(engine.rows()[0]["id"], mid)
            self.assertEqual(engine.lookup([mid])[0]["memory"], "alpha")
            self.assertTrue(engine.history(mid))
            engine.mutate(mid, {"text": "beta"})
            self.assertEqual(engine.rows("beta")[0]["memory"], "beta")
            self.assertEqual(
                self.client.delete("/memories/" + mid, headers=self.auth).status_code,
                409,
            )
            engine.mutate(mid)
            self.assertEqual(engine.rows(), [])

    def test_remote_publisher_and_local_parity(self):
        c = self.client
        with patch.dict(os.environ, MEM0_SERVER_URL="http://127.0.0.1:8000"):
            remote = Engine("remote-test")
        remote.client = c
        c.headers["X-API-Key"] = os.environ["MEM0_SERVER_KEY"]
        self.assertTrue(remote.remote)
        self.assertEqual(c.get("/entities").status_code, 403)
        self.assertEqual(
            c.post(
                "/site/index/page",
                headers={"X-Site-Subject": "other"},
                json={"user_id": remote.subject},
            ).status_code,
            403,
        )
        with self.assertRaises(PermissionError):
            Engine("one").index("page", user_id="two")
        self.assertEqual(c.get("/site/console/options").status_code, 403)
        mid = remote.add(
            "text", {"write_key": "first", "knowledge_level": "fact"}, False
        )["results"][0]["id"]
        self.assertTrue(remote.history(mid))
        self.assertEqual(remote.lookup([mid]), Engine(remote.subject).lookup([mid]))
        self.assertEqual(remote.rows(), Engine(remote.subject).rows())
        self.assertEqual(remote.rows("text")[0]["id"], mid)
        remote.mutate(mid, {"text": "changed"})
        self.assertEqual(remote.rows()[0]["memory"], "changed")
        remote.mutate(mid)
        self.assertEqual(remote.rows(), [])
        self.assertEqual(remote.history(mid), [])
        self.assertEqual(
            c.post(
                "/site/index/page",
                headers={"X-API-Key": "wrong"},
                json={"user_id": remote.subject},
            ).status_code,
            401,
        )

    def test_batch_and_isolation(self):
        engine = Engine("one")
        batch = [
            {"text": word, "metadata": {"knowledge_level": "fact", "write_key": word}}
            for word in ("alpha", "beta")
        ]
        ids = engine.index("documents", user_id=engine.subject, items=batch)["ids"]
        self.assertEqual(len(ids), 2)
        self.assertEqual(Engine("two").lookup(ids), [])
        with self.assertRaises(KeyError):
            Engine("two").mutate(ids[0])
        self.assertEqual(len(engine.lookup(ids)), 2)
        self.assertEqual(
            self.client.delete("/memories", headers=self.auth).status_code, 400
        )

    def test_legacy_key_and_wrong_token_type(self):
        from personainsight.security.identity import KEYS, hashed

        uid = self.client.get("/auth/me", headers=self.auth).json()["id"]
        key = "m0sk_" + uuid4().hex
        with database.transaction() as cur:
            cur.execute(
                f"INSERT INTO {KEYS}(id,key_prefix,key_hash,label,created_by,created_at) VALUES(%s,%s,%s,'legacy',%s,current_timestamp)",
                (str(uuid4()), key[:12], hashed(key), uid),
            )
        headers = {"X-API-Key": key}
        self.assertEqual(self.client.get("/memories", headers=headers).status_code, 200)
        self.assertEqual(
            self.client.get(
                "/auth/me",
                headers={"Authorization": "Bearer " + self.tokens["refresh_token"]},
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/api/v1/tools", headers=self.auth).status_code, 401
        )
        self.assertEqual(self.client.get("/auth/me", headers=headers).status_code, 401)
