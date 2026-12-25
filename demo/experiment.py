"""Isolated, billable Mem0 native inference evaluation on the sample messages."""

import json
from time import monotonic
from uuid import uuid4

from personainsight.core.config import ROOT
from personainsight.providers.memory.mem0.client import Engine


def evaluate_native():
    inputs = json.loads(
        (ROOT / "examples/datasets/fixtures/100001_baseline.json").read_text()
    )["messages"]
    inputs.append(
        json.loads((ROOT / "examples/datasets/fixtures/message.json").read_text())
    )
    engine = Engine("infer-" + uuid4().hex)
    stages = []
    try:
        for msg in inputs:
            if msg["role"] != "user" or msg["consent"] is not True:
                continue
            start = monotonic()
            result = engine.add(msg["content"], {"source_id": msg["message_id"]}, True)
            stages.append(
                {
                    "source_id": msg["message_id"],
                    "ms": round((monotonic() - start) * 1000),
                    "events": result["results"],
                }
            )
        return {
            "stages": stages,
            "matches": engine.rows("记忆框架选型的最终决定是什么？"),
        }
    finally:
        try:
            for row in engine.rows():
                engine.request("DELETE", "/memories/" + row["id"])
            engine.request("DELETE", "/site/experiments/" + engine.subject)
            if engine.rows():
                raise RuntimeError("实验向量未清空")
        finally:
            engine.close()
