"""Compose the site's API from official routes and local policy handlers."""

import os

import main as upstream
from auth import require_admin, verify_auth
from errors import UpstreamError, upstream_error, upstream_error_handler
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from mem0.exceptions import ValidationError as Mem0ValidationError
from routers import api_keys, auth, entities, requests
from schemas import MessageResponse
from server_state import EDITABLE_SETTINGS, get_memory_instance, update_config
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.retrieval.temporal import SearchTime
from backend.server import console, site_data, site_index, tracing
from backend.server.site_config import protect_subject
from backend.server.site_vectors import temporal_search
from backend.storage.database import transaction

AUTH = Depends(verify_auth)
ADMIN = Depends(require_admin)

app = FastAPI(title="PersonaInsight", version="1.0.0", redirect_slashes=False)
app.state.limiter = upstream.limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_exception_handler(UpstreamError, upstream_error_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[upstream.DASHBOARD_URL],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(tracing.RequestLogMiddleware)
for router in (
    auth.router,
    api_keys.router,
    requests.router,
    site_data.router,
    console.router,
    site_index.router,
):
    app.include_router(router)

# Explicitly expose the supported API. In particular, never forward /reset.
app.get("/", include_in_schema=False)(upstream.home)
app.get("/configure")(upstream.get_config)
app.post("/generate-instructions")(upstream.generate_instructions)
app.get("/memories/{memory_id}")(upstream.get_memory)
app.get("/memories/{memory_id}/history")(upstream.memory_history)
app.get("/entities")(entities.list_entities)


@app.delete("/entities/{entity_type}/{entity_id}")
def delete_entity(entity_type: entities.EntityType, entity_id: str, _auth=ADMIN):
    if entity_type == "user":
        protect_subject(entity_id)
    return entities.delete_entity(entity_type, entity_id, _auth)


@app.get("/configure/providers")
def providers(_auth=AUTH):
    return {"llm": ["openai"], "embedder": ["openai"]}


@app.post("/configure")
def configure(config: dict, _auth=ADMIN):
    if "llm" not in EDITABLE_SETTINGS and {"llm", "embedder"} & config.keys():
        raise HTTPException(400, "模型由根目录 .env 管理，请修改配置后重启服务。")
    if config.keys() - EDITABLE_SETTINGS:
        raise HTTPException(400, "Storage settings are managed on the server.")
    for name in ("llm", "embedder"):
        section = config.get(name, {})
        if (
            not isinstance(section, dict)
            or section.get("provider", "openai") != "openai"
        ):
            raise HTTPException(400, "Only OpenAI-compatible providers are configured.")
        settings = section.get("config", {})
        if not isinstance(settings, dict) or settings.keys() - {
            "model",
            "api_key",
            "temperature",
        }:
            raise HTTPException(
                400, "Only model and credential settings may be changed."
            )
        if (
            name == "embedder"
            and settings.get("model", os.environ["EMBEDDING_MODEL"])
            != os.environ["EMBEDDING_MODEL"]
        ):
            raise HTTPException(400, "Changing embedding models requires reindexing.")
    update_config(config)
    return {"message": "Configuration set successfully"}


@app.post("/memories")
def add(body: upstream.MemoryCreate, _auth=AUTH):
    if _auth is not None and (body.metadata or {}).get("write_key"):
        raise HTTPException(403, "Reserved metadata")
    if body.infer is False:
        with transaction():
            return upstream.add_memory(body, _auth)
    return upstream.add_memory(body, _auth)


@app.get("/memories")
def memories(
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    knowledge_level: str | None = None,
    profile_type: str | None = None,
    status: str | None = None,
    topic: str | None = None,
    top_k: int | None = Query(None, ge=1, le=1000),
    show_expired: bool = False,
    _auth=AUTH,
):
    scope = {
        k: v
        for k, v in {"user_id": user_id, "agent_id": agent_id, "run_id": run_id}.items()
        if v
    }
    filters = {
        k: v
        for k, v in {
            "knowledge_level": knowledge_level,
            "profile_type": profile_type,
            "status": status,
            "topic": topic,
        }.items()
        if v
    }
    memory = get_memory_instance()
    if not scope:
        if _auth is not None and _auth.role != "admin":
            raise HTTPException(403, "Admin role required")
        rows = memory.vector_store.list(filters=filters, top_k=top_k or 1000)[0]
        return {"results": [upstream._serialize_memory(row) for row in rows]}
    options = {"top_k": top_k} if top_k else {}
    return memory.get_all(
        filters={**scope, **filters}, show_expired=show_expired, **options
    )


class Search(upstream.SearchRequest):
    search_time: SearchTime | None = None


@app.post("/search")
def search(body: Search, request: Request, _auth=AUTH):
    request.state.site_subject = (body.filters or {}).get("user_id") or getattr(
        body, "user_id", None
    )
    if not body.search_time:
        return upstream.search_memories(body, _auth)
    params = body.model_dump(
        exclude_none=True, exclude={"search_time", "query", "filters"}
    )
    filters = dict(body.filters or {})
    for key in ("user_id", "agent_id", "run_id"):
        if key in params:
            filters[key] = params.pop(key)
    try:
        return temporal_search(
            get_memory_instance(), body.query, filters, params, body.search_time
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise upstream_error() from exc


@app.put("/memories/{memory_id}")
def update(memory_id: str, body: upstream.MemoryUpdate, _auth=AUTH):
    if _auth is not None:
        guard_managed_memory(memory_id)
        if (body.metadata or {}).get("write_key"):
            raise HTTPException(403, "Reserved metadata")
    try:
        with transaction():
            return get_memory_instance().update(
                memory_id=memory_id, **body.model_dump(exclude_unset=True)
            )
    except (ValueError, Mem0ValidationError) as exc:
        raise upstream._client_error(exc) from exc
    except Exception as exc:
        raise upstream_error() from exc


@app.delete("/memories")
def clear(
    user_id: str | None = None,
    run_id: str | None = None,
    agent_id: str | None = None,
    _auth=ADMIN,
):
    protect_subject(user_id)
    return upstream.delete_all_memories(user_id, run_id, agent_id, _auth)


def guard_managed_memory(memory_id):
    row = get_memory_instance().get(memory_id)
    if row and (row.get("metadata") or {}).get("write_key"):
        raise HTTPException(409, "请通过 Demo 撤回来源并同步。")


@app.delete(
    "/memories/{memory_id}", summary="Delete a memory", response_model=MessageResponse
)
def delete_memory(memory_id: str, _auth=AUTH):
    """Delete a specific memory by ID."""
    if _auth is not None:
        guard_managed_memory(memory_id)
    try:
        memory = get_memory_instance()
        with transaction():
            memory.delete(memory_id=memory_id)
            memory.db.purge_history(memory_id)
        return MessageResponse(message="Memory deleted successfully")
    except (ValueError, Mem0ValidationError) as e:
        raise upstream._client_error(e) from e
    except Exception as exc:
        raise upstream_error() from exc


@app.get("/site/profile")
def site_profile(
    request: Request,
    dataset: str = "baseline",
    user: str = "zhang",
    knowledge_level: str = "profile",
    _auth=ADMIN,
):
    from backend.storage.knowledge import profile_fields, verified_claims

    if knowledge_level not in ("profile", "observation"):
        raise HTTPException(400, "Invalid knowledge level")
    from backend.common.config import ACCOUNTS
    from backend.sync.worker import Site

    if dataset not in ("baseline", "extended") or user not in ACCOUNTS:
        raise HTTPException(400, "Invalid dataset or user")
    site = Site(user, dataset)
    try:
        request.state.site_subject = site.subject
        publication = site.manifest()
        docs = site.visible()
        rows = get_memory_instance().get_all(
            filters={
                "user_id": site.subject,
                "knowledge_level": knowledge_level,
                "status": "active",
            },
            top_k=1000,
        )["results"]
        items = verified_claims(publication, rows, knowledge_level, docs)
        refs = {r for c in items.values() for r in c["refs"]}
        if publication["version"] != site.version():
            raise RuntimeError("Publication changed")
        return {
            "subject": site.subject,
            "version": publication["version"],
            "fields": profile_fields(items) if knowledge_level == "profile" else {},
            "documents": {k: docs[k] for k in refs},
            "memories": items,
        }
    except RuntimeError:
        raise HTTPException(409, "当前版本尚未发布，请先同步数据")
    finally:
        site.db.close()
        site.engine.close()


@app.delete("/site/experiments/{subject}")
def clear_experiment(subject: str, _auth=ADMIN):
    import re

    from mem0.memory.main import _build_session_scope

    if not re.fullmatch("infer-[0-9a-f]{32}", subject):
        raise HTTPException(400, "Invalid experiment")
    memory = get_memory_instance()
    memory.db.clear_session(_build_session_scope({"user_id": subject}))
    return {"cleared": True}
