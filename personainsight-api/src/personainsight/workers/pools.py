"""Process-local limits shared by all jobs of one worker."""

import os
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from itertools import count
from queue import PriorityQueue
from time import monotonic


@dataclass(frozen=True)
class Limits:
    subjects: int = 4
    llm: int = 1
    batches: int = 3
    focus: int = 10
    preferences: int = 30

    def __post_init__(self):
        if not (
            1 <= self.subjects <= 64 and 1 <= self.llm <= 16 and 1 <= self.batches <= 32
        ):
            raise ValueError("同步主体、LLM、批写并发范围分别为 1–64、1–16、1–32")
        if not all(0 <= n <= 99 for n in (self.focus, self.preferences)):
            raise ValueError("LLM 优先级范围为 0–99，数字越小越优先")

    @classmethod
    def load(cls):
        return cls(
            **{
                k: int(os.getenv("MEM0_SYNC_" + k.upper(), v))
                for k, v in vars(cls()).items()
            }
        )


class PriorityPool:
    """One drain call per item. Waiting work gains one priority point per second."""

    def __init__(self, workers):
        self.pool = ThreadPoolExecutor(workers, thread_name_prefix="summary")
        self.queue = PriorityQueue()
        self.sequence = count()

    def submit(self, priority, fn, *args, estimated_tokens=0):
        future = Future()
        self.queue.put((monotonic() + priority, next(self.sequence), future, fn, args))
        self.pool.submit(self._run)
        return future

    def _run(self):
        _, _, future, fn, args = self.queue.get()
        try:
            if future.set_running_or_notify_cancel():
                try:
                    future.set_result(fn(*args))
                except BaseException as exc:  # noqa: BLE001 - propagate to calling future
                    future.set_exception(exc)
        finally:
            self.queue.task_done()

    def close(self):
        self.pool.shutdown()


class Resources(ExitStack):
    def __init__(self, limits=None):
        super().__init__()
        self.default_subjects = (
            limits is None and "MEM0_SYNC_SUBJECTS" not in os.environ
        )
        self.limits = limits or Limits.load()
        self.llm = PriorityPool(self.limits.llm)
        self.callback(self.llm.close)
        self.batches = self.enter_context(
            ThreadPoolExecutor(self.limits.batches, thread_name_prefix="index")
        )


def bounded_map(pool, fn, items, limit):
    """Keep a sliding window and drain outstanding writes before releasing a job lock."""
    from concurrent.futures import FIRST_COMPLETED, wait

    items = iter(items)
    pending = set()
    try:
        while True:
            while len(pending) < limit:
                try:
                    item = next(items)
                except StopIteration:
                    break
                pending.add(pool.submit(fn, item))
            if not pending:
                return
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in done:
                yield future.result()
    finally:
        for future in pending:
            future.cancel()
        wait(pending)
