"""Mem0 2.2.1 adapter for openGauss DataVec. All credentials stay server-side."""

import json
import re
import sys
from contextvars import ContextVar
from dataclasses import dataclass
from uuid import uuid4

from mem0.vector_stores.base import VectorStoreBase
from psycopg2.extras import Json, execute_values
from pydantic import BaseModel

from personainsight.repositories.analytics import aggregate, predicates
from personainsight.repositories.database import transaction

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
            args.append(Json({key: value}))
    for op, day in ((">=", start), ("<", end)):
        if day:
            terms.append(f"day_key {op} %s")
            args.append(int(day.strftime("%Y%m%d")))
    suffix, values = predicates(logic, periods)
    return " AND ".join(terms) + suffix, [*args, *values]


class OpenGaussStore(VectorStoreBase):
    def __init__(self, collection_name, embedding_model_dims):
        if not re.fullmatch(r"mem0_site_[a-f0-9]{12}(_entities)?", collection_name):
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
            cur.execute(
                "SELECT 1 FROM pg_tables WHERE schemaname=current_user AND tablename=%s",
                (name,),
            )
            if cur.fetchone():
                return
            cur.execute(f"""CREATE TABLE {name} (
                id varchar(128) PRIMARY KEY, subject text, day_key integer,
                event_ms bigint NOT NULL, payload jsonb NOT NULL,
                embedding vector({self.embedding_model_dims}) NOT NULL, body text NOT NULL
            ) WITH (storage_type=astore)""")
            cur.execute(f"CREATE INDEX {name}_scope ON {name}(subject,day_key)")
            cur.execute(f"CREATE INDEX {name}_bm ON {name} USING bm25(body)")

    def vector(self, values):
        if len(values) != self.embedding_model_dims:
            raise ValueError("Embedding dimension mismatch")
        return json.dumps([float(x) for x in values], allow_nan=False)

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
            Json(p),
            body,
        )

    def bulk(self, cur, rows):
        execute_values(
            cur,
            f"INSERT INTO {self.collection_name} (id,embedding,subject,day_key,event_ms,payload,body) VALUES %s",
            [(i, self.vector(v), *self.fields(p)) for i, v, p in rows],
            template="(%s,%s::vector,%s,%s,%s,%s::jsonb,%s)",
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
            sets.append("embedding=%s::vector")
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
                f"""SELECT id,payload,1-(embedding <=> %s::vector) AS score
                FROM {self.collection_name} WHERE {where} ORDER BY score DESC,id LIMIT %s""",
                [self.vector(vectors), *args, top_k],
            )
            return [Hit(*r) for r in cur]

    def keyword_search(self, query, top_k=5, filters=None):
        if not query.strip():
            return []
        where, args = conditions(filters, *window.get())
        with transaction() as cur:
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
