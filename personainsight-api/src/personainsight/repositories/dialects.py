from sqlalchemy.dialects.postgresql.base import PGDialect
from sqlalchemy.dialects.postgresql.psycopg2 import PGDialect_psycopg2

from personainsight.repositories.db_driver import driver as dbapi


class OpenGaussDialect(PGDialect_psycopg2):
    supports_statement_cache = True

    def _get_server_version_info(self, connection):
        # openGauss uses its own version banner. Read the wire compatibility version.
        version = connection.connection.driver_connection.server_version
        return version // 10000, version // 100 % 100, version % 100


class HuaweiDialect(PGDialect):
    # The Huawei adapter does not implement psycopg2's C-level type hooks.
    driver = "gaussdb"
    supports_statement_cache = True
    default_paramstyle = "pyformat"

    @classmethod
    def import_dbapi(cls):
        return dbapi()

    def _get_server_version_info(self, connection):
        version = int(
            connection.exec_driver_sql("SHOW server_version_num").scalar_one()
        )
        return version // 10000, version // 100 % 100, version % 100

    def is_disconnect(self, e, connection, cursor):
        return bool(connection and connection.closed)
