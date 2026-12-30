"""验证 LangChain Agent 发出的 Chat Completions 请求和 Langfuse 上报。

在仓库根目录运行 .venv/bin/python example/verify_langchain_agent.py
可加 --body request.json，文件内容为 curl -d 的 JSON 对象，不包含请求头或密钥。
模型名由 .env 覆盖。请求体和模型回复会发送至配置的 Langfuse。
"""

import argparse
import json
import math
import os
from pathlib import Path
from time import sleep

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langfuse import get_client, propagate_attributes
from langfuse.api.core import ApiError
from langfuse.langchain import CallbackHandler

DEFAULT_BODY = {
    "messages": [{"role": "user", "content": "how are you?"}],
    "temperature": 0.7,
    "max_tokens": 30,
    "stream": True,
    "stream_options": {"include_usage": True},
}


def verify_trace(client, trace_id):
    # Langfuse 异步处理 OTLP 数据，flush 后可能暂时查不到。
    for delay in (0, 1, 2, 4, 8):
        sleep(delay)
        try:
            trace = client.api.trace.get(trace_id)
        except (ApiError, httpx.HTTPError, ValueError) as exc:
            status = getattr(exc, "status_code", None)
            if status == 404:
                continue
            raise SystemExit(
                f"Langfuse 回查失败（{status or type(exc).__name__}）"
            ) from None
        if any(obs.type == "GENERATION" for obs in trace.observations):
            print("已从 Langfuse 读回 Trace 和 Generation")
            return
    raise SystemExit("暂未读到 Generation，请检查 SDK 导出日志、项目和服务端处理延迟。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--body", type=Path, help="curl -d 对应的 JSON 文件")
    parser.add_argument(
        "--verify", action="store_true", help="上报后从 Langfuse 回查 Generation"
    )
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
    model_name = os.environ["LLM_MODEL"]
    try:
        timeout = float(os.getenv("LLM_TIMEOUT", "180"))
    except ValueError:
        parser.error("LLM_TIMEOUT 必须为正数")
    if not math.isfinite(timeout) or timeout <= 0:
        parser.error("LLM_TIMEOUT 必须为正数")
    stream = body.get("stream", False)
    if not isinstance(stream, bool):
        parser.error("stream 必须是布尔值")

    def verify_request(request):
        # 只读取序列化后的 JSON，不记录 Authorization 等请求头。
        actual = json.loads(request.content)
        expected = dict(body, model=model_name, stream=stream)
        mismatches = [
            k for k, v in expected.items() if k not in actual or actual[k] != v
        ]
        if mismatches:
            raise ValueError("请求参数不一致 " + ", ".join(mismatches))
        sent.append(actual)

    if os.getenv("LANGFUSE_TRACING_ENABLED", "true").lower() == "false":
        parser.error("LANGFUSE_TRACING_ENABLED=false 已关闭上报")
    langfuse = get_client()
    try:
        authenticated = langfuse.auth_check()
    except (ApiError, httpx.HTTPError, ValueError) as exc:
        reason = getattr(exc, "status_code", None) or type(exc).__name__
        parser.error(f"Langfuse 鉴权失败（{reason}），请检查服务地址、网络和项目密钥")
    if not authenticated:
        parser.error("Langfuse 未能初始化，请检查项目密钥")
    handler = CallbackHandler()
    sent = []
    try:
        with httpx.Client(event_hooks={"request": [verify_request]}) as client:
            model = ChatOpenAI(
                model=model_name,
                api_key=os.environ["LLM_API_KEY"],
                base_url=os.environ["LLM_BASE_URL"],
                timeout=timeout,
                max_retries=0,
                use_responses_api=False,
                streaming=stream,
                extra_body=params,
                http_client=client,
            )
            agent = create_agent(model=model, tools=[])
            with langfuse.start_as_current_observation(
                name="verify-langchain-agent", as_type="span", input=body["messages"]
            ) as root:
                result = agent.invoke(
                    {"messages": body["messages"]},
                    config={
                        "callbacks": [handler],
                        "run_name": "langchain-agent",
                        "metadata": {
                            "request_parameters": {**params, "stream": stream}
                        },
                    },
                )
                if len(sent) != 1:
                    raise RuntimeError(f"预期一次模型请求，实际捕获 {len(sent)} 次")
                message = result["messages"][-1]
                # Trace 只传播简短的检索字段，完整嵌套数据保存在根 Span。
                summary = {
                    key: str(message.response_metadata[key])
                    for key in ("finish_reason", "model_name")
                    if message.response_metadata.get(key) is not None
                }
                if message.usage_metadata:
                    for key in ("input_tokens", "output_tokens", "total_tokens"):
                        summary[key] = str(message.usage_metadata[key])
                with propagate_attributes(metadata=summary):
                    root.update(
                        output=message.content,
                        metadata={
                            "request_parameters": {
                                k: v
                                for k, v in sent[0].items()
                                if k not in ("messages", "model")
                            },
                            "message_id": message.id,
                            "response_metadata": message.response_metadata,
                            "usage_metadata": message.usage_metadata,
                            "additional_kwargs": message.additional_kwargs,
                        },
                    )
                print("Agent 回复", message.content)
                print("response_metadata", message.response_metadata)
                print("usage_metadata", message.usage_metadata)
                print("Langfuse trace_id =", root.trace_id)
    finally:
        langfuse.flush()
    if not handler.last_trace_id or handler.last_trace_id != root.trace_id:
        raise SystemExit(
            "CallbackHandler 未生成预期的 Trace，请检查 SDK 日志和采样配置。"
        )
    if args.verify:
        verify_trace(langfuse, root.trace_id)


if __name__ == "__main__":
    main()
