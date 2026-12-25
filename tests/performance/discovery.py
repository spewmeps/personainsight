"""Measure read-only discovery latency against an explicitly chosen test service."""

import os
from getpass import getpass
from statistics import median, quantiles
from time import perf_counter

import httpx


def main():
    url = os.environ["PERSONA_URL"].rstrip("/") + "/api/v1/tools"
    token = os.getenv("PERSONA_TOKEN") or getpass("MCP token: ")
    durations = []
    with httpx.Client(
        headers={"Authorization": "Bearer " + token}, trust_env=False
    ) as client:
        for _ in range(20):
            start = perf_counter()
            client.get(url).raise_for_status()
            durations.append((perf_counter() - start) * 1000)
    print(
        f"20 requests, median={median(durations):.1f}ms p95={quantiles(durations, n=20, method='inclusive')[-1]:.1f}ms"
    )


if __name__ == "__main__":
    main()
