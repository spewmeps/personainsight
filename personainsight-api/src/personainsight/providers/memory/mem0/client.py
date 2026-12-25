"""Authenticated HTTP client for Mem0 OSS."""

import os
from contextlib import nullcontext
from functools import cached_property

import httpx

from personainsight.core.config import digest
from personainsight.core.credentials import SERVER_URL, secret
from personainsight.engine.knowledge import metadata
from personainsight.observability.telemetry import propagation
from personainsight.workers.pools import bounded_map


class Engine:
    def __init__(self, subject):
        self.subject = subject
        self.task_id = None

    @cached_property
    def client(self):
        return httpx.Client(
            base_url=SERVER_URL,
            headers={"X-API-Key": secret("server.key")},
            timeout=float(os.getenv("MEM0_API_TIMEOUT", "180")),
            trust_env=False,
        )

    def request(self, method, path, **kwargs):
        headers = {"X-Site-Subject": self.subject}
        propagation.inject(headers)
        if self.task_id:
            headers["X-Site-Task"] = self.task_id
        response = self.client.request(method, path, headers=headers, **kwargs)
        response.raise_for_status()
        return response.json()

    def history(self, mid):
        return self.request("GET", f"/memories/{mid}/history")

    def page(self, filters, **options):
        return self.request(
            "POST",
            "/site/index/page",
            json={"user_id": self.subject, "filters": filters, **options},
        )

    def rows(
        self,
        query=None,
        *,
        knowledge_level=None,
        profile_type=None,
        status=None,
        limit=20,
        search_time=None,
        **extra,
    ):
        extra.update(
            {
                k: v
                for k, v in {
                    "knowledge_level": knowledge_level,
                    "profile_type": profile_type,
                    "status": status,
                }.items()
                if v
            }
        )
        filters = {**extra, "user_id": self.subject}
        if (
            query is None
            and knowledge_level in ("profile", "observation")
            and extra.keys() <= {"knowledge_level", "profile_type", "status"}
        ):
            rows = self.request("GET", "/memories", params={**filters, "top_k": 1000})[
                "results"
            ]
        elif query is None:
            rows = []
            cursor = None
            while True:
                page = self.page(extra, mode="audit", limit=250, cursor=cursor)
                rows.extend(page["results"])
                cursor = page["cursor"]
                if not cursor:
                    break
            if len(rows) != page["count"] or len({r["id"] for r in rows}) != len(rows):
                raise RuntimeError("索引分页期间发生变化")
        else:
            rows = self.request(
                "POST",
                "/search",
                json={
                    "query": query,
                    "filters": filters,
                    "top_k": limit,
                    "threshold": 0.0,
                    **(
                        {"search_time": search_time.model_dump(mode="json")}
                        if search_time
                        else {}
                    ),
                },
            )["results"]
        if any(row.get("user_id") != self.subject for row in rows):
            raise RuntimeError("Mem0 主体校验失败")
        if any(
            (row.get("metadata") or {}).get(k) != v
            for row in rows
            for k, v in extra.items()
        ):
            raise RuntimeError("Mem0 层级过滤失败")
        return rows

    def add(self, text, metadata, infer):
        return self.request(
            "POST",
            "/memories",
            json={
                "messages": [{"role": "user", "content": text}],
                "user_id": self.subject,
                "metadata": metadata,
                "infer": infer,
            },
        )

    def write(self, claim):
        meta = metadata(claim)
        result = self.add(claim["text"], meta, False)["results"]
        if len(result) != 1 or result[0]["memory"] != claim["text"]:
            raise RuntimeError("Mem0 写入结果异常")
        return result[0]["id"]

    def lookup(self, ids):
        ids = list(ids)
        rows = []
        for i in range(0, len(ids), 250):
            rows.extend(
                self.request(
                    "POST",
                    "/site/index/lookup",
                    json={"user_id": self.subject, "ids": ids[i : i + 250]},
                )["results"]
            )
        return rows

    def reconcile(
        self,
        claims,
        *,
        previous=None,
        journal=None,
        existing=None,
        resources=None,
        partial=False,
    ):
        wanted = {digest(c): c for c in claims}
        ids = {}
        if existing is None:
            existing = self.rows()
        by_type = {
            c["metadata"]["profile_type"]: key
            for key, c in wanted.items()
            if c["kind"] == "profile"
        }
        by_document = {
            c["metadata"]["document_id"]: key
            for key, c in wanted.items()
            if c["kind"] == "fact"
        }
        legacy = {}
        # Adding evidence dates to an unchanged claim is a metadata migration.
        from personainsight.engine.knowledge import fingerprint

        by_content = {
            fingerprint(c): key for key, c in wanted.items() if c["kind"] != "fact"
        }
        for entry in (previous or {}).get("memories", {}).values():
            if entry.get("fingerprint") in by_content:
                legacy[entry["write_key"]] = by_content[entry["fingerprint"]]
        updates = []
        stale = []
        for row in existing:
            meta = row.get("metadata") or {}
            old = meta.get("write_key")
            if not old:
                continue
            key = old if old in wanted else legacy.get(old)
            if not key and meta.get("knowledge_level") == "fact":
                key = by_document.get(meta.get("document_id"))
            if not key and meta.get("knowledge_level") == "profile":
                key = by_type.get(meta.get("profile_type"))
            if not key or key in ids:
                stale.append(row["id"])
                continue
            claim = wanted[key]
            target = metadata(claim)
            if row["memory"] != claim["text"] or any(
                meta.get(k) != v for k, v in target.items()
            ):
                # Mem0 merges metadata. Clear optional attributes removed by a revision.
                for field in (
                    "evidence_start_at",
                    "evidence_end_at",
                    "evidence_end_day",
                    "article_id",
                    "title_at_event",
                    "topic",
                    "source_code",
                    "event_date",
                    "event_day",
                    "event_ms",
                    "occurred_at",
                ):
                    if field in meta and field not in target:
                        target[field] = None
                if journal:
                    journal.track(row["id"], claim)
                updates.append((row["id"], claim["text"], target))
            elif journal:
                journal.counts["kept"] += 1
            ids[key] = row["id"]
        from concurrent.futures import ThreadPoolExecutor

        pending = [k for k, c in wanted.items() if k not in ids and c["kind"] == "fact"]

        def batch(keys):
            if len(keys) == 1:
                key = keys[0]
                return {key: self.write(wanted[key])}
            items = [
                {"text": wanted[k]["text"], "metadata": metadata(wanted[k])}
                for k in keys
            ]
            response = self.request(
                "POST",
                "/site/index/documents",
                json={"user_id": self.subject, "items": items},
            )
            return dict(zip(keys, response["ids"], strict=True))

        def update(item):
            mid, text, target = item
            self.request(
                "PUT", "/memories/" + mid, json={"text": text, "metadata": target}
            )

        limit = resources.limits.batches if resources else 3
        with (
            nullcontext(resources.batches) if resources else ThreadPoolExecutor(limit)
        ) as pool:
            for _ in bounded_map(pool, update, updates, limit):
                if journal:
                    journal.counts["updated"] += 1
            groups = (pending[i : i + 10] for i in range(0, len(pending), 10))
            for group in bounded_map(pool, batch, groups, limit):
                ids.update(group)
                if journal:
                    journal.counts["inserted"] += len(group)
            derived = ([key] for key in wanted if key not in ids)
            for group in bounded_map(pool, batch, derived, limit):
                ids.update(group)
                if journal:
                    journal.counts["inserted"] += 1
        if journal:
            # Also clear orphaned history if an indexed row disappeared out of band.
            absent = set((previous or {}).get("memories", {})) - {
                r["id"] for r in existing
            }
            journal.purge(set(stale) | absent)
        else:
            for mid in stale:
                self.request("DELETE", "/memories/" + mid)
        mapping = {mid: wanted[key] for key, mid in ids.items()}
        actual = {
            r["id"]: r
            for r in (self.lookup(mapping) if partial else self.rows())
            if (r.get("metadata") or {}).get("write_key")
        }
        if actual.keys() != mapping.keys() or any(
            actual[mid]["memory"] != c["text"]
            or any(actual[mid]["metadata"].get(k) != v for k, v in metadata(c).items())
            for mid, c in mapping.items()
        ):
            raise RuntimeError("Mem0 发布前对账失败")
        return mapping

    def close(self):
        if "client" in self.__dict__:
            self.__dict__.pop("client").close()
