"""Measure enqueue overhead against an isolated openGauss test installation."""

import os
from statistics import quantiles
from time import monotonic, perf_counter_ns, sleep, time
from uuid import uuid4

from personainsight.observability import mcp_calls as monitor
from personainsight.repositories.database import transaction


def benchmark():
    if os.getenv("TEST_PROFILE_DB") != "1":
        raise SystemExit("仅限测试库，请确认连接并设置 TEST_PROFILE_DB=1")
    tenant = uuid4().hex
    os.environ.update(MEM0_TENANT=tenant, MCP_MONITOR_ENABLED="1")
    elapsed = []
    volume = 5000
    try:
        with monitor.monitoring():
            for i in range(volume):
                uid = str(i % 200)
                started = perf_counter_ns()
                monitor.record(
                    "search_memories",
                    uid,
                    time(),
                    0.05,
                    "ok",
                    {},
                    {"items": [{}]},
                    None,
                )
                elapsed.append((perf_counter_ns() - started) / 1000)
            deadline = monotonic() + 20
            while monitor.snapshot()["written"] < volume and monotonic() < deadline:
                sleep(0.05)
            print(
                f"入队 P99 {quantiles(elapsed, n=100)[98]:.2f} μs", monitor.snapshot()
            )
        with transaction() as cur:
            cur.execute(
                f"SELECT count(*) FROM {monitor.LOG} WHERE tenant_id=%s", (tenant,)
            )
            details = cur.fetchone()[0]
            cur.execute(
                f"SELECT sum(calls) FROM {monitor.HOURLY} WHERE tenant_id=%s", (tenant,)
            )
            total = cur.fetchone()[0]
            print(f"提交 {volume}，明细 {details}，小时汇总 {total}")
            if details != volume or total != volume:
                raise SystemExit("监控记录数不一致")
    finally:
        with transaction() as cur:
            for table in (monitor.LOG, monitor.HOURLY):
                cur.execute(f"DELETE FROM {table} WHERE tenant_id=%s", (tenant,))


if __name__ == "__main__":
    benchmark()
