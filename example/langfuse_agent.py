"""从仓库根目录运行 .venv/bin/python example/langfuse_agent.py。"""

import argparse
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain.agents import create_agent
from langfuse import get_client
from langfuse.langchain import CallbackHandler

if __package__:
    from .langfuse_metrics import ChatOpenAI, MetricsCallback
else:
    from langfuse_metrics import ChatOpenAI, MetricsCallback


def add_numbers(a: int, b: int) -> int:
    """Add two numbers together and return the result."""
    return a + b


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--no-stream", action="store_true", help="用非流式请求对比 metrics"
    )
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    langfuse = get_client()
    langfuse_handler = CallbackHandler()
    diagnostics = MetricsCallback()

    params = {
        "max_tokens": 30,
        "temperature": 0.7,
        "stream": not args.no_stream,
    }
    if params["stream"]:
        params["stream_options"] = {"include_usage": True}
    llm = ChatOpenAI(
        diagnostics=diagnostics,
        model=os.environ["LLM_MODEL"],
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
        timeout=float(os.getenv("LLM_TIMEOUT", "180")),
        temperature=params["temperature"],
        streaming=params["stream"],
        stream_usage=params["stream"],
        extra_body={"max_tokens": params["max_tokens"]},  # 保留 max_tokens 字段名
    )
    agent = create_agent(
        model=llm,
        tools=[add_numbers],
        system_prompt="Use add_numbers for addition, then give the result.",
    )
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": "What is 42 + 58?"}]},
            config={
                "callbacks": [langfuse_handler, diagnostics],
                "metadata": {"request_parameters": params},
            },
        )
        print(result["messages"][-1].content)
    finally:
        langfuse.flush()
