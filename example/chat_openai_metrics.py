"""在 LangChain 的同步和异步调用中保留 Chat Completions 的 metrics。"""

from langchain_core.messages import AIMessageChunk
from langchain_core.outputs import ChatGenerationChunk
from langchain_openai import ChatOpenAI as BaseChatOpenAI


def _metrics(response):
    """兼容 SDK 对象、普通字典和结构化流式事件中的嵌套 chunk。"""
    if isinstance(response, dict):
        value = response.get("metrics")
        if value is None and response.get("chunk") is not None:
            return _metrics(response["chunk"])
    else:
        value = getattr(response, "metrics", None)
    return value if isinstance(value, dict) else None


class ChatOpenAI(BaseChatOpenAI):
    """通过 response_metadata["metrics"] 读取模型服务返回的性能指标。"""

    def _create_chat_result(self, response, *args, **kwargs):
        result = super()._create_chat_result(response, *args, **kwargs)
        metrics = _metrics(response)
        if metrics is not None:
            for generation in result.generations:
                generation.message.response_metadata["metrics"] = metrics.copy()
        return result

    def _convert_chunk_to_generation_chunk(self, chunk, *args, **kwargs):
        result = super()._convert_chunk_to_generation_chunk(chunk, *args, **kwargs)
        metrics = _metrics(chunk)
        if metrics is not None:
            if result is None:
                return self._metrics_chunk(metrics)
            result.message.response_metadata["metrics"] = metrics
        return result

    def _get_generation_chunk_from_completion(self, completion):
        # 结构化输出流的最终消息由父类单独构造，不复制 response_metadata。
        result = super()._get_generation_chunk_from_completion(completion)
        metrics = _metrics(completion)
        if metrics is not None:
            result.message.response_metadata["metrics"] = metrics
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
