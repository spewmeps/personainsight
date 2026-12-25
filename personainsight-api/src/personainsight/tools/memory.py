"""Change only consented chat sources. Published Mem0 rows belong to the worker."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from personainsight.engine.knowledge import restore
from personainsight.engine.retrieval import Filters, retrieve
from personainsight.repositories.changes import apply


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    session_id: str = Field(pattern=r"^[\w-]{1,100}$")
    message_id: str = Field(pattern=r"^[\w-]{1,100}$")
    occurred_at: str
    content: str = Field(min_length=1, max_length=16384)
    consent: Literal[True]
    role: Literal["user"] = "user"
    long_term_preference: bool = False


def list_memories(site, limit: int = 10, cursor: list[int | str] | None = None) -> dict:
    """分页列出当前有效记忆。"""
    return retrieve(
        site,
        Filters(knowledge_level="memory", status="active"),
        limit=limit,
        cursor=cursor,
    )


def get_memory(site, memory_id: str) -> dict:
    """按发布后的 memory_id 获取一条记忆，核验归属、版本与来源。"""
    publication = site.manifest()
    entry = publication["memories"][memory_id]
    (row,) = site.engine.lookup([memory_id])
    claim = restore(entry, row)
    if (
        row["id"] != memory_id
        or row["user_id"] != site.subject
        or not set(claim["refs"]) <= site.visible().keys()
        or site.manifest()["version"] != publication["version"]
    ):
        raise ValueError
    return {
        "memory_id": memory_id,
        "text": claim["text"],
        "refs": claim["refs"],
        "version": publication["version"],
    }


def _change(site, key, op, version, body=None):
    if not re.fullmatch(r"chat:[\w-]{1,100}:[\w-]{1,100}", key):
        raise ValueError
    result = apply(site, [{"id": key, "op": op, "version": version, "body": body}])
    return {**result, "document_id": key, "version": version}


def add_memory(site, message: Message) -> dict:
    """新增明确授权的本人消息，返回来源编号与版本，后台异步加工。"""
    body = message.model_dump()
    return _change(site, site.chat_id(body), "INSERT", 1, body)


def update_memory(site, message: Message, version: int) -> dict:
    """按原会话和消息编号替换授权消息，version 为下一版本号。"""
    body = message.model_dump()
    return _change(site, site.chat_id(body), "UPDATE", version, body)


def delete_memory(site, document_id: str, version: int) -> dict:
    """按 add_memory 返回的 chat 来源编号撤回消息，version 为下一版本号。"""
    return _change(site, document_id, "DELETE", version)
