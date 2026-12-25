"""openGauss implementation of the upstream server's db dependency."""

from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.dialects import registry
from sqlalchemy.dialects.postgresql.psycopg2 import PGDialect_psycopg2
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from personainsight.core.config import number
from personainsight.repositories.database import connect


class Base(DeclarativeBase):
    pass


class AdminSession(Session):
    def get(self, entity, ident, **kwargs):
        # JWT subjects arrive as strings. Normalize them for the UUID column.
        if isinstance(ident, str) and entity.__tablename__ == "users":
            ident = UUID(ident)
        return super().get(entity, ident, **kwargs)


class OpenGaussDialect(PGDialect_psycopg2):
    supports_statement_cache = True

    def _get_server_version_info(self, connection):
        # openGauss uses its own version banner. Read the wire compatibility version.
        version = connection.connection.driver_connection.server_version
        return version // 10000, version // 100 % 100, version % 100


registry.register("opengauss.psycopg2", __name__, "OpenGaussDialect")
engine = create_engine(
    "opengauss+psycopg2://",
    creator=connect,
    use_native_hstore=False,
    pool_pre_ping=True,
    pool_size=number("MEM0_POOL_SIZE", 4),
    max_overflow=number("MEM0_POOL_OVERFLOW", 6),
    pool_timeout=number("MEM0_POOL_TIMEOUT", 10),
)
SessionLocal = sessionmaker(
    bind=engine, class_=AdminSession, autoflush=False, expire_on_commit=False
)


def get_db():
    with SessionLocal() as session:
        yield session
