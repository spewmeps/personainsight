"""Real integration checks. Uses a fresh namespace and actual billable APIs."""

import asyncio
import json
import os
from datetime import timedelta
from uuid import uuid4

from personainsight.core.config import DEMO_DATASETS, configure, encode
from personainsight.engine.retrieval import Filters, recall, retrieve
from personainsight.services.site import Site

from example.agent.runtime import ask, guide


def check(control, message):
    if not control:
        raise AssertionError(message)
    print("PASS", message, flush=True)


def run():
    configure()
    os.environ["MEM0_TENANT"] = "acceptance-" + uuid4().hex
    a, b = Site(), Site("yi")
    start = (a.today - timedelta(days=1)).isoformat()
    end = a.today.isoformat()
    try:
        check(
            not a.ingest_message({"role": "assistant", "consent": True})["stored"],
            "忽略助手消息",
        )
        check(a.sync()["state"] == "succeeded", "真实模型生成与 Mem0 写入")
        original = a.publication()
        check(
            all("text" not in c for c in a.manifest()["memories"].values())
            and "fields" not in a.manifest(),
            "openGauss 发布清单不复制记忆正文",
        )
        f = Filters(knowledge_level="fact", source_type="view")
        first = retrieve(a, f, start=start, end=end, limit=1)
        second = retrieve(a, f, start=start, end=end, limit=1, cursor=first["cursor"])
        check(
            [i["article_id"] for i in first["items"] + second["items"]]
            == ["A07", "A06"]
            and not second["cursor"],
            "按发生日和动作分页",
        )
        stats = retrieve(a, f, start=start, end=end, limit=0)
        check(
            stats["count"] == stats["articles"] == 2 and not stats["items"],
            "不返回正文的精确统计",
        )
        check(
            len(
                retrieve(
                    a,
                    Filters(knowledge_level="fact", source_type="favorite"),
                    query="vLLM",
                    limit=2,
                )["items"]
            )
            == 2,
            "原始事实语义检索及来源过滤",
        )
        check(
            "vLLM" in original["fields"]["interests"]["text"]
            and original["fields"]["identity_expertise"]["refs"] == ["profile:P01:v1"],
            "兴趣与岗位分开",
        )
        check(
            set(original["memories"]) == {r["id"] for r in a.engine.rows()},
            "向量逐条对账",
        )
        check(a.sync()["attempt"] == 1, "重复同步不重写")
        check(
            "chat:S01:C01" in encode(recall(a, "推荐技术文章时我偏好什么？")),
            "语义检索回源",
        )
        b.sync()
        check(
            "BLUE-731" in encode(b.engine.rows("测试项目"))
            and "BLUE-731" not in encode(a.engine.rows("测试项目")),
            "双用户向量隔离",
        )
        a.engine.close()
        chunks = []
        profile = asyncio.run(
            ask(
                a,
                "zhang",
                "你对我了解多少？帮我介绍一下我的岗位、技术专长以及目前负责的工作。",
                scope="site",
                write=chunks.append,
            )
        )
        check(
            "软件架构师" in profile["answer"]
            and profile["answer"] in "".join(chunks)
            and all(
                stage in "".join(chunks)
                for stage in (
                    "【自动召回】",
                    "【中间结果】",
                    "任务识别",
                    "Context Agent 决策",
                    "【送入模型】",
                    "【最终回答】",
                )
            )
            and profile["agent_tools"] == []
            and set(profile["context_tools"]) == {"query_user_data", "search_memories"}
            and profile["selection"]["task"]
            and profile["selection"]["selected"]
            and all(t["phase"] == "context_agent" for t in profile["agent_trace"])
            and "".join(chunks).index("【送入模型】")
            < "".join(chunks).index("第 1 轮模型调用")
            and len(chunks) > 6
            and "evidence_refs" not in "".join(chunks)
            and "软件架构师" in encode(profile["context"])
            and profile["intent"]["needs_site_data"],
            "LangChain 画像工具与流式正文",
        )
        history = asyncio.run(ask(a, "zhang", "昨天浏览了哪些文章？", scope="site"))
        check(
            set(history["sources"]) == {"A06", "A07"}
            and history["records"]["view"]["count"] == 2
            and history["agent_tools"] == []
            and any(t["tool"] == "query_user_data" for t in history["agent_trace"]),
            "明细与站内文章出处",
        )
        for q, ref in [
            ("我对推荐提了什么要求？", "chat:S01:C01"),
            ("我选定记忆框架了吗？", "chat:S01:C02"),
        ]:
            result = asyncio.run(ask(a, "zhang", q))
            check(
                ref in result["evidence_refs"] and result["selection"]["selected"],
                q,
            )
        result = asyncio.run(
            ask(a, "zhang", "推荐两篇我感兴趣的站内未读推理文章。", scope="site")
        )
        check(
            not result["selection"]["complete"]
            and result["selection"]["missing"]
            and not result["agent_tools"]
            and not result["links"]
            and "A09" not in result["answer"]
            and "A10" not in result["answer"],
            "站内未读推荐缺少目录时报告缺口且不联网",
        )
        result = asyncio.run(
            ask(
                a,
                "zhang",
                "联网查找 vLLM 分块预填充的公开技术文章，附上原文链接。",
                scope="web",
            )
        )
        check(
            result["links"]
            and "http" not in result["answer"]
            and all(s["url"] in result["links"] for s in result["sources"].values())
            and result["agent_tools"] == ["tavily_search"]
            and [
                t["tool"] for t in result["agent_trace"] if t["phase"] == "answer_agent"
            ]
            == ["tavily_search"],
            "Tavily 实时来源",
        )
        items = asyncio.run(
            guide(a, DEMO_DATASETS / "fixtures/question_articles.json", 45)
        )
        check(
            0 < items["model_count"] == len(items["recommendations"]) <= 5
            and all(
                card["recommendation"] and card["question"]
                for card in items["recommendations"]
            )
            and items["agent_tools"] == [],
            "真实流式导读及来源",
        )

        def active_interest():
            rows = a.engine.rows(
                knowledge_level="profile", profile_type="interest", status="active"
            )
            assert len(rows) == 1
            return rows[0]

        before = active_interest()
        matches = a.engine.rows(
            "近期关注哪些技术",
            knowledge_level="profile",
            profile_type="interest",
            status="active",
        )
        check(
            [r["id"] for r in matches] == [before["id"]],
            "画像按层级、类型、状态语义检索",
        )
        a.correct("vLLM")
        try:
            a.publication()
        except RuntimeError:
            pass
        else:
            raise AssertionError("旧版本仍可读")
        a.sync()
        check(
            "vllm" not in encode(a.publication()).casefold()
            and len([r for r in a.visible().values() if r.get("action") == "favorite"])
            == 3,
            "纠正保留原始收藏",
        )
        other = {
            c["field"]: (mid, c["metadata"]["version"])
            for mid, c in original["memories"].items()
            if c["kind"] == "profile" and c["field"] == "identity_expertise"
        }
        check(
            other
            == {
                c["field"]: (mid, c["metadata"]["version"])
                for mid, c in a.publication()["memories"].items()
                if c["kind"] == "profile" and c["field"] == "identity_expertise"
            },
            "兴趣纠正不改写身份模型",
        )
        after = active_interest()
        check(
            after["id"] == before["id"]
            and after["metadata"]["version"] == before["metadata"]["version"] + 1
            and "vllm" not in after["memory"].casefold()
            and len(a.engine.history(after["id"])) >= 2,
            "画像更新保留 ID 并递增版本",
        )
        prior = a.publication()["memories"]
        affected = {mid for mid, c in prior.items() if "chat:S01:C01" in c["refs"]}
        unaffected = {
            mid
            for mid, c in prior.items()
            if c["kind"] == "fact" and mid not in affected
        }
        a.withdraw("chat:S01:C01")
        a.sync()
        check(
            "chat:S01:C01" not in encode(a.publication())
            and not affected.intersection(a.publication()["memories"])
            and unaffected <= a.publication()["memories"].keys(),
            "仅清理撤回依赖，复用其他事实 ID",
        )
        check(
            not any(a.engine.history(mid) for mid in affected),
            "核对 Mem0 history 清理",
        )
        data = json.loads((DEMO_DATASETS / "fixtures/events.json").read_text())["items"]
        check(
            a.ingest_events(data)["accepted"] == 1
            and a.ingest_events(data)["duplicates"] == 1,
            "真实事件重放防重",
        )
    finally:
        for site in (a, b):
            try:
                site.engine.reconcile([])
            finally:
                site.engine.close()
                site.db.close()


if __name__ == "__main__":
    run()
