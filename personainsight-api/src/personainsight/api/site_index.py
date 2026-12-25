"""Bounded extensions to Mem0 for exact event counts and cursor pagination."""

from datetime import date
from typing import Literal

from auth import require_admin
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from server_state import get_memory_instance

from personainsight.models.retrieval import Group, Logic, Periods
from personainsight.repositories.database import transaction

router = APIRouter(prefix="/site/index", dependencies=[Depends(require_admin)])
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


@router.post("/documents")
def add_documents(batch: Batch, request: Request):
    """Same write path as Mem0 infer=False, with one real embedding request per batch."""
    if getattr(request.state, "auth_type", None) != "admin_api_key":
        raise HTTPException(403, "Publisher credentials required")
    memory = get_memory_instance()
    if any(
        d.metadata.get("knowledge_level") != "fact" or not d.metadata.get("write_key")
        for d in batch.items
    ):
        raise HTTPException(400, "Expected managed facts")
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


@router.post("/lookup")
def lookup(body: Lookup, request: Request):
    """Publisher verification by ID, always scoped to one subject."""
    if getattr(request.state, "auth_type", None) != "admin_api_key":
        raise HTTPException(403, "Publisher credentials required")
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


@router.post("/page")
def page(request: Page):
    if request.filters.keys() - FIELDS or request.user_id == "*":
        raise HTTPException(400, "Invalid filter")
    store = get_memory_instance().vector_store
    events = request.mode == "events"
    if request.cursor and (
        len(request.cursor) != (2 if events else 1)
        or not isinstance(request.cursor[-1], str)
        or (events and type(request.cursor[0]) is not int)
    ):
        raise HTTPException(400, "Invalid cursor")
    if (request.periods or request.group_by) and (
        not events
        or request.filters.get("knowledge_level") != "fact"
        or (request.periods and (request.start or request.end))
    ):
        raise HTTPException(400, "Invalid aggregation")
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
        raise HTTPException(400, str(exc)) from exc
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


@router.get("/dashboard")
def dashboard(
    user_id: str = "",
    knowledge_level: str = "",
    after: str = "",
    limit: int = 20,
    unmanaged: bool = False,
):
    if not 1 <= limit <= 250:
        raise HTTPException(400, "Invalid page size")
    store = get_memory_instance().vector_store
    terms = {"user_id": user_id, "knowledge_level": knowledge_level}
    if unmanaged:
        where = [
            "(payload->>'write_key') IS NULL",
            "coalesce(subject,'') !~ '^[0-9]+-(baseline|extended)-[0-9a-f]{16}$'",
        ]
        args = []
        for key, value in terms.items():
            if value:
                where.append("payload->>%s=%s")
                args.extend((key, value))
        base = f" FROM {store.collection_name} WHERE " + " AND ".join(where)
        with transaction() as cur:
            cur.execute("SELECT count(*)" + base, args)
            count = cur.fetchone()[0]
            cur.execute(
                "SELECT id,payload,0" + base + " AND id>%s ORDER BY id LIMIT %s",
                [*args, after, limit],
            )
            rows = cur.fetchall()
    else:
        rows, count, _, _ = store.page(
            {k: v for k, v in terms.items() if v}, limit, [after] if after else None
        )
    results = []
    for mid, p, _ in rows:
        keys = {
            "user_id",
            "agent_id",
            "run_id",
            "created_at",
            "updated_at",
            "hash",
            "expiration_date",
        }
        results.append(
            {
                "id": mid,
                "memory": p["data"],
                **{k: p.get(k) for k in keys},
                "metadata": {
                    k: v
                    for k, v in p.items()
                    if k not in keys | {"data", "text_lemmatized"}
                },
            }
        )
    return {"results": results, "count": count}


class Purge(BaseModel):
    owner: str
    subject: str


@router.post("/purge")
def purge(batch: Purge, request: Request):
    """Finish durable deletion intents atomically, including retries after a timeout."""
    if getattr(request.state, "auth_type", None) != "admin_api_key":
        raise HTTPException(403, "Publisher credentials required")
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
                    raise HTTPException(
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
