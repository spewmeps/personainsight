"""Local SDK by default; explicit remote deployments use authenticated HTTP."""

import os
from contextlib import nullcontext
from functools import cached_property

import httpx

from personainsight.core.config import digest
from personainsight.core.credentials import SERVER_URL, secret
from personainsight.engine.knowledge import metadata
from personainsight.observability.telemetry import propagation
from personainsight.workers.pools import bounded_map


def remote_enabled():
    return bool(os.getenv("MEM0_SERVER_URL"))


class Engine:
    def __init__(self, subject):
        self.subject = subject
        self.remote = remote_enabled()
        if self.remote and not os.getenv("MEM0_SERVER_KEY"):
            from personainsight.core.resources import API_URL

            if SERVER_URL != API_URL:
                raise ValueError("远程 API 需要 MEM0_SERVER_KEY")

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
        response = self.client.request(method, path, headers=headers, **kwargs)
        response.raise_for_status()
        return response.json()

    def history(self, mid):
        if not self.remote:
            from personainsight.services.memory import history

            try:
                return history(mid, self.subject)
            except KeyError:
                return []
        try:
            return self.request("GET", f"/memories/{mid}/history")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return []
            raise

    def purge(self, owner):
        return self.index("purge", owner=owner, subject=self.subject)

    def index(self, operation, **data):
        if data.get("subject" if operation == "purge" else "user_id") != self.subject:
            raise PermissionError("索引主体不匹配")
        if self.remote:
            return self.request("POST", "/site/index/" + operation, json=data)
        from personainsight.services import index

        model, execute = {
            "purge": (index.Purge, index.purge),
            "page": (index.Page, index.page),
            "documents": (index.Batch, index.add_documents),
            "lookup": (index.Lookup, index.lookup),
        }[operation]
        return execute(model.model_validate(data))

    def mutate(self, mid, changes=None):
        if self.remote:
            return self.request(
                "DELETE" if changes is None else "PUT",
                "/memories/" + mid,
                **({} if changes is None else {"json": changes}),
            )
        from personainsight.services.memory import mutate

        return mutate(mid, self.subject, changes, publisher=True)

    def clear_experiment(self):
        if self.remote:
            return self.request("DELETE", "/site/experiments/" + self.subject)
        from personainsight.services.memory import clear_experiment

        return clear_experiment(self.subject)

    def page(self, filters, **options):
        return self.index("page", user_id=self.subject, filters=filters, **options)

    def search(self, query, filters, limit, search_time=None):
        filters = {**filters, "user_id": self.subject}
        if not self.remote:
            from personainsight.services.memory import search

            return search(query, filters, search_time, top_k=limit, threshold=0.0)
        payload = {"query": query, "filters": filters, "top_k": limit, "threshold": 0.0}
        if search_time:
            payload["search_time"] = search_time.model_dump(mode="json")
        return self.request("POST", "/search", json=payload)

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
            if self.remote:
                rows = self.request(
                    "GET", "/memories", params={**filters, "top_k": 1000}
                )["results"]
            else:
                from personainsight.providers.memory.mem0.runtime import (
                    get_memory_instance,
                )

                rows = get_memory_instance().get_all(filters=filters, top_k=1000)[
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
            rows = self.search(query, filters, limit, search_time)["results"]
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
        payload = {
            "messages": [{"role": "user", "content": text}],
            "user_id": self.subject,
            "metadata": metadata,
            "infer": infer,
        }
        if self.remote:
            return self.request("POST", "/memories", json=payload)
        from personainsight.services.memory import add

        return add(**payload)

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
                self.index("lookup", user_id=self.subject, ids=ids[i : i + 250])[
                    "results"
                ]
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
            response = self.index("documents", user_id=self.subject, items=items)
            return dict(zip(keys, response["ids"], strict=True))

        def update(item):
            mid, text, target = item
            self.mutate(mid, {"text": text, "metadata": target})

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
                self.mutate(mid)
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
