"""Administrator-only reporting over the current tenant's MCP calls."""

import os
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta
from math import ceil
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy.pool import QueuePool

from personainsight.core.config import TZ, digest, number
from personainsight.observability.mcp_calls import HOURLY, LOG, snapshot
from personainsight.repositories.console import rows
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import atomic

router = APIRouter()
readers = QueuePool(
    connect, pool_size=1, max_overflow=0, timeout=1, recycle=300, pre_ping=False
)


@router.get("/mcp-calls")
def calls(
    start: date,
    end: date,
    q: str = Query("", max_length=96),
    tool: str = Query("", max_length=64),
    status: Literal["", "ok", "invalid", "denied", "failed", "cancelled"] = "",
    client: str = Query("", max_length=64),
    before: datetime | None = None,
    key: UUID | None = None,
):
    if end < start or (end - start).days >= 366 or end > datetime.now(TZ).date():
        raise HTTPException(422, "请选择不超过 366 天的有效日期")
    if (before is None) != (key is None) or (before and not before.tzinfo):
        raise HTTPException(422, "无效的分页位置")
    tenant = os.getenv("MEM0_TENANT", "demo")
    prefix = digest([tenant, "extended", None]) + ":"
    first = datetime.combine(start, datetime.min.time(), TZ)
    last = datetime.combine(end + timedelta(days=1), datetime.min.time(), TZ)
    where = "tenant_id=%s AND {col}>=%s AND {col}<%s"
    args = [tenant, first, last]
    for col, value in (
        ("tool_name", tool),
        ("status", status),
        ("client_id", client.strip()),
    ):
        if value:
            where += f" AND {col}=%s"
            args.append(value)
    q = q.strip()
    with (
        closing(readers.connect()) as handle,
        atomic(handle.dbapi_connection),
        handle.cursor() as cur,
    ):
        cur.execute("SET LOCAL statement_timeout = 5000")
        if q.isascii() and q.isdecimal():
            where += " AND uid=%s"
            args.append(q)
        elif q:
            # Only resolve names when filtering. Never scan call payloads.
            cur.execute(
                """SELECT substr(owner_id,%s) FROM spark_persona_core_source_record
                WHERE owner_id LIKE %s AND id='profile:P01:v1' AND
                (lower(body::json->>'w3id')=lower(%s) OR strpos(lower(body::json->>'name'),lower(%s))>0)
                LIMIT 501""",
                (len(prefix) + 1, prefix + "%", q, q),
            )
            matches = [r[0] for r in cur]
            if len(matches) > 500:
                raise HTTPException(422, "匹配用户过多，请输入完整 UID 或 W3ID")
            where += " AND (uid IN %s OR (w3id<>'#' AND lower(w3id)=lower(%s)))"
            args.extend(((q, *matches), q))
        result = {
            "monitor": snapshot(),
            "days": number("MCP_MONITOR_DAYS", 30, 365),
            "history": number("MCP_MONITOR_HISTORY_DAYS", 365, 3650),
        }
        if before is None:
            summary = where.format(col="hour_at")
            cur.execute(
                f"SELECT count(DISTINCT uid) FROM {HOURLY} WHERE {summary}", args
            )
            result["users"] = cur.fetchone()[0]
            unit = "HH24" if start == end else "YYYY-MM-DD"
            cur.execute(
                f"""SELECT to_char(hour_at AT TIME ZONE 'Asia/Shanghai','{unit}') AS period,
                tool_name,status,bucket_ms,sum(calls),sum(total_ms) FROM {HOURLY}
                WHERE {summary} GROUP BY 1,2,3,4""",
                args,
            )
            tools, trend, buckets = Counter(), Counter(), Counter()
            total = ok = duration = 0
            for period, name, state, bucket, n, ms in cur:
                n = int(n)
                total += n
                duration += int(ms)
                ok += n if state == "ok" else 0
                tools[name] += n
                trend[period] += n
                buckets[bucket] += n
            remaining = ceil(total * 0.95)
            p95 = None
            for upper, n in sorted(buckets.items()):
                remaining -= n
                if remaining <= 0:
                    p95 = upper
                    break
            result.update(
                total=total,
                ok=ok,
                avg=round(duration / total, 1) if total else None,
                p95=p95,
                tools=tools,
                trend=trend,
            )
        else:
            where += " AND (called_at,id)<(%s,%s)"
            args.extend((before, str(key)))
        cur.execute(
            f"""SELECT d.*,r.body::json->>'name' AS display_name,r.body::json->>'w3id' AS account_w3id
            FROM (SELECT * FROM {LOG} WHERE {where.format(col="called_at")}
            ORDER BY called_at DESC,id DESC LIMIT 21) d
            LEFT JOIN spark_persona_core_source_record r ON r.owner_id=%s||d.uid AND r.id='profile:P01:v1'
            ORDER BY d.called_at DESC,d.id DESC""",
            [*args, prefix],
        )
        page = rows(cur)
        result.update(items=page[:20], more=len(page) > 20)
        return result
