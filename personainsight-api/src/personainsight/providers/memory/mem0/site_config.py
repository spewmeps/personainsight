"""Mem0 Server provider configuration."""

import os

from personainsight.core.config import digest
from personainsight.providers.llm import endpoint
from personainsight.providers.memory.mem0.history import HISTORY_URI


def configuration():
    env = os.environ
    dim = int(env.get("VECTOR_DIMENSION", 1024))

    def model(kind):
        target = endpoint(kind)
        return {
            "provider": "openai",
            "config": {
                "model": target.model,
                "api_key": target.key,
                "openai_base_url": target.base_url,
            },
        }

    embedder = model("EMBEDDING")
    embedder["config"]["embedding_dims"] = dim
    return {
        "version": "v1.1",
        "llm": model("LLM"),
        "embedder": embedder,
        "history_db_path": HISTORY_URI,
        "vector_store": {
            "provider": "opengauss",
            "config": {
                "collection_name": "mem0_site_"
                + digest([env["EMBEDDING_MODEL"], dim])[:12],
                "embedding_model_dims": dim,
            },
        },
    }


def protect_subject(subject):
    """Bulk operations must not bypass evidence withdrawal."""
    import re

    from fastapi import HTTPException

    if subject == "*" or (
        subject and re.fullmatch(r"\d+-(baseline|extended)-[0-9a-f]{16}", subject)
    ):
        raise HTTPException(409, "请通过 Demo 撤回来源并同步，以保持证据和记忆一致。")
