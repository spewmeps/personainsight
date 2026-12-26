"""Check the serialized requests from the installed Mem0 and OpenAI SDKs."""

import json
import os
from unittest import TestCase
from unittest.mock import patch

import httpx
from mem0.utils.factory import EmbedderFactory
from personainsight.providers.memory.mem0.site_config import configuration
from personainsight.providers.vector_store import OpenGaussStore


class EmbeddingDimensionsTests(TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                LLM_MODEL="test",
                LLM_API_KEY="test",
                LLM_BASE_URL="http://localhost:1/v1",
                EMBEDDING_BASE_URL="http://localhost:1/v1",
                EMBEDDING_API_KEY="test",
                EMBEDDING_MODEL="bge-m3",
                VECTOR_DIMENSION="1024",
            )
        )
        os.environ.pop("EMBEDDING_SEND_DIMENSIONS", None)

    def test_single_and_batch_payloads(self):
        for model, flag, expected in [
            ("bge-m3", None, False),
            ("BAAI/BGE-M3", None, False),
            ("custom", "false", False),
            ("custom", None, True),
            ("bge-m3", "true", True),
        ]:
            with (
                self.subTest(model=model, flag=flag),
                patch.dict(os.environ, EMBEDDING_MODEL=model),
            ):
                if flag is not None:
                    os.environ["EMBEDDING_SEND_DIMENSIONS"] = flag
                config = configuration()
                self.assertEqual(
                    config["vector_store"]["config"]["embedding_model_dims"], 1024
                )
                embedder = EmbedderFactory.create(
                    "openai",
                    config["embedder"]["config"],
                    config["vector_store"]["config"],
                )
                self.addCleanup(embedder.client.close)
                requests = []

                def respond(request, requests=requests):
                    body = json.loads(request.content)
                    requests.append(body)
                    return httpx.Response(
                        200,
                        json={
                            "data": [
                                {
                                    "index": i,
                                    "embedding": [0.1] * 1024,
                                    "object": "embedding",
                                }
                                for i in range(len(body["input"]))
                            ]
                        },
                    )

                with (
                    httpx.Client(transport=httpx.MockTransport(respond)) as client,
                    patch.object(embedder.client, "_client", client),
                ):
                    self.assertEqual(len(embedder.embed("query")), 1024)
                    self.assertEqual(len(embedder.embed_batch(["a", "b"])), 2)
                self.assertEqual(len(requests), 2)
                for body in requests:
                    self.assertEqual(body["encoding_format"], "float")
                    self.assertEqual("dimensions" in body, expected)
                    if expected:
                        self.assertEqual(body["dimensions"], 1024)

    def test_dimension_guard_and_collection(self):
        config = configuration()["vector_store"]["config"]
        os.environ["EMBEDDING_SEND_DIMENSIONS"] = "true"
        self.assertEqual(configuration()["vector_store"]["config"], config)
        with patch.object(OpenGaussStore, "create_col"):
            store = OpenGaussStore(**config)
        with self.assertRaisesRegex(ValueError, "768.*VECTOR_DIMENSION=1024"):
            store.vector([0.0] * 768)
        os.environ["EMBEDDING_SEND_DIMENSIONS"] = "invalid"
        with self.assertRaisesRegex(ValueError, "EMBEDDING_SEND_DIMENSIONS"):
            configuration()
