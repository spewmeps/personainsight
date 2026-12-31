"""PersonaInsight HTTP contract, independent of the upstream server package."""

import os
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mem0.exceptions import ValidationError as MemoryValidationError
from pydantic import BaseModel, ConfigDict, Field

from personainsight.api import accounts, console, site_data, site_index
from personainsight.api.v1 import insights
from personainsight.core.config import DEFAULT_USER
from personainsight.core.resources import DASHBOARD_URL
from personainsight.engine.retrieval.temporal import SearchTime
from personainsight.providers.llm import generate
from personainsight.providers.memory.mem0.runtime import (
    EDITABLE_SETTINGS,
    get_current_config,
    get_memory_instance,
    update_config,
)
from personainsight.providers.memory.mem0.site_config import protect_subject
from personainsight.repositories.database import transaction
from personainsight.security.identity import require_admin, verify_auth
from personainsight.services import memory
from personainsight.services.index import IndexErrorResponse
from personainsight.services.overview import overview_lifespan

AUTH = Depends(verify_auth)
ADMIN = Depends(require_admin)
router = APIRouter()


def build_app():
    app = FastAPI(
        title="PersonaInsight",
        version="1.0.0",
        redirect_slashes=False,
        lifespan=overview_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[DASHBOARD_URL],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for routes in (
        accounts.router,
        insights.router,
        router,
        site_data.router,
        console.router,
        site_index.router,
    ):
        app.include_router(routes)

    @app.exception_handler(IndexErrorResponse)
    async def invalid_index(request, exc):
        return JSONResponse({"detail": str(exc)}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request, exc):
        return JSONResponse(
            {
                "detail": [
                    {"loc": e["loc"], "msg": e["msg"], "type": e["type"]}
                    for e in exc.errors()
                ]
            },
            status_code=422,
        )

    @app.exception_handler(MemoryValidationError)
    @app.exception_handler(ValueError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "参数无效"}, status_code=400)

    @app.exception_handler(KeyError)
    async def missing(request, exc):
        return JSONResponse({"detail": "记录不存在"}, status_code=404)

    @app.exception_handler(PermissionError)
    async def protected(request, exc):
        return JSONResponse({"detail": "受管记录请通过来源变更"}, status_code=409)

    @app.exception_handler(Exception)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "服务依赖异常"}, status_code=503)

    return app


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Message(Input):
    role: str
    content: str


class Scope(Input):
    user_id: str | None = None
    agent_id: str | None = None
    run_id: str | None = None


class Create(Scope):
    messages: list[Message] = Field(min_length=1)
    metadata: dict | None = None
    expiration_date: str | None = None
    infer: bool | None = None
    memory_type: str | None = None
    prompt: str | None = None


class Update(Input):
    text: str | None = None
    metadata: dict | None = None
    expiration_date: str | None = None


class Search(Scope):
    query: str
    filters: dict | None = None
    top_k: int | None = Field(None, ge=1, le=1000)
    threshold: float | None = None
    explain: bool | None = None
    show_expired: bool | None = None
    search_time: SearchTime | None = None


class Instructions(Input):
    use_case: str = Field(min_length=1)


def subject(actor, requested=None):
    if requested is not None and (
        not isinstance(requested, str) or not requested.strip() or requested == "*"
    ):
        raise HTTPException(400, "用户范围无效")
    if actor.publisher:
        if requested != actor.id:
            raise HTTPException(403, "发布主体不匹配")
        return requested
    if actor.admin:
        protect_subject(requested)
        return requested
    if requested is not None and requested != actor.id:
        raise HTTPException(403, "超出账号范围")
    return actor.id


def scoped(actor, filters):
    result = {k: v for k, v in filters.items() if v is not None}
    selected = subject(actor, result.get("user_id"))
    if selected:
        result["user_id"] = selected
    if any(
        not isinstance(v, (str, int, float, bool)) or v == "*" for v in result.values()
    ):
        raise HTTPException(400, "需要明确的标量过滤条件")
    return result


def check_metadata(actor, metadata):
    if (
        not actor.publisher
        and {"write_key", "user_id", "agent_id", "run_id", "data", "hash", "subject"}
        & (metadata or {}).keys()
    ):
        raise HTTPException(403, "保留元数据不可修改")


def check_row(actor, mid, request):
    uid = subject(
        actor, request.headers.get("X-Site-Subject") if actor.publisher else None
    )
    row = memory.owned(mid, uid)
    if not actor.publisher:
        protect_subject(row.get("user_id"))
    return row


@router.get("/", include_in_schema=False)
def home():
    return {"name": "PersonaInsight", "status": "ok"}


@router.get("/configure")
def configuration(actor=AUTH):
    if not actor.admin:
        raise HTTPException(403)
    return get_current_config()


@router.post("/generate-instructions")
def instructions(body: Instructions, actor=ADMIN):
    data = generate(
        "根据使用场景生成记忆提取规则和测试消息，返回字符串字段 custom_instructions 和 test_message。",
        body.model_dump(),
    )
    return {k: data[k] for k in ("custom_instructions", "test_message")}


@router.get("/configure/providers")
def providers(_auth=ADMIN):
    return {"llm": ["openai"], "embedder": ["openai"]}


@router.post("/configure")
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


@router.post("/memories")
def add(body: Create, actor=AUTH):
    check_metadata(actor, body.metadata)
    data = body.model_dump(exclude_none=True)
    scope = scoped(actor, {k: data.get(k) for k in ("user_id", "agent_id", "run_id")})
    if not scope:
        raise HTTPException(400, "缺少归属范围")
    return memory.add(**{**data, **scope})


@router.get("/memories")
def memories(
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    knowledge_level: str | None = None,
    profile_type: str | None = None,
    status: str | None = None,
    topic: str | None = None,
    top_k: int = Query(1000, ge=1, le=1000),
    show_expired: bool = False,
    actor=AUTH,
):
    filters = scoped(
        actor,
        {
            "user_id": user_id,
            "agent_id": agent_id,
            "run_id": run_id,
            "knowledge_level": knowledge_level,
            "profile_type": profile_type,
            "status": status,
            "topic": topic,
        },
    )
    if not {"user_id", "agent_id", "run_id"} & filters.keys():
        if not actor.admin:
            raise HTTPException(403)
        return site_index.list_records(
            filters, "", top_k, unmanaged=True, show_expired=show_expired
        )
    return get_memory_instance().get_all(
        filters=filters, top_k=top_k, show_expired=show_expired
    )


@router.post("/search")
def search(body: Search, actor=AUTH):
    params = body.model_dump(
        exclude_none=True, exclude={"search_time", "query", "filters"}
    )
    filters = dict(body.filters or {})
    for field in ("user_id", "agent_id", "run_id"):
        if field in params:
            filters[field] = params.pop(field)
    filters = scoped(actor, filters)
    if not {"user_id", "agent_id", "run_id"} & filters.keys():
        raise HTTPException(400, "缺少检索范围")
    return memory.search(body.query, filters, body.search_time, **params)


@router.get("/memories/{memory_id}")
def get(memory_id: str, request: Request, actor=AUTH):
    return check_row(actor, memory_id, request)


@router.get("/memories/{memory_id}/history")
def history(memory_id: str, request: Request, actor=AUTH):
    row = check_row(actor, memory_id, request)
    return memory.history(memory_id, row.get("user_id"))


@router.put("/memories/{memory_id}")
def update(memory_id: str, body: Update, request: Request, actor=AUTH):
    check_metadata(actor, body.metadata)
    row = check_row(actor, memory_id, request)
    return memory.mutate(
        memory_id,
        row.get("user_id"),
        body.model_dump(exclude_unset=True),
        publisher=actor.publisher,
    )


@router.delete("/memories/{memory_id}")
def delete(memory_id: str, request: Request, actor=AUTH):
    row = check_row(actor, memory_id, request)
    return memory.mutate(memory_id, row.get("user_id"), publisher=actor.publisher)


@router.delete("/memories")
def clear(
    user_id: str | None = None,
    agent_id: str | None = None,
    run_id: str | None = None,
    actor=ADMIN,
):
    filters = scoped(
        actor, {"user_id": user_id, "agent_id": agent_id, "run_id": run_id}
    )
    if not filters:
        raise HTTPException(400, "不允许无范围清空")
    store = get_memory_instance().vector_store
    with transaction():
        for item in store.list(filters=filters)[0]:
            uid = item.payload.get("user_id")
            protect_subject(uid)
            memory.mutate(item.id, uid)
    return {"message": "Memories deleted successfully"}


@router.get("/entities")
def entities(actor=AUTH):
    filters = scoped(actor, {})
    table = get_memory_instance().vector_store.collection_name
    if filters:
        where, args = " WHERE subject=%s", tuple(filters.values())
    else:
        clause, args = site_index.visible_subjects()
        where = " WHERE " + clause
    result = []
    with transaction() as cur:
        for kind in ("user", "agent", "run"):
            cur.execute(
                f"""SELECT payload->>'{kind}_id',count(*),min(payload->>'created_at'),max(payload->>'updated_at')
                FROM {table}{where} GROUP BY 1 ORDER BY 1""",
                args,
            )
            result.extend(
                {
                    "id": key,
                    "type": kind,
                    "total_memories": n,
                    "created_at": first,
                    "updated_at": last,
                }
                for key, n, first, last in cur
                if key
            )
    return result


@router.delete("/entities/{entity_type}/{entity_id}")
def delete_entity(
    entity_type: Literal["user", "agent", "run"], entity_id: str, actor=ADMIN
):
    return clear(**{entity_type + "_id": entity_id}, actor=actor)


@router.get("/site/profile")
def site_profile(
    request: Request,
    dataset: str = "baseline",
    user: str = DEFAULT_USER,
    knowledge_level: str = "profile",
    _auth=ADMIN,
):
    from personainsight.engine.knowledge import profile_fields, verified_claims

    if knowledge_level not in ("profile", "observation", "memory"):
        raise HTTPException(400, "Invalid knowledge level")
    from personainsight.core.config import valid_subject
    from personainsight.services.site import Site

    if not valid_subject(user, dataset):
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
        if not site.publication_current(publication):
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
