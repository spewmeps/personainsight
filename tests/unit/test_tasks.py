"""Deterministic scheduler tests. No HTTP, credentials or model calls."""

from threading import Event, Lock, Thread
from time import sleep, time

from personainsight.workers.pools import Limits, Resources, bounded_map
from personainsight.workers.runner import run


def priorities():
    started, release = Event(), Event()
    calls = []

    def hold():
        started.set()
        assert release.wait(3)

    with Resources(Limits(llm=1)) as resources:
        pool = resources.llm
        initial = pool.submit(130, hold)
        assert started.wait(2)
        requests = [
            pool.submit(rank, calls.append, name)
            for rank, name in [
                (130, "preference"),
                (110, "focus"),
                (110, "focus2"),
                (30, "urgent"),
            ]
        ]
        assert not calls
        release.set()
        initial.result()
        for f in requests:
            f.result()
    assert calls == ["urgent", "focus", "focus2", "preference"], calls
    print("PASS one shared LLM slot, urgent first, FIFO, no preemption")


def refill():
    stop, wake, release = Event(), Event(), Event()
    events = []

    def discover():
        return [("slow", 0, None), ("fast", 1, None), ("third", 2, None)]

    def execute(task):
        events.append(task.key)
        if task.key == "slow":
            assert release.wait(3)
        if task.key == "third":
            release.set()
        return {"state": "succeeded"}

    reports = []

    def report(task, result):
        reports.append((task.key, result["state"]))
        if len(reports) == 3:
            stop.set()

    run(
        discover,
        execute,
        report,
        stop,
        wake=wake,
        workers=2,
        interval=1,
        audit_interval=60,
    )
    assert sorted(events) == ["fast", "slow", "third"]
    assert reports[0] == ("fast", "succeeded") and all(
        r[1] == "succeeded" for r in reports
    )
    print(
        "PASS overlapping owners, no duplicate active owner, refill before slow job finishes"
    )


def retry():
    stop, wake = Event(), Event()
    stamps = [1]
    calls = []

    def execute(task):
        calls.append(task.stamp)
        if len(calls) == 1:
            stamps.append(2)
            return {"state": "retry_wait", "next_retry": time() + 3600}
        if len(calls) == 2:
            return {"state": "retry_wait", "next_retry": time() + 0.05}
        stop.set()
        return {"state": "succeeded"}

    thread = Thread(
        target=run,
        args=(lambda: [("a", 0, stamps[-1])], execute, lambda *_: None, stop),
        kwargs={"wake": wake, "workers": 1, "interval": 5, "audit_interval": 60},
    )
    thread.start()
    thread.join(1)
    stop.set()
    wake.set()
    thread.join()
    assert calls == [1, 2, 2], calls
    print("PASS fresh work bypasses backoff, retry deadline wakes before next poll")


def batches():
    lock = Lock()
    active = peak = 0

    def write(i):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        sleep(0.002)
        with lock:
            active -= 1
        return i

    with Resources(Limits(batches=2)) as resources:
        assert sorted(bounded_map(resources.batches, write, range(150), 2)) == list(
            range(150)
        )
    assert peak == 2 and active == 0
    print("PASS bounded batch window")


if __name__ == "__main__":
    priorities()
    refill()
    retry()
    batches()
