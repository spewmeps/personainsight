"""Exercise the LangChain adapter through the SDK with no external requests."""

import json
from unittest import IsolatedAsyncioTestCase

import httpx
from langchain_core.messages import AIMessageChunk, HumanMessage
from langchain_core.prompt_values import StringPromptValue

from example.chat_openai_metrics import ChatOpenAI


def completion(request):
    body = json.loads(request.content)
    text = body["messages"][-1]["content"]
    message = {"role": "assistant", "content": text}
    base = {"id": "chatcmpl-test", "model": "test", "created": 1}
    usage = {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}
    metrics = {"queue_time_ms": len(text), "tokens_per_second": 12.5, "optional": None}
    if not body.get("stream"):
        return httpx.Response(
            200,
            json={
                **base,
                "object": "chat.completion",
                "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
                "usage": usage,
                "metrics": metrics,
            },
        )
    base["object"] = "chat.completion.chunk"
    chunks = [
        dict(
            base,
            choices=[{"index": 0, "delta": message, "finish_reason": "stop"}],
            metrics={"tokens_per_second": 1.5, "queue_time_ms": len(text)},
        ),
        dict(
            base,
            choices=[],
            usage=usage,
            metrics={"tokens_per_second": 12.5, "optional": None},
        ),
    ]
    data = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks)
    return httpx.Response(
        200,
        headers={"Content-Type": "text/event-stream"},
        text=data + "data: [DONE]\n\n",
    )


class ChatOpenAIMetricsTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        transport = httpx.MockTransport(completion)
        self.llm = ChatOpenAI(
            model="test",
            api_key="test",
            base_url="https://test.invalid/v1",
            http_client=self.enterContext(httpx.Client(transport=transport)),
            http_async_client=await self.enterAsyncContext(
                httpx.AsyncClient(transport=transport)
            ),
            stream_usage=True,
            max_retries=0,
        )

    def check_message(self, message):
        self.assertEqual(
            message.response_metadata["metrics"],
            {
                "queue_time_ms": len(message.text),
                "tokens_per_second": 12.5,
                "optional": None,
            },
        )
        self.assertEqual(message.usage_metadata["total_tokens"], 3)

    async def test_invocation_and_batches(self):
        inputs = ["a", "long"]
        for streaming in (False, True):
            model = self.llm.model_copy(update={"streaming": streaming})
            self.check_message(model.invoke("hi"))
            self.check_message(await model.ainvoke("hi"))
            for message in model.batch(inputs) + await model.abatch(inputs):
                self.check_message(message)
            for _, message in model.batch_as_completed(inputs):
                self.check_message(message)
            async for _, message in model.abatch_as_completed(inputs):
                self.check_message(message)
            prompts = [[HumanMessage(content=text)] for text in inputs]
            values = [StringPromptValue(text=text) for text in inputs]
            for result in (
                model.generate(prompts),
                await model.agenerate(prompts),
                model.generate_prompt(values),
                await model.agenerate_prompt(values),
            ):
                for generations in result.generations:
                    self.check_message(generations[0].message)

    async def test_streams(self):
        for chunks in (
            list(self.llm.stream("hi")),
            [part async for part in self.llm.astream("hi")],
        ):
            self.assertEqual(sum("metrics" in c.response_metadata for c in chunks), 1)
            self.check_message(sum(chunks[1:], chunks[0]))

    async def test_stream_events(self):
        events = [event async for event in self.llm.astream_events("hi", version="v2")]
        self.check_message(events[-1]["data"]["output"])
        self.check_message(self.llm.stream_events("hi", version="v3").output)
        stream = await self.llm.astream_events("hi", version="v3")
        self.check_message(await stream.output)

    def test_structured_stream(self):
        metrics = {"queue_time_ms": 12.3}
        event = {"type": "chunk", "chunk": {"choices": [], "metrics": metrics}}
        chunk = self.llm._convert_chunk_to_generation_chunk(event, AIMessageChunk, {})
        self.assertEqual(chunk.message.response_metadata["metrics"], metrics)
        response = {"choices": [{"message": {"role": "assistant", "content": "{}"}}]}
        self.assertNotIn(
            "metrics",
            self.llm._create_chat_result(response)
            .generations[0]
            .message.response_metadata,
        )
        final = self.llm._get_generation_chunk_from_completion(
            dict(response, metrics=metrics)
        )
        self.assertEqual(final.message.response_metadata["metrics"], metrics)
