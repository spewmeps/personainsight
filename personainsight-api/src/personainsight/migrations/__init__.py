"""Read the db/core and db/console SQL shared by gsql, the backend and the worker."""

import re
from pathlib import Path

from personainsight.core.config import digest


def ddl(filename):
    # In the checkout these are links into db/core and db/console. Wheels contain regular files.
    return (Path(__file__).with_name("sql") / filename).read_text(encoding="utf-8")


def collection_name(model, dimensions):
    return "spark_persona_core_memory_vector_" + digest([model, dimensions])[:12]


def create_vector_table(cur, name, dimensions):
    if not re.fullmatch(
        r"spark_persona_core_memory_vector_[a-f0-9]{12}(_entities)?", name
    ):
        raise ValueError("Invalid collection")
    cur.execute(
        "SELECT 1 FROM pg_tables WHERE schemaname=current_schema() AND tablename=%s",
        (name,),
    )
    if cur.fetchone():
        return
    cur.execute(
        ddl("09_vector.sql")
        .replace(":collection", name)
        .replace(":scope_index", name + "_scope")
        .replace(":bm_index", name + "_bm")
        .replace(":dimensions", str(int(dimensions)))
    )
