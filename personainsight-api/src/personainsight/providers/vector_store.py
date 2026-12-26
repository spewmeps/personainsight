"""Mem0 2.2.1 adapter for openGauss DataVec. All credentials stay server-side."""

import json
import math
import re
import sys
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import uuid4

from mem0.vector_stores.base import VectorStoreBase
from pydantic import BaseModel

from personainsight.migrations import create_vector_table
from personainsight.providers.keyword import rank_bm25
from personainsight.repositories.analytics import aggregate, predicates
from personainsight.repositories.database import transaction
from personainsight.repositories.db_driver import execute_values, json_param

window = ContextVar("search_window", default=(None, None))


class OpenGaussConfig(BaseModel):
    collection_name: str
    embedding_model_dims: int


def register():
    # Mem0 resolves the config by module name before calling the store factory.
    from mem0.utils.factory import VectorStoreFactory
    from mem0.vector_stores.configs import VectorStoreConfig

    sys.modules["mem0.configs.vector_stores.opengauss"] = sys.modules[__name__]
    VectorStoreConfig._provider_configs.default["opengauss"] = "OpenGaussConfig"
    VectorStoreFactory.provider_to_class["opengauss"] = __name__ + ".OpenGaussStore"


@dataclass
class Hit:
    id: str
    payload: dict
    score: float = 0.0


def conditions(filters, start=None, end=None, logic=None, periods=None):
    terms, args = ["TRUE"], []
    for key, value in (filters or {}).items():
        if value is None:
            continue
        if not isinstance(value, (str, bool, int, float)):
            raise TypeError("Expected scalar metadata filter")
        if value == "*":
            terms.append("(payload->>%s) IS NOT NULL")
            args.append(key)
        elif key == "user_id":
            terms.append("subject=%s")
            args.append(value)
        else:
            terms.append("payload @> %s::jsonb")
            args.append(json_param({key: value}))
    for op, day in ((">=", start), ("<", end)):
        if day:
            terms.append(f"day_key {op} %s")
            args.append(int(day.strftime("%Y%m%d")))
    suffix, values = predicates(logic, periods)
    return " AND ".join(terms) + suffix, [*args, *values]


class OpenGaussStore(VectorStoreBase):
    def __init__(self, collection_name, embedding_model_dims):
        if not re.fullmatch(
            r"spark_persona_core_memory_vector_[a-f0-9]{12}(_entities)?",
            collection_name,
        ):
            raise ValueError("Invalid collection")
        self.collection_name = collection_name
        self.embedding_model_dims = int(embedding_model_dims)
        self.create_col(collection_name, self.embedding_model_dims)

    def create_col(self, name, vector_size, distance="cosine"):
        if (
            name != self.collection_name
            or vector_size != self.embedding_model_dims
            or distance != "cosine"
        ):
            raise ValueError("Invalid collection configuration")
        with transaction() as cur:
            self.vector_type = create_vector_table(cur, name, self.embedding_model_dims)

    @property
    def vector_cast(self):
        if self.vector_type == "floatvector":
            return f"floatvector({self.embedding_model_dims})"
        return "vector"

    @property
    def similarity_sql(self):
        if self.vector_type == "floatvector":
            return f"1-cosine_distance(embedding, %s::{self.vector_cast})"
        return "1-(embedding <=> %s::vector)"

    def vector(self, values):
        if values is None or len(values) != self.embedding_model_dims:
            actual = len(values) if values is not None else "空"
            raise ValueError(
                f"模型返回向量维度为 {actual}，与 VECTOR_DIMENSION={self.embedding_model_dims} 不一致"
            )
        try:
            numbers = [float(x) for x in values]
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError("向量元素必须是非空数值") from exc
        if self.vector_type == "floatvector" and any(
            not math.isfinite(x) or abs(x) > 3.4028234663852886e38 for x in numbers
        ):
            raise ValueError("floatvector 元素必须是有限的单精度浮点数")
        return json.dumps(numbers, allow_nan=False, separators=(",", ":"))

    @staticmethod
    def fields(p):
        body = p.get("data", "")
        other = p.get("text_lemmatized")
        if other and other != body:
            body += " " + other
        return (
            p.get("user_id"),
            p.get("event_day") or p.get("evidence_end_day"),
            p.get("event_ms") or 0,
            json_param(p),
            body,
        )

    def bulk(self, cur, rows):
        execute_values(
            cur,
            f"INSERT INTO {self.collection_name} (id,embedding,subject,day_key,event_ms,payload,body) VALUES %s",
            [(i, self.vector(v), *self.fields(p)) for i, v, p in rows],
            template=f"(%s,%s::{self.vector_cast},%s,%s,%s,%s::jsonb,%s)",
            page_size=50,
        )

    def insert(self, vectors, payloads=None, ids=None):
        if ids is None:
            ids = [str(uuid4()) for _ in vectors]
        if payloads is None:
            payloads = [{} for _ in vectors]
        with transaction() as cur:
            self.bulk(cur, zip(ids, vectors, payloads, strict=True))

    def update(self, vector_id, vector=None, payload=None):
        sets, args = [], []
        if vector is not None:
            sets.append(f"embedding=%s::{self.vector_cast}")
            args.append(self.vector(vector))
        if payload is not None:
            sets.append("subject=%s,day_key=%s,event_ms=%s,payload=%s::jsonb,body=%s")
            args.extend(self.fields(payload))
        if sets:
            with transaction() as cur:
                cur.execute(
                    f"UPDATE {self.collection_name} SET {','.join(sets)} WHERE id=%s",
                    [*args, vector_id],
                )
                if not cur.rowcount:
                    raise KeyError(vector_id)

    def get(self, vector_id):
        with transaction() as cur:
            cur.execute(
                f"SELECT id,payload FROM {self.collection_name} WHERE id=%s",
                (vector_id,),
            )
            row = cur.fetchone()
            return Hit(*row) if row else None

    def delete(self, vector_id):
        with transaction() as cur:
            cur.execute(f"DELETE FROM {self.collection_name} WHERE id=%s", (vector_id,))

    def list(self, filters=None, top_k=None):
        where, args = conditions(filters)
        with transaction() as cur:
            cur.execute(
                f"SELECT id,payload FROM {self.collection_name} WHERE {where} ORDER BY id LIMIT %s",
                [*args, top_k],
            )
            return [[Hit(*r) for r in cur]]

    def search(self, query, vectors, top_k=5, filters=None):
        where, args = conditions(filters, *window.get())
        with transaction() as cur:
            cur.execute(
                f"""SELECT id,payload,{self.similarity_sql} AS score
                FROM {self.collection_name} WHERE {where} ORDER BY score DESC,id LIMIT %s""",
                [self.vector(vectors), *args, top_k],
            )
            return [Hit(*r) for r in cur]

    def keyword_search(self, query, top_k=5, filters=None):
        if not query.strip():
            return []
        where, args = conditions(filters, *window.get())
        with transaction() as cur:
            if self.vector_type == "floatvector":
                cur.execute(
                    f"SELECT id,body FROM {self.collection_name} WHERE {where}", args
                )
                ranked = rank_bm25(cur, query, top_k)
                if not ranked:
                    return []
                cur.execute(
                    f"SELECT id,payload FROM {self.collection_name} WHERE {where} AND id IN %s",
                    [*args, tuple(key for key, _ in ranked)],
                )
                payloads = dict(cur.fetchall())
                return [
                    Hit(key, payloads[key], score)
                    for key, score in ranked
                    if key in payloads
                ]
            cur.execute(
                f"""SELECT id,payload,body <&> %s AS score FROM {self.collection_name}
                WHERE {where} ORDER BY body <&> %s DESC LIMIT %s""",
                [query, *args, query, top_k],
            )
            return [Hit(*r) for r in cur]

    def page(self, filters, limit, cursor=None, start=None, end=None, events=False):
        return self.query_page(filters, limit, cursor, start, end, events)[0]

    def popularity(self, filters, timing):
        if not filters.get("user_id") or filters["user_id"] == "*":
            raise ValueError("热度排序需要指定用户")
        where, args = conditions(filters, timing.start, timing.end, timing.logic)
        with transaction() as cur:
            cur.execute(
                f"""SELECT payload->>'article_id',count(*) FROM {self.collection_name}
                WHERE {where} AND (payload->>'write_key') IS NOT NULL AND (payload->>'article_id') IS NOT NULL
                AND (payload->>'knowledge_level')='fact' GROUP BY 1""",
                args,
            )
            return dict(cur.fetchall())

    def query_page(
        self,
        filters,
        limit,
        cursor=None,
        start=None,
        end=None,
        events=False,
        *,
        logic=None,
        group_by=None,
        periods=None,
    ):
        where, args = conditions(filters, start, end, logic, periods)
        report = {}
        if events:
            where += " AND (payload->>'write_key') IS NOT NULL"
        distinct = (
            "count(distinct payload->>'article_id')"
            if events and filters.get("knowledge_level") == "fact"
            else "0"
        )
        table = self.collection_name
        with transaction() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            if group_by or periods:
                total, articles, report = aggregate(
                    cur, table, where, args, group_by, periods, start, end
                )
            else:
                cur.execute(
                    f"SELECT count(*),{distinct} FROM {table} WHERE {where}", args
                )
                total, articles = cur.fetchone()
            if not limit:
                return ([], total, articles, None), report
            order = "event_ms DESC,id" if events else "id"
            if cursor:
                if events:
                    stamp, mid = cursor
                    where += " AND (event_ms<%s OR (event_ms=%s AND id>%s))"
                    args.extend([stamp, stamp, mid])
                else:
                    (mid,) = cursor
                    where += " AND id>%s"
                    args.append(mid)
            cur.execute(
                f"SELECT id,payload,event_ms FROM {table} WHERE {where} ORDER BY {order} LIMIT %s",
                [*args, limit + 1],
            )
            rows = cur.fetchall()
        next_cursor = None
        if len(rows) > limit:
            rows.pop()
            mid, _, stamp = rows[-1]
            next_cursor = [stamp, mid] if events else [mid]
        return (rows, total, articles, next_cursor), report

    def list_cols(self):
        with transaction() as cur:
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname=current_user")
            return [r[0] for r in cur]

    def col_info(self):
        with transaction() as cur:
            cur.execute(f"SELECT count(*) FROM {self.collection_name}")
            return {
                "name": self.collection_name,
                "count": cur.fetchone()[0],
                "dimension": self.embedding_model_dims,
            }

    def delete_col(self):
        with transaction() as cur:
            cur.execute(f"DROP TABLE {self.collection_name}")

    def reset(self):
        self.delete_col()
        self.create_col(self.collection_name, self.embedding_model_dims)
