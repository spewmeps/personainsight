"""One-time transfer from the local read-only OpenSearch source. Pause writers first."""

import struct

import httpx

from personainsight.core.config import configure
from personainsight.core.resources import number
from personainsight.providers.memory.mem0.site_config import configuration
from personainsight.providers.vector_store import OpenGaussStore, transaction


def legacy_index(collection):
    # OpenSearch keeps the original collection names even after SQL upgrades.
    return "mem0_site_" + collection.removeprefix("spark_persona_core_memory_vector_")


def source(client, name):
    after = None
    while True:
        body = {"size": 200, "sort": ["id"]}
        if after:
            body["search_after"] = after
        data = client.post(f"/{name}/_search", json=body).raise_for_status().json()
        if data["timed_out"] or data["_shards"]["failed"]:
            raise RuntimeError("Incomplete source read")
        hits = data["hits"]["hits"]
        if not hits:
            break
        for hit in hits:
            row = hit["_source"]
            yield row["id"], row["vector_field"], row["payload"]
        after = hits[-1]["sort"]


def transfer(client, config):
    name = config["collection_name"]
    store = OpenGaussStore(**config)
    dim = store.embedding_model_dims
    index = legacy_index(name)
    records = list(source(client, index))
    total = client.get(f"/{index}/_count").raise_for_status().json()["count"]
    if not total or len(records) != total:
        raise RuntimeError("Empty or changing source")

    def packed(v):
        return struct.pack(f"<{dim}f", *v)

    expected = {mid: (p, packed(v)) for mid, v, p in records}
    with transaction() as cur:
        cur.execute(f"LOCK TABLE {name} IN EXCLUSIVE MODE")
        cur.execute(f"SELECT count(*) FROM {name}")
        if not cur.fetchone()[0]:
            store.bulk(cur, records)
        cur.execute(f"SELECT id,payload,embedding::text FROM {name}")
        for mid, p, v in cur:
            if expected.pop(mid, None) != (
                p,
                packed(map(float, v.strip("[]").split(","))),
            ):
                raise RuntimeError(
                    f"Different target content for {mid}, transaction cancelled"
                )
        if expected:
            raise RuntimeError("Missing target rows")
    print(name, total, "IDs, payloads and float32 vectors verified")


if __name__ == "__main__":
    configure()
    config = configuration()["vector_store"]["config"]
    with httpx.Client(
        base_url=f"http://127.0.0.1:{number('OPENSEARCH_PORT', 19200)}",
        trust_env=False,
        timeout=60,
    ) as client:
        transfer(client, config)
        config["collection_name"] += "_entities"
        index = legacy_index(config["collection_name"])
        response = client.head("/" + index)
        if response.status_code != 404:
            response.raise_for_status()
            if client.get("/" + index + "/_count").raise_for_status().json()["count"]:
                transfer(client, config)
