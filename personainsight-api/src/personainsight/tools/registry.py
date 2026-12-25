"""Tool definitions are transport independent. No client-supplied subject or tenant."""

import asyncio
import inspect
import os
import sys
from collections import Counter
from contextlib import closing
from contextvars import ContextVar
from time import monotonic

from pydantic import ConfigDict, ValidationError, create_model

from personainsight.core.config import digest, encode
from personainsight.services.site import Site
from personainsight.tools import memory, profile, retrieval

FUNCTIONS = (
    retrieval.search_memories,
    retrieval.query_user_data,
    retrieval.search_facts,
    retrieval.get_context,
    retrieval.get_recent_activities,
    memory.get_memory,
    memory.list_memories,
    profile.get_profile,
    profile.get_preferences,
    profile.get_user_summary,
    memory.add_memory,
    memory.update_memory,
    memory.delete_memory,
    profile.submit_feedback,
)
TOOLS = {fn.__name__: fn for fn in FUNCTIONS}
WRITE = frozenset({"add_memory", "update_memory", "delete_memory", "submit_feedback"})
READ = frozenset(TOOLS.keys() - WRITE)
principal = ContextVar("principal")
allowed = ContextVar("allowed", default=frozenset())
counts = Counter()


def schema(fn):
    fields = {
        name: (
            param.annotation,
            ... if param.default is inspect.Parameter.empty else param.default,
        )
        for name, param in inspect.signature(fn).parameters.items()
        if name != "site"
    }
    return create_model(
        fn.__name__ + "Input", __config__=ConfigDict(extra="forbid"), **fields
    )


INPUTS = {name: schema(fn) for name, fn in TOOLS.items()}


def describe(site=None):
    grants = READ if site is not None else allowed.get()
    return [
        {
            "name": name,
            "description": fn.__doc__,
            "inputSchema": INPUTS[name].model_json_schema(),
        }
        for name, fn in TOOLS.items()
        if name in grants
    ]


def execute(name, args, site):
    if site is not None:
        return TOOLS[name](site, **args)
    bound = Site(*principal.get())
    with closing(bound.db), closing(bound.engine):
        return TOOLS[name](bound, **args)


async def invoke(name, arguments, site=None):
    started = monotonic()
    outcome = "denied"
    try:
        if name not in (READ if site is not None else allowed.get()):
            raise PermissionError("未授权工具")
        outcome = "invalid"
        try:
            args = dict(INPUTS[name].model_validate(arguments))
        except ValidationError:
            raise ValueError("工具参数错误，请检查输入规范") from None
        outcome = "failed"
        try:
            result = await asyncio.to_thread(execute, name, args, site)
        except ValueError:
            outcome = "invalid"
            raise ValueError("工具参数错误，请检查输入及版本") from None
        except Exception:
            raise RuntimeError("调用失败，请检查参数、来源版本及画像发布状态") from None
        outcome = "ok"
        return result
    finally:
        label = name if name in TOOLS else "unknown"
        counts[label, outcome] += 1
        subject = principal.get(None) if site is None else site.subject
        print(
            encode(
                {
                    "event": "tool_call",
                    "tool": label,
                    "result": outcome,
                    "subject": digest([os.getenv("MEM0_TENANT", "demo"), subject])[:16],
                    "latency_ms": round((monotonic() - started) * 1000, 1),
                }
            ),
            file=sys.stderr,
            flush=True,
        )
