"""Bounded extensions to Mem0 for exact event counts and cursor pagination."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from personainsight.models.retrieval import Group, Logic, Periods
from personainsight.providers.memory.mem0.runtime import get_memory_instance
from personainsight.repositories.database import transaction


class IndexErrorResponse(ValueError):
    def __init__(self, status, detail):
        self.status = status
        super().__init__(detail)


FIELDS = {
    "knowledge_level",
    "profile_type",
    "model_key",
    "status",
    "source_type",
    "source_name",
    "article_id",
    "document_id",
    "topic",
    "observation_direction",
    "event_day",
    "source_code",
}


class Document(BaseModel):
    text: str = Field(min_length=1)
    metadata: dict


class Batch(BaseModel):
    user_id: str = Field(min_length=1)
    items: list[Document] = Field(min_length=1, max_length=10)


def add_documents(batch: Batch):
    """Same write path as Mem0 infer=False, with one real embedding request per batch."""
    memory = get_memory_instance()
    if any(
        d.metadata.get("knowledge_level") != "fact" or not d.metadata.get("write_key")
        for d in batch.items
    ):
        raise IndexErrorResponse(400, "Expected managed facts")
    vectors = memory.embedding_model.embed_batch([d.text for d in batch.items])
    ids = []
    # Memory.add(infer=False) accepts one shared metadata object. Only this
    # multi-document path needs per-item metadata and a batched embedding.
    with transaction():
        for d, vector in zip(batch.items, vectors, strict=True):
            meta = {**d.metadata, "user_id": batch.user_id, "role": "user"}
            ids.append(memory._create_memory(d.text, {d.text: vector}, meta))
    return {"ids": ids}


class Lookup(BaseModel):
    user_id: str = Field(min_length=1)
    ids: list[str] = Field(min_length=1, max_length=250)


def lookup(body: Lookup):
    """Publisher verification by ID, always scoped to one subject."""
    table = get_memory_instance().vector_store.collection_name
    with transaction() as cur:
        cur.execute(
            f"SELECT id,payload FROM {table} WHERE subject=%s AND id IN %s",
            (body.user_id, tuple(body.ids)),
        )
        return {
            "results": [
                {
                    "id": mid,
                    "user_id": body.user_id,
                    "memory": p["data"],
                    "metadata": {
                        k: v
                        for k, v in p.items()
                        if k not in ("data", "text_lemmatized", "user_id")
                    },
                }
                for mid, p in cur
            ]
        }


class Page(BaseModel):
    user_id: str = Field(min_length=1)
    filters: dict[str, str | int] = Field(default_factory=dict)
    start: date | None = None
    end: date | None = None
    cursor: list[int | str | None] | None = None
    limit: int = Field(default=10, ge=0, le=250)
    logic: Logic | None = None
    group_by: Group | None = None
    periods: Periods | None = None
    mode: Literal["events", "audit"] = "events"


def page(request: Page):
    if request.filters.keys() - FIELDS or request.user_id == "*":
        raise IndexErrorResponse(400, "Invalid filter")
    store = get_memory_instance().vector_store
    events = request.mode == "events"
    if request.cursor and (
        len(request.cursor) != (2 if events else 1)
        or not isinstance(request.cursor[-1], str)
        or (events and type(request.cursor[0]) is not int)
    ):
        raise IndexErrorResponse(400, "Invalid cursor")
    if (request.periods or request.group_by) and (
        not events
        or request.filters.get("knowledge_level") != "fact"
        or (request.periods and (request.start or request.end))
    ):
        raise IndexErrorResponse(400, "Invalid aggregation")
    try:
        (rows, count, distinct, cursor), report = store.query_page(
            {**request.filters, "user_id": request.user_id},
            request.limit,
            request.cursor,
            request.start,
            request.end,
            events,
            logic=request.logic,
            periods=request.periods,
            group_by=request.group_by,
        )
    except ValueError as exc:
        raise IndexErrorResponse(400, str(exc)) from exc
    result = []
    for mid, p, _ in rows:
        result.append(
            {
                "id": mid,
                "memory": p["data"],
                "user_id": p["user_id"],
                "metadata": {
                    k: v
                    for k, v in p.items()
                    if k not in ("data", "text_lemmatized", "user_id")
                },
            }
        )
    return {
        "results": result,
        "count": count,
        "articles": distinct,
        "cursor": cursor,
        **report,
    }


class Purge(BaseModel):
    owner: str
    subject: str


def purge(batch: Purge):
    """Finish durable deletion intents atomically, including retries after a timeout."""
    memory = get_memory_instance()
    with transaction() as cur:
        cur.execute(
            """SELECT memory_id FROM spark_persona_core_memory_delete_task WHERE owner_id=%s
            AND subject=%s AND completed_at IS NULL ORDER BY memory_id FOR UPDATE""",
            (batch.owner, batch.subject),
        )
        ids = tuple(r[0] for r in cur)
        if not ids:
            return {"deleted": 0}
        for mid in ids:
            row = memory.get(memory_id=mid)
            if row is not None:
                if row.get("user_id") != batch.subject or not (
                    row.get("metadata") or {}
                ).get("write_key"):
                    raise IndexErrorResponse(
                        409, "Unexpected memory owner or unregistered memory"
                    )
                memory.delete(memory_id=mid)
            # Native DELETE intentionally logs the prior text. A withdrawal
            # must also erase history, including orphan history after a retry.
            memory.db.purge_history(mid)
        cur.execute(
            "DELETE FROM spark_persona_core_memory_source_ref WHERE owner_id=%s AND memory_id IN %s",
            (batch.owner, ids),
        )
        cur.execute(
            """UPDATE spark_persona_core_memory_delete_task SET completed_at=current_timestamp
            WHERE owner_id=%s AND subject=%s AND memory_id IN %s""",
            (batch.owner, batch.subject, ids),
        )
    return {"deleted": len(ids)}
