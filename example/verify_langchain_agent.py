"""验证 LangChain Agent 发出的 Chat Completions 请求和 Langfuse 上报。

在仓库根目录运行 .venv/bin/python example/verify_langchain_agent.py
可加 --body request.json，文件内容为 curl -d 的 JSON 对象，不包含请求头或密钥。
模型名由 .env 覆盖。请求体和模型回复会发送至配置的 Langfuse。
"""

import argparse
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from personainsight.providers.langfuse import timestamp
from personainsight.providers.llm import endpoint

DEFAULT_BODY = {
    "messages": [{"role": "user", "content": "请只回复 OK。"}],
    "temperature": 0,
    "max_tokens": 128,
    "enable_thinking": False,
    "stream": False,
}


def report(request, answer, start):
    trace_id = uuid4().hex
    end = timestamp()
    params = {k: v for k, v in request.items() if k not in ("messages", "model")}
    common = {
        "input": request["messages"],
        "output": answer,
        "metadata": {"request_parameters": params},
    }
    trace = dict(common, id=trace_id, name="verify-langchain-agent", timestamp=start)
    generation = dict(
        common,
        id=uuid4().hex[:16],
        traceId=trace_id,
        name="ChatOpenAI",
        model=request["model"],
        modelParameters={
            k: v for k, v in params.items() if isinstance(v, (str, int, float))
        },
        startTime=start,
        endTime=end,
    )
    batch = [
        {"id": uuid4().hex, "type": kind, "timestamp": end, "body": body}
        for kind, body in (("trace-create", trace), ("generation-create", generation))
    ]
    response = httpx.post(
        os.environ["LANGFUSE_BASE_URL"].rstrip("/") + "/api/public/ingestion",
        auth=(os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"]),
        json={"batch": batch},
        timeout=15,
    )
    response.raise_for_status()
    result = response.json()
    if result.get("errors") or {s["id"] for s in result.get("successes", [])} != {
        event["id"] for event in batch
    }:
        raise SystemExit(f"Langfuse 未确认全部事件，trace_id={trace_id}")
    print(f"Langfuse 已接收 Trace 和 Generation，trace_id={trace_id}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--body", type=Path, help="curl -d 对应的 JSON 文件")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    required = (
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_MODEL",
        "LANGFUSE_BASE_URL",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
    )
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        parser.error("请在根目录 .env 配置 " + ", ".join(missing))

    body = (
        json.loads(args.body.read_text(encoding="utf-8")) if args.body else DEFAULT_BODY
    )
    if (
        not isinstance(body, dict)
        or not isinstance(body.get("messages"), list)
        or not body["messages"]
    ):
        parser.error("请求体必须包含非空 messages 数组")
    params = {k: v for k, v in body.items() if k not in ("messages", "model", "stream")}
    llm = endpoint()
    stream = body.get("stream", False)
    if not isinstance(stream, bool):
        parser.error("stream 必须是布尔值")

    def verify_request(request):
        # 只读取序列化后的 JSON，不记录 Authorization 等请求头。
        actual = json.loads(request.content)
        expected = dict(body, model=llm.model, stream=stream)
        mismatches = [
            k for k, v in expected.items() if k not in actual or actual[k] != v
        ]
        if mismatches:
            raise ValueError("请求参数不一致 " + ", ".join(mismatches))
        sent.append(actual)

    sent = []
    with httpx.Client(event_hooks={"request": [verify_request]}) as client:
        model = ChatOpenAI(
            model=llm.model,
            api_key=llm.key,
            base_url=llm.base_url,
            timeout=llm.timeout,
            max_retries=0,
            use_responses_api=False,
            streaming=stream,
            extra_body=params,
            http_client=client,
        )
        agent = create_agent(model=model, tools=[])
        start = timestamp()
        result = agent.invoke({"messages": body["messages"]})
    if len(sent) != 1:
        raise SystemExit(f"预期一次模型请求，实际捕获 {len(sent)} 次")
    answer = result["messages"][-1].content
    print("Agent 回复", answer)
    report(sent[0], answer, start)


if __name__ == "__main__":
    main()
