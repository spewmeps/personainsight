"""Run with PERSONA_DEMO=1. Uses a fresh namespace and billable model APIs."""

import os
from unittest.mock import patch
from uuid import uuid4

from personainsight.core.config import DEMO, configure
from personainsight.services.site import Site


def run():
    configure()
    if not DEMO:
        raise RuntimeError("此测试需要 PERSONA_DEMO=1 和隔离演示样本")
    with patch.dict(os.environ, MEM0_TENANT="acceptance-" + uuid4().hex):
        site = Site("zhang")
        try:
            result = site.ingest_message(
                {
                    "session_id": "PI",
                    "message_id": "C1",
                    "role": "user",
                    "content": "我最近重点关注具身智能，今后回答技术问题时先给对照表，再列出限制条件。",
                    "consent": True,
                    "occurred_at": "2026-12-22T11:00:00+08:00",
                }
            )
            ref = result["document_id"]
            assert site.sync()["state"] == "succeeded"
            memories = {
                c["field"]: c
                for c in site.publication()["memories"].values()
                if c["kind"] == "memory" and ref in c["refs"]
            }
            assert set(memories) == {"interests", "preferences"}
            assert "近期明确关注具身智能" in memories["interests"]["text"]
            assert (
                memories["preferences"]["text"]
                == "今后回答技术问题时先给对照表，再列出限制条件。"
            )
            for m in memories.values():
                assert m["metadata"]["memory_sources"] == "AI助手提问"
                assert m["metadata"]["extraction"] == "模型提取"
            assert "具身智能" in site.profiles()["interests"]["text"]
            site.withdraw(ref)
            assert site.sync()["state"] == "succeeded"
            assert all(
                ref not in c["refs"] for c in site.publication()["memories"].values()
            )
            assert "具身智能" not in site.profiles()["interests"]["text"]
            print("PASS 双重提取、来源标注、增量撤回与画像更新")
        finally:
            try:
                site.engine.reconcile([])
            finally:
                site.engine.close()
                site.db.close()


if __name__ == "__main__":
    run()
