"""Tool definitions are transport independent. No client-supplied subject or tenant."""

import asyncio
import inspect
from collections import Counter
from contextlib import closing
from contextvars import ContextVar
from time import monotonic, time

from pydantic import ConfigDict, ValidationError, create_model

from personainsight.observability import mcp_calls
from personainsight.repositories.local import UserNotOnboarded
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
    profile.get_agent_state,
    memory.add_memory,
    memory.update_memory,
    memory.delete_memory,
    profile.submit_feedback,
)
HTTP_TOOLS = {fn.__name__: fn for fn in FUNCTIONS}
TOOLS = HTTP_TOOLS  # compatibility for CLI, schemas and permission configuration
# A new HTTP tool is never published on MCP implicitly.
MCP_TOOLS = frozenset(
    {"search_memories", "query_user_data", "get_profile", "get_agent_state"}
)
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


def describe(site=None, *, catalog=HTTP_TOOLS):
    grants = READ if site is not None else allowed.get()
    return [
        {
            "name": name,
            "description": fn.__doc__,
            "inputSchema": INPUTS[name].model_json_schema(),
        }
        for name, fn in TOOLS.items()
        if name in catalog and name in grants
    ]


def execute(name, args, site):
    if site is not None:
        return TOOLS[name](site, **args)
    bound = Site(*principal.get())
    with closing(bound.db), closing(bound.engine):
        return TOOLS[name](bound, **args)


async def invoke(name, arguments, site=None, *, catalog=HTTP_TOOLS, mcp=False):
    if mcp:
        started, clock = time(), monotonic()
    args = result = error = None
    outcome = "denied"
    try:
        if name not in catalog or name not in (
            READ if site is not None else allowed.get()
        ):
            raise PermissionError("未授权工具")
        outcome = "invalid"
        try:
            args = dict(INPUTS[name].model_validate(arguments))
        except ValidationError:
            raise ValueError("工具参数错误，请检查输入规范") from None
        outcome = "failed"
        try:
            result = await asyncio.to_thread(execute, name, args, site)
        except UserNotOnboarded:
            error = "not_onboarded"
            outcome = "invalid"
            raise
        except ValueError:
            outcome = "invalid"
            raise ValueError("工具参数错误，请检查输入及版本") from None
        except Exception:  # noqa: BLE001 - hide provider errors at the transport boundary
            raise RuntimeError("调用失败，请检查参数、来源版本及画像发布状态") from None
        outcome = "ok"
        return result
    except asyncio.CancelledError:
        outcome = "cancelled"
        raise
    finally:
        label = name if name in TOOLS else "unknown"
        counts[label, outcome] += 1
        if mcp:
            try:
                user = site.uid if site is not None else principal.get(("", None))[0]
                mcp_calls.record(
                    label if label in MCP_TOOLS else "unknown",
                    user,
                    started,
                    monotonic() - clock,
                    outcome,
                    args,
                    result,
                    error or (outcome if outcome != "ok" else None),
                )
            except Exception:  # noqa: BLE001 - telemetry cannot replace a tool response
                mcp_calls.metrics["errors"] += 1
