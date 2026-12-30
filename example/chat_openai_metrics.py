"""让 ChatOpenAI 保留 Chat Completions 响应中的顶层 metrics。

作为模块使用：from example.chat_openai_metrics import ChatOpenAI
独立运行：python example/chat_openai_metrics.py [--stream]
"""

from langchain_core.messages import AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
from langchain_openai import ChatOpenAI as BaseChatOpenAI


class ChatOpenAI(BaseChatOpenAI):
    """通过 response_metadata["metrics"] 读取模型服务返回的性能指标。"""

    def _create_chat_result(self, response, *args, **kwargs):
        result = super()._create_chat_result(response, *args, **kwargs)
        metrics = (
            response.get("metrics")
            if isinstance(response, dict)
            else getattr(response, "metrics", None)
        )
        if isinstance(metrics, dict):
            for generation in result.generations:
                generation.message.response_metadata["metrics"] = metrics.copy()
        return result

    def _convert_chunk_to_generation_chunk(self, chunk, *args, **kwargs):
        result = super()._convert_chunk_to_generation_chunk(chunk, *args, **kwargs)
        if result is not None and isinstance(chunk.get("metrics"), dict):
            result.message.response_metadata["metrics"] = chunk["metrics"]
        return result

    # 服务端可能多次发送同一指标。仅在流末尾输出一次汇总，避免 LangChain
    # 合并消息时累加整数或因浮点值变化报错。各请求使用自己的局部字典。
    def _stream(self, *args, **kwargs):
        metrics = {}
        for chunk in super()._stream(*args, **kwargs):
            metrics.update(chunk.message.response_metadata.pop("metrics", {}))
            yield chunk
        if metrics:
            yield self._metrics_chunk(metrics)

    async def _astream(self, *args, **kwargs):
        metrics = {}
        async for chunk in super()._astream(*args, **kwargs):
            metrics.update(chunk.message.response_metadata.pop("metrics", {}))
            yield chunk
        if metrics:
            yield self._metrics_chunk(metrics)

    @staticmethod
    def _metrics_chunk(metrics):
        return ChatGenerationChunk(
            message=AIMessageChunk(content="", response_metadata={"metrics": metrics})
        )


if __name__ == "__main__":
    import argparse
    import json
    import os
    from pathlib import Path

    from dotenv import load_dotenv

    parser = argparse.ArgumentParser()
    parser.add_argument("--stream", action="store_true", help="逐段打印模型回复")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    llm = ChatOpenAI(
        model=os.environ["LLM_MODEL"],
        base_url=os.environ["LLM_BASE_URL"],
        api_key=os.environ["LLM_API_KEY"],
        timeout=float(os.getenv("LLM_TIMEOUT", "180")),
        temperature=0.7,
        streaming=args.stream,
        stream_usage=args.stream,
        extra_body={"max_tokens": 30},
        use_responses_api=False,
    )
    prompt = "how are you?"
    if args.stream:
        metrics = None
        for part in llm.stream(prompt):
            print(part.text, end="", flush=True)
            if "metrics" in part.response_metadata:
                metrics = part.response_metadata["metrics"]
        print()
    else:
        reply = llm.invoke(prompt)
        print(reply.text)
        metrics = reply.response_metadata.get("metrics")
    print("metrics =", json.dumps(metrics, ensure_ascii=False, indent=2))
