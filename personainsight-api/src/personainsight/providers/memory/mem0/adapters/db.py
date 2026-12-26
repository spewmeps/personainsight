"""openGauss implementation of the upstream server's db dependency."""

from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.dialects import registry
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from personainsight.core.config import number
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import use_gaussdb


class Base(DeclarativeBase):
    pass


class AdminSession(Session):
    def get(self, entity, ident, **kwargs):
        # JWT subjects arrive as strings. Normalize them for the UUID column.
        if isinstance(ident, str) and entity.__tablename__ == "users":
            ident = UUID(ident)
        return super().get(entity, ident, **kwargs)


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
SessionLocal = sessionmaker(
    bind=engine, class_=AdminSession, autoflush=False, expire_on_commit=False
)


def get_db():
    with SessionLocal() as session:
        yield session
