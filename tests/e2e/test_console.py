"""Read-only checks against the deployed console and request tracing."""

import json
from datetime import datetime

import httpx
from personainsight.core.config import TZ
from personainsight.core.credentials import SERVER_URL, secret


def run():
    with httpx.Client(base_url=SERVER_URL, trust_env=False, timeout=30) as c:
        base = "/site/console/"
        assert c.get(base + "options").status_code == 401
        assert c.get(base + "users").status_code == 401
        c.headers.update({"X-API-Key": secret("server.key")})
        accounts = c.get(base + "options").raise_for_status().json()["accounts"]

        summary = c.get(base + "users").raise_for_status().json()
        users = summary["users"]
        assert {r["uid"] for r in users} == {
            a["uid"] for a in accounts if a["dataset"] == "extended"
        }
        assert len(users) == sum(summary["counts"].values())
        assert summary["daily"][-1]["active"] == sum(u["active"] for u in users)

        def read(view, uid="100001", **params):
            response = c.get(
                base + "records", params={"uid": uid, "view": view, **params}
            )
            response.raise_for_status()
            return response.json()

        for account in accounts:
            scope = {k: account[k] for k in ("uid", "dataset")}
            res = c.get(base + "overview", params=scope).raise_for_status()
            data = res.json()
            assert data["current"] and data["sync"]["state"] == "succeeded"
            assert read("memories", **scope)["count"] == sum(data["counts"].values())
            assert read("sources", **scope)["count"] == data["sources"]
            logs = read("requests", keyword=res.headers["X-Request-ID"], **scope)
            assert logs["count"] == 1
            log = logs["results"][0]
            assert "request_input" not in log and "response_output" not in log
            detail = read("requests", item=log["id"], **scope)["results"][0]
            assert json.loads(detail["request_input"])["query"] == scope
            assert '"uid": "' + scope["uid"] + '"' in detail["response_output"]
            print("PASS", scope, data["counts"])
        assert (
            c.get(
                base + "records", params={"view": "sources", "uid": "10000"}
            ).status_code
            == 404
        )
        assert (
            c.get(
                base + "records",
                params={
                    "view": "jobs",
                    "uid": "100001",
                    "start": "2026-12-25",
                    "end": "2026-12-24",
                },
            ).status_code
            == 400
        )
        for v in [
            "messages",
            "timeline",
            "archive",
            "notes",
            "observations",
            "pending",
            "changes",
            "deletions",
            "audits",
            "requests",
            "jobs",
        ]:
            read(v)
        for uid in ("100001", "100002"):
            questions = read("sources", uid, source="AI助手提问", limit=250)["results"]
            sessions = read("messages", uid, limit=250)
            by_id = {q["id"]: q["body"] for q in questions}
            assert (
                sessions["question_count"]
                == len(questions)
                == sum(s["questions"] for s in sessions["results"])
            )
            assert sessions["count"] == len({q["session_id"] for q in by_id.values()})
            assert read("messages", uid, limit=1)["question_count"] == len(questions)
            times = [r["event_at"] for r in sessions["results"]]
            assert times == sorted(times, reverse=True)
            if not questions:
                assert sessions["results"] == []
                print("PASS empty conversations", uid)
                continue
            example = sessions["results"][0]
            turns = read("messages", uid, item=example["id"])["results"][0]["turns"]
            assert len(turns) == example["questions"]
            assert turns == sorted(turns, key=lambda t: t["event_at"])
            for turn in turns:
                doc = by_id[turn["source_id"]]
                assert doc["consent"] and doc["role"] == "user"
                assert (
                    doc["session_id"] == example["id"]
                    and doc["content"] == turn["content"]
                )
            assert (
                read("messages", uid, keyword=turns[0]["content"])["question_count"]
                >= 1
            )
            assert not read("messages", uid, clock="event_at", end="2000-01-01")[
                "count"
            ]
            print(
                "PASS authorized conversations", uid, sessions["count"], len(questions)
            )
        assert not read("messages", "100002", item="S100001-21")["results"]
        a = read("profiles")["results"][0]
        profile = read("profiles", item=a["id"])["results"][0]
        assert profile["evidence"]
        key = profile["evidence"][0]["id"]
        original = read(
            "archive" if key.startswith("profile:") else "sources", item=key
        )["results"][0]
        assert any(r["id"] == a["id"] for r in original["related"])
        assert not read("profiles", "100002", item=a["id"])["results"]
        print("PASS evidence, reverse lookup and cross-user isolation")
        first = read("facts", limit=5)["results"]
        day = (
            datetime.fromisoformat(first[0]["created_at"])
            .astimezone(TZ)
            .date()
            .isoformat()
        )
        assert read("facts", start=day, end=day)["count"]
        assert not read("facts", end="2000-01-01")["count"]
        assert not {r["id"] for r in first}.intersection(
            r["id"] for r in read("facts", offset=5, limit=5)["results"]
        )
        for v in ("facts", "sources"):
            selected = read(
                v, source=["浏览内容", "收藏内容"], clock="event_at", start="2026-01-01"
            )
            assert selected["count"] > 0
            assert all(
                (r.get("direction") or r["kind"]) in ("浏览内容", "收藏内容")
                for r in selected["results"]
            )
        assert read("requests", uid="", keyword="site/console")["count"] > 0
        print("PASS Beijing dates, source selection, pagination and trace IDs")


if __name__ == "__main__":
    run()
