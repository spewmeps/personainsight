"""Continuously refill free slots. The adapter owns discovery and durable state."""

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from time import monotonic, time

from personainsight.workers.diagnostics import diagnostic


@dataclass(frozen=True)
class Task:
    key: str
    priority: int
    stamp: object
    audit: bool = False


def run(discover, execute, report, stop, *, wake, workers, interval, audit_interval):
    if not all(math.isfinite(n) and n > 0 for n in (interval, audit_interval)):
        raise ValueError("轮询和对账间隔必须为正数")
    active = {}
    # Only hints. A restart audits every owner, and a new stamp bypasses backoff.
    deferred = {}
    audited = {}
    with ThreadPoolExecutor(workers, thread_name_prefix="subject") as pool:
        while not stop.is_set() or active:
            wake.clear()
            for key, (task, future) in list(active.items()):
                if not future.done():
                    continue
                del active[key]
                try:
                    result = future.result()
                except Exception as exc:  # noqa: BLE001 - isolate job and database failures
                    result = {"state": "error", "error": diagnostic(exc)}
                state = result["state"]
                if state == "succeeded":
                    if task.audit:
                        audited[key] = monotonic()
                    deferred[key] = (None, float("inf"))
                elif state == "superseded":
                    deferred.pop(key, None)
                else:
                    until = result.get("next_retry") or time() + (
                        audit_interval if state == "failed" else interval
                    )
                    deferred[key] = (task.stamp, until)
                report(task, result)
            delay = min(interval, audit_interval)
            if not stop.is_set() and len(active) < workers:
                try:
                    tasks = discover()
                except Exception as exc:  # noqa: BLE001 - isolate job and database failures
                    report(None, {"state": "error", "error": diagnostic(exc)})
                else:
                    for key, priority, stamp in tasks:
                        if key in active:
                            continue
                        audit = (
                            key not in audited
                            or monotonic() - audited[key] >= audit_interval
                        )
                        if key in deferred:
                            old, due = deferred[key]
                            if (
                                old == stamp
                                and due > time()
                                and not (audit and due == float("inf"))
                            ):
                                delay = min(delay, max(0, due - time()))
                                continue
                        task = Task(key, priority, stamp, audit)
                        if stop.is_set():
                            break
                        future = pool.submit(execute, task)
                        active[key] = (task, future)
                        future.add_done_callback(lambda _: wake.set())
                        if len(active) == workers:
                            break
            if active or not stop.is_set():
                wake.wait(min(delay, 1) if stop.is_set() else delay)
