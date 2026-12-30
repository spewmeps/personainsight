"""在 LangChain 转换响应前，将服务端 metrics 写入当前 Langfuse Generation。"""

import json
import sys

from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI as BaseChatOpenAI
from langfuse import get_client
from pydantic import Field


class MetricsCallback(BaseCallbackHandler):
    """每个示例串行运行，一个实例对应一个 Agent。"""

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self.run_id = str(run_id)
        self.parts = 0
        self.found = False
        self.metrics = {}
        self.generation_id = None
        self.response_id = None
        self.keys = set()

    def log(self, **fields):
        print(
            json.dumps(
                {"run_id": self.run_id, **fields}, ensure_ascii=False, default=str
            ),
            file=sys.stderr,
            flush=True,
        )

    def inspect_response(self, data):
        self.parts += 1
        self.response_id = data.get("id") or self.response_id
        self.keys.update(data)
        if "metrics" in data:
            self.found = True
            # 官方 CallbackHandler 在模型执行期间保持当前 Generation 上下文。
            # 到 on_llm_end 时它可能已经结束，因此在解析分片时直接更新。
            if isinstance(data["metrics"], dict) and data["metrics"]:
                self.metrics.update(data["metrics"])
                client = get_client()
                self.generation_id = client.get_current_observation_id()
                if self.generation_id:
                    client.update_current_generation(metadata={"metrics": self.metrics})
            self.log(
                stage="openai_sdk",
                response_id=self.response_id,
                generation_id=self.generation_id,
                part=self.parts,
                metrics=data["metrics"],
            )

    def on_llm_end(self, response, **kwargs):
        generation = response.generations[0][0]
        message = generation.message
        sources = {
            "llm_output": response.llm_output,
            "generation_info": generation.generation_info,
            "response_metadata": message.response_metadata,
            "additional_kwargs": message.additional_kwargs,
        }
        metrics = {
            name: data["metrics"]
            for name, data in sources.items()
            if data and "metrics" in data
        }
        self.log(
            stage="on_llm_end",
            response_id=self.response_id,
            parts=self.parts,
            sdk_keys=sorted(self.keys),
            sdk_has_metrics=self.found,
            langchain_has_metrics=bool(metrics),
            generation_id=self.generation_id,
            metrics=self.metrics,
            langchain_metrics=metrics,
            usage=message.usage_metadata,
            finish_reason=message.response_metadata.get("finish_reason"),
        )

    def on_llm_error(self, error, **kwargs):
        self.log(stage="on_llm_error", error=type(error).__name__, parts=self.parts)


class ChatOpenAI(BaseChatOpenAI):
    # LangChain 回调只收到转换后的消息，需在转换前检查服务端扩展字段。
    diagnostics: MetricsCallback = Field(exclude=True)

    def _convert_chunk_to_generation_chunk(self, chunk, *args, **kwargs):
        self.diagnostics.inspect_response(chunk)
        return super()._convert_chunk_to_generation_chunk(chunk, *args, **kwargs)

    def _create_chat_result(self, response, *args, **kwargs):
        data = response if isinstance(response, dict) else response.model_dump()
        self.diagnostics.inspect_response(data)
        return super()._create_chat_result(response, *args, **kwargs)
