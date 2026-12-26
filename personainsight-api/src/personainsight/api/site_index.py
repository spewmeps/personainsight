"""HTTP bindings for the same index operations used by local publication."""

from fastapi import APIRouter, Depends, HTTPException

from personainsight.providers.memory.mem0.runtime import get_memory_instance
from personainsight.repositories.database import transaction
from personainsight.security.identity import require_admin, require_publisher
from personainsight.services import index

router = APIRouter(prefix="/site/index")
for name, operation in (
    ("documents", index.add_documents),
    ("lookup", index.lookup),
    ("purge", index.purge),
    ("page", index.page),
):
    router.add_api_route(
        "/" + name,
        operation,
        methods=["POST"],
        dependencies=[Depends(require_publisher)],
    )


@router.get("/dashboard", dependencies=[Depends(require_admin)])
def dashboard(
    user_id: str = "",
    knowledge_level: str = "",
    after: str = "",
    limit: int = 20,
    unmanaged: bool = False,
):
    if not 1 <= limit <= 250:
        raise HTTPException(400, "Invalid page size")
    return list_records(
        {"user_id": user_id, "knowledge_level": knowledge_level},
        after,
        limit,
        unmanaged,
    )


def visible_subjects():
    from personainsight.api.console import registry

    subjects = tuple(row[3] for row in registry())
    plain = "coalesce(subject,'') !~ '^[0-9]+-(baseline|extended)-[0-9a-f]{16}$'"
    if not subjects:
        return plain, []
    return f"({plain} OR subject IN %s)", [subjects]


def list_records(terms, after, limit, unmanaged, show_expired=True):
    store = get_memory_instance().vector_store
    if unmanaged:
        where = [
            "(payload->>'write_key') IS NULL",
            "coalesce(subject,'') !~ '^[0-9]+-(baseline|extended)-[0-9a-f]{16}$'",
        ]
        args = []
    else:
        clause, args = visible_subjects()
        where = [clause]
    if not show_expired:
        where.append(
            "coalesce(nullif(payload->>'expiration_date','')::date >= (current_timestamp AT TIME ZONE 'UTC')::date, true)"
        )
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
