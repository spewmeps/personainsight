import json
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import Mock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from personainsight.api.application import build_app
from personainsight.api.v1 import insights
from personainsight.core.config import digest, timestamp
from personainsight.engine.knowledge import annotate, manifest_entry, metadata
from personainsight.models.insights import Query
from personainsight.repositories.insights import resolve
from personainsight.security.identity import Identity, verify_auth

URL = "/api/v1/users/insights"
ALL = ["raw_data", "panorama", "memories", "observations", "profiles"]


class InsightsTests(TestCase):
    def setUp(self):
        self.app = build_app()
        self.client = TestClient(self.app)
        self.actor = Identity("admin", "admin", "session")
        self.app.dependency_overrides[verify_auth] = lambda: self.actor
        self.site = site = Mock(uid="17", subject="subject", identity_id="identity")
        site.now = timestamp("2026-12-20T10:00:00+08:00")
        site.version.return_value = "v"
        site.sync_status.return_value = {"state": "succeeded"}
        site.publication_current.side_effect = lambda pub: bool(
            pub and pub["version"] == "v"
        )
        self.store = {"blocked": ["masked"]}
        site.get.side_effect = self.store.get
        self.docs = {
            "identity": {"name": "张三", "w3id": "A17", "department": "技术部"},
            "a": {
                "action": "view",
                "occurred_at": "2026-12-10T14:00:00+08:00",
                "excerpt": "private",
            },
            "b": {
                "action": "view",
                "occurred_at": "2026-12-15T08:00:00+08:00",
                "valid_until": "2026-12-26T11:00:00+08:00",
            },
            "old": {"action": "view", "occurred_at": "2026-11-20T18:00:00+08:00"},
            "future": {"action": "like", "occurred_at": "2026-12-21T00:00:00+08:00"},
            "blocked": {"action": "like", "title": "masked"},
            "chat:x": {"role": "user", "consent": False, "content": "hidden"},
            "first": {
                "activity_type": "关注的技术要素",
                "topic": "AI",
                "occurred_at": "2026-11-01T00:00:00+08:00",
            },
            "last": {
                "activity_type": "关注的技术要素",
                "topic": "AI",
                "occurred_at": "2026-11-02T00:00:00+08:00",
                "active": False,
            },
            "active": {"activity_type": "关注的技术要素", "topic": "计算"},
        }
        site.visible.return_value = self.docs
        claims = [
            {
                "kind": "memory",
                "field": "interests",
                "topic": "计算",
                "text": "关注计算",
                "refs": ["active"],
            },
            {
                "kind": "observation",
                "field": "technical_interest",
                "group": "reading",
                "article_count": 2,
                "text": "近期浏览",
                "refs": ["a", "b"],
            },
            {
                "kind": "profile",
                "field": "interests",
                "text": "技术兴趣",
                "refs": ["a"],
            },
        ]
        annotate(site, claims, None, self.docs)
        self.rows = {
            c["kind"]: {
                "id": c["kind"],
                "user_id": site.subject,
                "metadata": metadata(c),
                "memory": c["text"],
            }
            for c in claims
        }
        self.store["published"] = {
            "version": "v",
            "memories": {c["kind"]: manifest_entry(c) for c in claims},
        }
        site.engine.lookup.side_effect = lambda ids: [self.rows[mid] for mid in ids]
        self.open = self.enterContext(
            patch.object(insights, "open_subject", return_value=nullcontext(site))
        )
        self.enterContext(
            patch.dict(
                "os.environ",
                {
                    "MEM0_TENANT": "tenant",
                    "INSIGHTS_GRANTS": "{}",
                    "MEM0_JWT_SECRET": "test-only",
                },
            )
        )

    def post(self, **kwargs):
        return self.client.post(URL, json={"uid": "17", **kwargs})

    def test_contract(self):
        for body in (
            {},
            {"uid": "17", "w3id": "A17"},
            {"uid": 17},
            {"wid": "A17"},
            {"w3id": " "},
            {"uid": "17", "include": []},
            {
                "uid": "17",
                "include": ["raw_data"],
                "options": {"raw_data": {"start": "2026-12-10", "end": "2026-12-09"}},
            },
        ):
            self.assertEqual(self.client.post(URL, json=body).status_code, 422)
        self.open.assert_not_called()
        self.assertIn(URL, self.app.openapi()["paths"])
        del self.app.dependency_overrides[verify_auth]
        self.assertEqual(self.post().status_code, 401)

    def test_all_dimensions_and_expiry(self):
        response = self.client.post(
            URL, json={"w3id": "A17", "include": ALL, "expand_evidence": True}
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["request_id"], response.headers["X-Request-ID"])
        self.assertEqual(result["status"], "success")
        data = result["data"]
        self.assertEqual(set(data), set(ALL))
        raw = {r["id"]: r["state"] for r in data["raw_data"]["items"]}
        self.assertEqual(raw["old"], "expired")
        self.assertEqual(raw["first"], "superseded")
        self.assertEqual(raw["last"], "ended")
        self.assertFalse({"blocked", "future", "chat:x"} & raw.keys())
        groups = {g["code"]: g for g in data["panorama"]["dimensions"]}
        self.assertEqual(set(groups), {"browse", "follow_tech"})
        self.assertEqual(groups["browse"]["active_count"], 2)
        self.assertEqual(
            groups["browse"]["items"][1]["expires_at"], "2027-01-09T00:00:00+08:00"
        )
        self.assertEqual(
            data["panorama"]["summary"]["next_expiration_at"],
            "2026-12-26T11:00:00+08:00",
        )
        self.assertIsNone(groups["follow_tech"]["items"][0]["expires_at"])
        self.assertEqual(data["memories"]["items"][0]["type"], "explicit_interest")
        self.assertEqual(
            data["observations"]["items"][0]["direction"], "technical_interest"
        )
        profile = data["profiles"]["items"][0]
        self.assertEqual(profile["profile_type"], "interest")
        self.assertEqual(profile["evidence"]["sources"]["a"], self.docs["a"])

    def test_default_and_partial(self):
        self.store["published"]["version"] = "old"
        result = self.post().json()
        self.assertEqual(result["status"], "partial")
        self.assertNotIn("raw_data", result["data"])
        self.assertEqual(result["data"]["profiles"], {"status": "stale", "items": []})
        self.store["published"] = None
        self.assertEqual(self.post().json()["data"]["memories"]["status"], "pending")
        self.site.engine.lookup.assert_not_called()

    def test_invalid_content_and_invisible_evidence(self):
        self.rows["profile"]["memory"] = "tampered"
        del self.docs["active"]
        result = self.post().json()
        self.assertEqual(result["data"]["profiles"], {"status": "failed", "items": []})
        self.assertEqual(result["data"]["memories"]["total"], 0)
        self.assertEqual(result["data"]["observations"]["total"], 1)

    def test_paging_and_changed_filters(self):
        options = {
            "source_codes": ["browse"],
            "limit": 1,
            "start": "2026-12-10",
            "end": "2026-12-16",
        }

        def read():
            return self.post(include=["raw_data"], options={"raw_data": options})

        raw = read().json()["data"]["raw_data"]
        self.assertEqual(raw["total"], 2)
        options["cursor"] = raw["pagination"]["next_cursor"]
        self.assertEqual(read().json()["data"]["raw_data"]["items"][0]["id"], "a")
        options["start"] = "2026-12-09"
        self.assertEqual(read().status_code, 409)
        panorama = {"limit": 1}

        def group():
            return self.post(
                include=["panorama"], options={"panorama": panorama}
            ).json()["data"]["panorama"]["dimensions"][0]

        first = group()
        panorama["cursors"] = {"browse": first["pagination"]["next_cursor"]}
        self.assertEqual(group()["items"][0]["source_id"], "a")
        self.assertEqual(group()["validity"], first["validity"])

    def test_changed_snapshot(self):
        self.site.version.side_effect = ["v", "v2"]
        self.assertEqual(self.post().status_code, 409)

    def test_key_grants(self):
        self.actor = Identity("u", "user", "key", key_id="key1")
        self.assertEqual(self.post().status_code, 403)
        grant = {
            "key1": {
                "tenant": "tenant",
                "uids": ["17"],
                "scopes": ["insights:panorama:read"],
            }
        }
        with patch.dict("os.environ", {"INSIGHTS_GRANTS": json.dumps(grant)}):
            self.assertEqual(self.post(include=["raw_data"]).status_code, 403)
            self.assertEqual(
                self.post(include=["panorama"], expand_evidence=True).status_code, 403
            )
            response = self.post(include=["panorama"])
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("private", response.text)
            self.assertEqual(self.open.call_args.args[1], {"17"})

    @patch("personainsight.repositories.insights.transaction")
    def test_exact_scoped_lookup_and_ambiguity(self, transaction):
        cur = transaction.return_value.__enter__.return_value
        prefix = digest(["tenant", "extended", None]) + ":"
        rows = [
            (prefix + uid, '"i"', '{"w3id":"A17"}', None, None) for uid in ("17", "18")
        ]
        cur.__iter__.return_value = rows
        with self.assertRaises(HTTPException) as exc:
            resolve(Query(w3id="A17"), None)
        self.assertEqual(exc.exception.status_code, 409)
        cur.__iter__.return_value = rows[:1]
        self.assertEqual(resolve(Query(w3id="A17"), {"17"})[0], "17")
        sql, args = cur.execute.call_args.args
        self.assertIn("trim(r.body::json->>'w3id')=%s", sql)
        self.assertEqual(args[:3], (prefix + "%", "A17", (prefix + "17",)))
        cur.__iter__.return_value = []
        with self.assertRaises(HTTPException) as exc:
            resolve(Query(uid="999"), None)
        self.assertEqual(exc.exception.status_code, 404)
