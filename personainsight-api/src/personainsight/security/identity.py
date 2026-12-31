"""PersonaInsight credentials. Authentication never grants implicit publisher access."""

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import bcrypt
from fastapi import Depends, HTTPException, Request
from jose import JWTError, jwt

from personainsight.core.credentials import secret
from personainsight.repositories.database import transaction

ISSUER = "personainsight/v1"
ACCOUNT = "spark_persona_console_auth_account"
SESSION = "spark_persona_console_auth_refresh_token"
KEYS = "spark_persona_core_auth_api_key"


@dataclass(frozen=True)
class Identity:
    id: str
    role: str
    kind: str
    email: str = ""
    key_id: str = ""

    @property
    def publisher(self):
        return self.kind == "publisher"

    @property
    def admin(self):
        return self.kind == "session" and self.role == "admin"


def denied():
    return HTTPException(401, "无效或已过期的凭据")


def matches(value, stored):
    try:
        return len(value.encode()) <= 72 and bcrypt.checkpw(
            value.encode(), stored.encode()
        )
    except ValueError:
        return False


def hashed(value):
    if len(value) < 8 or len(value.encode()) > 72:
        raise HTTPException(422, "密码至少 8 个字符且不超过 72 字节")
    return bcrypt.hashpw(value.encode(), bcrypt.gensalt()).decode()


def issue(cur, uid):
    now = datetime.now(UTC)
    jti = str(uuid4())
    expires = now + timedelta(days=30)
    cur.execute(
        f"INSERT INTO {SESSION}(jti,user_id,created_at,expires_at) VALUES (%s,%s,%s,%s)",
        (jti, uid, now, expires),
    )

    def sign(kind, end):
        return jwt.encode(
            {"iss": ISSUER, "sub": str(uid), "jti": jti, "kind": kind, "exp": end},
            secret("jwt.key"),
            algorithm="HS256",
        )

    return {
        "access_token": sign("access", now + timedelta(minutes=15)),
        "refresh_token": sign("refresh", expires),
        "token_type": "bearer",
    }


def decode(token, kind):
    try:
        data = jwt.decode(
            token,
            secret("jwt.key"),
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require_exp": True, "require_iss": True},
        )
        if data["kind"] != kind:
            raise denied()
        return str(UUID(data["sub"])), str(UUID(data["jti"]))
    except (JWTError, KeyError, ValueError, TypeError, AttributeError):
        raise denied() from None


def session(request: Request):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise denied()
    uid, jti = decode(token, "access")
    with transaction() as cur:
        cur.execute(
            f"""SELECT a.role,a.email FROM {ACCOUNT} a JOIN {SESSION} s ON a.id=s.user_id
        WHERE a.id=%s AND s.jti=%s AND s.used_at IS NULL AND s.expires_at>current_timestamp""",
            (uid, jti),
        )
        row = cur.fetchone()
    if not row:
        raise denied()
    return Identity(uid, row[0], "session", row[1])


def verify_auth(request: Request):
    key = request.headers.get("x-api-key")
    if not key:
        return session(request)
    if hmac.compare_digest(key.encode(), secret("server.key").encode()):
        scope = request.headers.get("X-Site-Subject", "").strip()
        if not scope or scope == "*":
            raise HTTPException(403, "发布器需要明确主体")
        return Identity(scope, "service", "publisher")
    if not key.startswith(("pi_", "m0sk_")) or len(key) < 32:
        raise denied()
    with transaction() as cur:
        cur.execute(
            f"""SELECT k.id::text,a.id::text,k.key_hash FROM {KEYS} k
        JOIN {ACCOUNT} a ON k.created_by=a.id WHERE k.key_prefix=%s AND k.revoked_at IS NULL""",
            (key[:12],),
        )
        for kid, uid, stored in cur.fetchall():
            if matches(key, stored):
                cur.execute(
                    f"UPDATE {KEYS} SET last_used_at=current_timestamp WHERE id=%s AND revoked_at IS NULL",
                    (kid,),
                )
                if cur.rowcount == 1:
                    return Identity(uid, "user", "key", key_id=kid)
    raise denied()


AUTHENTICATED = Depends(verify_auth)


def require_admin(actor=AUTHENTICATED):
    if not actor.admin:
        raise HTTPException(403, "需要管理员会话")
    return actor


async def require_publisher(request: Request, actor=AUTHENTICATED):
    if not actor.publisher:
        raise HTTPException(403, "仅允许内部发布器")
    if "subject" in request.path_params:
        if request.path_params["subject"] != actor.id:
            raise HTTPException(403, "发布主体不匹配")
        return actor
    data = await request.json()
    field = "subject" if request.url.path.endswith("/purge") else "user_id"
    if not isinstance(data, dict) or data.get(field) != actor.id:
        raise HTTPException(403, "发布主体不匹配")
    return actor
