"""CLI diagnostics. Never print a DSN, query, traceback source or credentials."""

import os
import sys
import traceback
from contextlib import closing
from time import monotonic

import psycopg2
from personainsight.core.config import ROOT
from personainsight.core.resources import (
    DB_NAME,
    DB_PORT,
    DB_SCHEMA,
    DB_USER,
    SERVER_URL,
    SPARK_SCHEMA,
)
from personainsight.repositories.database import connect
from personainsight.repositories.db_driver import (
    driver,
    driver_dir,
    sqlstate,
    use_gaussdb,
)
from psycopg2.extensions import parse_dsn


def database_target():
    dsn = os.getenv("MEM0_DB_DSN")
    if not dsn:
        return f"本地 Unix socket，port={DB_PORT} dbname={DB_NAME} user={DB_USER}"
    try:
        params = parse_dsn(dsn)
    except psycopg2.Error:
        return "MEM0_DB_DSN 格式无法解析，已隐藏原文"
    # Unspecified parameters can also come from a libpq service file.
    fields = []
    for key in ("host", "hostaddr", "port", "dbname", "user", "sslmode"):
        value = params.get(key) or os.getenv("PG" + key.upper())
        if value:
            fields.append(f"{key}={value!r}")
    return "外部连接，显式参数 " + (" ".join(fields) or "使用 libpq 默认配置")


def database_error(exc):
    message = str(exc).lower()
    if "none of the server's sasl authentication mechanisms are supported" in message:
        return (
            "数据库 SASL 认证协商失败。当前 libpq 无法使用服务端提供的认证机制。"
            "请核对地址、端口和认证方式。华为 GaussDB 用户请检查 MEM0_DB_DRIVER，参阅 docs/deployment/gaussdb-driver.md。"
        )
    for token, hint in (
        ("password authentication failed", "数据库账号或密码验证失败"),
        (
            "no pg_hba.conf entry",
            "数据库拒绝该来源或连接方式，请核对访问规则和 SSL 配置",
        ),
        ("connection refused", "连接被拒绝，请检查数据库监听地址和端口"),
        ("timeout", "数据库连接或操作超时"),
        ("could not translate host", "数据库主机名解析失败"),
        ("no such file or directory", "请检查本地数据库套接字路径和服务状态"),
        ("invalid dsn", "MEM0_DB_DSN 格式错误"),
        ("ssl", "请核对数据库 SSL 模式和证书"),
    ):
        if token in message:
            return hint
    return f"数据库操作失败，SQLSTATE={sqlstate(exc) or '未知'}，请核对数据库服务日志"


class Diagnostics:
    def __init__(self, inherited):
        self.inherited = inherited
        self.enabled = False
        self.start = monotonic()

    def log(self, message):
        if self.enabled:
            print(
                f"[debug +{monotonic() - self.start:.3f}s] {message}", file=sys.stderr
            )

    def describe(self, command):
        if not self.enabled:
            return
        self.log(
            f"命令={command} Python={sys.version.split()[0]} 解释器={sys.executable}"
        )
        self.log(f"配置文件={ROOT / '.env'} 存在={(ROOT / '.env').is_file()}")
        key = "MEM0_DB_DSN"
        source = (
            "进程环境变量"
            if key in self.inherited
            else ".env"
            if key in os.environ
            else "默认值"
        )
        self.log(f"{key} 来源={source}，{database_target()}")
        self.log(f"HTTP API={SERVER_URL}，与数据库连接单独配置")
        if use_gaussdb():
            dbapi = driver()
            self.log(
                f"gaussdb={dbapi.__version__} 华为 libpq={dbapi.pq.version()} 模式={os.getenv('MEM0_GAUSSDB_MODE')}"
            )
            self.log(
                f"驱动目录={driver_dir()} MEM0_DB_TIMEOUT={os.getenv('MEM0_DB_TIMEOUT', '5')!r}s"
            )
            return
        self.log(
            f"psycopg2={psycopg2.__version__} libpq 编译版本={getattr(psycopg2, '__libpq_version__', '未知')} 运行版本={getattr(psycopg2.extensions, 'libpq_version', lambda: '未知')()}"
        )
        self.log(
            f"驱动路径={psycopg2.__file__} MEM0_DB_TIMEOUT={os.getenv('MEM0_DB_TIMEOUT', '5')!r}s"
        )

    def failure(self, exc):
        if self.enabled:
            for frame in traceback.extract_tb(exc.__traceback__):
                self.log(f"{frame.filename}:{frame.lineno} {frame.name}()")


def check_db(debug):
    debug.log(f"开始数据库连接和认证，应用模式={DB_SCHEMA}，来源模式={SPARK_SCHEMA}")
    with closing(connect()) as conn, conn.cursor() as cur:
        if use_gaussdb():
            debug.log(f"认证成功，服务端协议版本={conn.pgconn.protocol_version}")
        else:
            debug.log(
                f"认证成功，服务端协议版本={conn.info.protocol_version} SSL={conn.info.ssl_in_use}"
            )
        cur.execute("SELECT 1")
        if cur.fetchone() != (1,):
            raise RuntimeError("SELECT 1 返回异常")
    print("数据库连接、认证和 SELECT 1 均成功")
