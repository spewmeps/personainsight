"""Memory SDK provider configuration."""

import os

from personainsight.core.resources import flag
from personainsight.migrations import collection_name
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
    # Mem0 sends dimensions whenever embedding_dims is supplied, even at native size.
    name = embedder["config"]["model"].rsplit("/", 1)[-1].lower()
    if flag("EMBEDDING_SEND_DIMENSIONS", default=name != "bge-m3"):
        embedder["config"]["embedding_dims"] = dim
    return {
        "version": "v1.1",
        "llm": model("LLM"),
        "embedder": embedder,
        "history_db_path": HISTORY_URI,
        "vector_store": {
            "provider": "opengauss",
            "config": {
                "collection_name": collection_name(env["EMBEDDING_MODEL"], dim),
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
