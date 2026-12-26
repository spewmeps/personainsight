"""Read the db/core and db/console SQL shared by gsql, the backend and the worker."""

import re
from pathlib import Path

from personainsight.core.config import digest


def ddl(filename):
    # In the checkout these are links into db/core and db/console. Wheels contain regular files.
    return (Path(__file__).with_name("sql") / filename).read_text(encoding="utf-8")


def collection_name(model, dimensions):
    return "spark_persona_core_memory_vector_" + digest([model, dimensions])[:12]


def _check_dimensions(kind, dimensions):
    if kind == "floatvector" and not 1 <= int(dimensions) <= 4096:
        raise ValueError(
            f"GaussDB floatvector 维度须在 1 到 4096 之间，当前为 {dimensions}"
        )


def create_vector_table(cur, name, dimensions, *, progress=None):
    if not re.fullmatch(
        r"spark_persona_core_memory_vector_[a-f0-9]{12}(_entities)?", name
    ):
        raise ValueError("Invalid collection")
    cur.execute(
        """SELECT t.typname FROM pg_catalog.pg_class c
        JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        LEFT JOIN pg_catalog.pg_attribute a ON a.attrelid=c.oid
            AND a.attname='embedding' AND NOT a.attisdropped
        LEFT JOIN pg_catalog.pg_type t ON t.oid=a.atttypid
        WHERE n.nspname=current_schema() AND c.relname=%s""",
        (name,),
    )
    existing = cur.fetchone()
    if existing:
        if existing[0] not in ("vector", "floatvector"):
            raise RuntimeError(f"{name} 的 embedding 列缺失或类型不兼容")
        _check_dimensions(existing[0], dimensions)
        return existing[0]

    cur.execute("""SELECT t.typname FROM pg_catalog.pg_type t
        JOIN pg_catalog.pg_namespace n ON n.oid=t.typnamespace
        WHERE (t.typname='floatvector' AND n.nspname='pg_catalog')
           OR (t.typname='vector' AND pg_catalog.pg_type_is_visible(t.oid))""")
    available = {row[0] for row in cur}
    template = ddl("09_vector.sql")
    if "floatvector" in available:
        kind = "floatvector"
        # A pg_am entry alone does not establish DataVec text operator
        # compatibility. Use its default table storage and local scoring.
        template = template.split("CREATE INDEX :bm_index", 1)[0]
        template = template.replace("vector(:dimensions)", "floatvector(:dimensions)")
        template = template.replace(" WITH (storage_type=astore)", "")
    elif "vector" in available:
        kind = "vector"
    else:
        raise RuntimeError(
            "未找到可用的 vector 或 floatvector，请检查向量功能和 search_path"
        )
    _check_dimensions(kind, dimensions)
    statements = (
        template.replace(":collection", name)
        .replace(":scope_index", name + "_scope")
        .replace(":bm_index", name + "_bm")
        .replace(":dimensions", str(int(dimensions)))
    )
    stages = [f"创建 {kind}({dimensions}) 向量表", "创建范围索引"]
    if kind == "vector":
        stages.append("创建 BM25 索引")
    elif progress:
        progress("检测到 floatvector，关键词检索使用应用端 BM25")
    for stage, statement in zip(
        stages, statements.strip().rstrip(";").split(";"), strict=True
    ):
        if progress:
            progress(stage)
        cur.execute(statement)
    return kind
