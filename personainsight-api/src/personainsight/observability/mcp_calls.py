"""Bounded, best-effort MCP telemetry. Only the writer thread uses SQL."""

import os
from bisect import bisect_left
from collections import Counter, defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from queue import Empty, Full, Queue
from threading import Event, Thread
from time import monotonic, time
from typing import NamedTuple
from uuid import uuid4

from personainsight.core.config import ACCOUNTS, number
from personainsight.core.resources import flag
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import atomic, execute_values

LOG = "spark_persona_core_mcp_call_log"
HOURLY = "spark_persona_core_mcp_hourly"
BUCKETS = (
    1,
    2,
    5,
    10,
    15,
    20,
    30,
    40,
    50,
    75,
    100,
    125,
    150,
    200,
    250,
    300,
    400,
    500,
    750,
    1000,
    1500,
    2000,
    3000,
    5000,
    10000,
    30000,
    60000,
    2147483647,
)
context = ContextVar("mcp_metadata", default=("stdio", None, None))
writer = None
metrics = Counter()
outcomes = Counter()


class EventData(NamedTuple):
    started: float
    uid: str
    w3id: str | None
    client: str
    tool: str
    status: str
    ms: int
    count: int | None
    requested: int | None
    returned: int | None
    error: str | None
    trace: str | None

    def row(self, tenant):
        key = uuid4().hex
        return (
            key,
            tenant,
            datetime.fromtimestamp(self.started, UTC),
            *self[1:-1],
            self.trace or key,
        )


def record(tool, user, started, elapsed, status, args, result, error):
    outcomes[tool, status] += 1
    target = writer
    if not target:
        return
    client, w3id, trace = context.get()
    count = requested = returned = None
    if status == "ok":
        if tool in ("search_memories", "query_user_data"):
            items = result.get("items")
            if isinstance(items, list):
                count = len(items)
                if tool == "query_user_data":
                    requested = len(args["fields"]) if args.get("fields") else None
                    returned = (
                        len(items[0]) if items and isinstance(items[0], dict) else None
                    )
        else:
            count = int(bool(result))
    try:
        target.queue.put_nowait(
            EventData(
                started,
                ACCOUNTS.get(user, user),
                w3id,
                client,
                tool,
                status,
                min(round(elapsed * 1000), BUCKETS[-1]),
                count,
                requested,
                returned,
                error,
                trace,
            )
        )
    except Full:
        metrics["dropped"] += 1


def persist(conn, batch, retry=False):
    with atomic(conn), conn.cursor() as cur:
        cur.execute("SET LOCAL statement_timeout = 3000")
        if retry:
            # A lost commit acknowledgement must not increment the histogram twice.
            cur.execute(f"SELECT 1 FROM {LOG} WHERE id=%s", (batch[0][0],))
            if cur.fetchone():
                return
        execute_values(
            cur,
            f"""INSERT INTO {LOG} (id,tenant_id,called_at,uid,w3id,client_id,tool_name,status,
            duration_ms,result_count,requested_fields,returned_fields,error_code,request_id) VALUES %s""",
            batch,
            page_size=len(batch),
        )
        groups = defaultdict(lambda: [0, 0])
        for _, tenant, at, uid, w3id, client, tool, status, ms, *_ in batch:
            hour = at.replace(minute=0, second=0, microsecond=0)
            bucket = BUCKETS[bisect_left(BUCKETS, ms)]
            # Empty strings become NULL on some Gauss installations. # is not a valid W3ID.
            totals = groups[
                tenant, hour, uid, w3id or "#", client, tool, status, bucket
            ]
            totals[0] += 1
            totals[1] += ms
        execute_values(
            cur,
            f"""INSERT INTO {HOURLY}
            (tenant_id,hour_at,uid,w3id,client_id,tool_name,status,bucket_ms,calls,total_ms)
            VALUES %s ON DUPLICATE KEY UPDATE calls={HOURLY}.calls+excluded.calls,
            total_ms={HOURLY}.total_ms+excluded.total_ms""",
            [(*key, *groups[key]) for key in sorted(groups)],
            page_size=len(groups),
        )


class Writer:
    def __init__(self):
        self.tenant = os.getenv("MEM0_TENANT", "demo")
        self.queue = Queue(number("MCP_MONITOR_QUEUE", 10000, 100000))
        self.limit = number("MCP_MONITOR_BATCH", 200, 1000)
        self.interval = number("MCP_MONITOR_FLUSH_MS", 2000, 60000) / 1000
        self.details = number("MCP_MONITOR_DAYS", 30, 365)
        self.history = number("MCP_MONITOR_HISTORY_DAYS", 365, 3650)
        self.max_rate = number("MCP_MONITOR_ROWS_PER_SECOND", 2000, 100000)
        self.stop = Event()
        self.conn = None
        self.cleanup_at = 0
        self.lag = 0

    def close(self):
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def cleanup(self):
        with atomic(self.conn), self.conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout = 3000")
            more = False
            for table, col, days in (
                (LOG, "called_at", self.details),
                (HOURLY, "hour_at", self.history),
            ):
                cur.execute(
                    f"""DELETE FROM {table} WHERE tenant_id=%s AND ctid IN
                    (SELECT ctid FROM {table} WHERE tenant_id=%s AND {col}<current_timestamp-%s*interval '1 day'
                    ORDER BY {col} LIMIT 2000)""",
                    (self.tenant, self.tenant, days),
                )
                more |= cur.rowcount == 2000
        self.cleanup_at = monotonic() + (1 if more else 300)

    def run(self):
        failures = 0
        try:
            while not self.stop.is_set() or not self.queue.empty():
                batch = []
                deadline = monotonic() + self.interval
                while len(batch) < self.limit:
                    if self.stop.is_set() and self.queue.empty():
                        break
                    left = deadline - monotonic()
                    if left <= 0:
                        break
                    try:
                        batch.append(
                            self.queue.get(timeout=min(0.2, left)).row(self.tenant)
                        )
                    except Empty:
                        continue
                clean = monotonic() >= self.cleanup_at and not self.stop.is_set()
                if not batch and not clean:
                    continue
                earliest_next = monotonic() + len(batch) / self.max_rate
                for attempt in range(3):
                    try:
                        if self.conn is None:
                            self.conn = connect()
                        if batch:
                            persist(self.conn, batch, attempt > 0)
                            self.lag = max(0, time() - batch[0][2].timestamp())
                            metrics["written"] += len(batch)
                            batch = []
                        if clean:
                            self.cleanup()
                        failures = 0
                        break
                    except Exception:  # noqa: BLE001 - driver failures must not escape the writer
                        metrics["errors"] += 1
                        self.close()
                        failures = min(6, failures + 1)
                        if self.stop.wait(min(30, 0.25 * 2**failures)):
                            break
                metrics["dropped"] += len(batch)
                self.stop.wait(max(0, earliest_next - monotonic()))
        finally:
            self.close()


@contextmanager
def monitoring():
    global writer
    thread = None
    try:
        if flag("MCP_MONITOR_ENABLED"):
            target = Writer()
            thread = Thread(target=target.run, name="mcp-monitor", daemon=True)
            thread.start()
            writer = target
    except (RuntimeError, ValueError, OSError):
        metrics["errors"] += 1
        thread = None
    try:
        yield
    finally:
        if thread:
            writer = None
            target.stop.set()
            thread.join(timeout=3)


def snapshot():
    active = writer
    return {
        "enabled": bool(active),
        "queued": active.queue.qsize() if active else 0,
        "lag": round(active.lag, 2) if active else 0,
        **{key: metrics[key] for key in ("written", "errors", "dropped")},
    }
