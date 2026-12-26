"""SQLAlchemy connection for the configured openGauss or GaussDB driver."""

from sqlalchemy import create_engine
from sqlalchemy.dialects import registry

from personainsight.core.config import number
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import use_gaussdb

registry.register(
    "opengauss.psycopg2", "personainsight.repositories.dialects", "OpenGaussDialect"
)
registry.register(
    "opengauss.gaussdb", "personainsight.repositories.dialects", "HuaweiDialect"
)
vendor = use_gaussdb()
engine = create_engine(
    "opengauss+gaussdb://" if vendor else "opengauss+psycopg2://",
    creator=connect,
    **({} if vendor else {"use_native_hstore": False}),
    pool_pre_ping=True,
    pool_size=number("MEM0_POOL_SIZE", 4),
    max_overflow=number("MEM0_POOL_OVERFLOW", 6),
    pool_timeout=number("MEM0_POOL_TIMEOUT", 10),
)
