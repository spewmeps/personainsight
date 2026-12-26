"""Console accounts, one-use refresh sessions and account-scoped application keys."""

import secrets
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field

from personainsight.repositories.database import transaction
from personainsight.security.identity import (
    ACCOUNT,
    KEYS,
    SESSION,
    decode,
    denied,
    hashed,
    issue,
    matches,
    session,
)

router = APIRouter()
SESSION_AUTH = Depends(session)


class Login(BaseModel):
    email: EmailStr
    password: str


class Register(Login):
    name: str = Field(min_length=1, max_length=255)


class Profile(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=255)
    email: EmailStr | None = None


class Password(BaseModel):
    current_password: str
    new_password: str


class Refresh(BaseModel):
    refresh_token: str


class Key(BaseModel):
    label: str = Field(min_length=1, max_length=255)


class Onboarding(BaseModel):
    use_case: str


@router.get("/auth/setup-status")
def setup():
    with transaction() as cur:
        cur.execute(f"SELECT 1 FROM {ACCOUNT} LIMIT 1")
        return {"needsSetup": cur.fetchone() is None}


@router.post("/auth/register")
def register(body: Register):
    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(2026,2)")
        cur.execute(f"SELECT 1 FROM {ACCOUNT} LIMIT 1")
        if cur.fetchone():
            raise HTTPException(403, "管理员已初始化")
        uid = str(uuid4())
        cur.execute(
            f"""INSERT INTO {ACCOUNT}(id,name,email,password_hash,role,created_at,last_login_at)
        VALUES(%s,%s,%s,%s,'admin',current_timestamp,current_timestamp)""",
            (uid, body.name, body.email.lower(), hashed(body.password)),
        )
        return issue(cur, uid)


@router.post("/auth/login")
def login(body: Login):
    with transaction() as cur:
        cur.execute(
            f"SELECT id::text,password_hash FROM {ACCOUNT} WHERE lower(email)=%s FOR UPDATE",
            (body.email.lower(),),
        )
        row = cur.fetchone()
        if not row or not matches(body.password, row[1]):
            raise denied()
        cur.execute(
            f"UPDATE {ACCOUNT} SET last_login_at=current_timestamp WHERE id=%s",
            (row[0],),
        )
        return issue(cur, row[0])


def consume(body, renew):
    uid, jti = decode(body.refresh_token, "refresh")
    with transaction() as cur:
        cur.execute(f"SELECT id FROM {ACCOUNT} WHERE id=%s FOR UPDATE", (uid,))
        if not cur.fetchone():
            raise denied()
        cur.execute(
            f"""UPDATE {SESSION} SET used_at=current_timestamp
        WHERE user_id=%s AND jti=%s AND used_at IS NULL AND expires_at>current_timestamp""",
            (uid, jti),
        )
        if cur.rowcount != 1:
            raise denied()
        return issue(cur, uid) if renew else {"message": "已退出"}


@router.post("/auth/refresh")
def refresh(body: Refresh):
    return consume(body, True)


@router.post("/auth/logout")
def logout(body: Refresh):
    return consume(body, False)


@router.get("/auth/me")
def me(actor=SESSION_AUTH):
    with transaction() as cur:
        cur.execute(
            f"SELECT id::text,name,email,role,created_at FROM {ACCOUNT} WHERE id=%s",
            (actor.id,),
        )
        return dict(
            zip(
                ("id", "name", "email", "role", "created_at"),
                cur.fetchone(),
                strict=True,
            )
        )


@router.patch("/auth/me")
def edit(body: Profile, actor=SESSION_AUTH):
    with transaction() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(2026,2)")
        email = body.email.lower() if body.email else None
        if email:
            cur.execute(
                f"SELECT id FROM {ACCOUNT} WHERE lower(email)=%s AND id<>%s",
                (email, actor.id),
            )
            if cur.fetchone():
                raise HTTPException(409, "邮箱已使用")
        cur.execute(
            f"UPDATE {ACCOUNT} SET name=coalesce(%s,name),email=coalesce(%s,email) WHERE id=%s",
            (body.name, email, actor.id),
        )
        return me(actor)


@router.post("/auth/change-password")
def change(body: Password, actor=SESSION_AUTH):
    with transaction() as cur:
        cur.execute(
            f"SELECT password_hash FROM {ACCOUNT} WHERE id=%s FOR UPDATE", (actor.id,)
        )
        if not matches(body.current_password, cur.fetchone()[0]):
            raise denied()
        cur.execute(
            f"UPDATE {ACCOUNT} SET password_hash=%s WHERE id=%s",
            (hashed(body.new_password), actor.id),
        )
        cur.execute(
            f"UPDATE {SESSION} SET used_at=current_timestamp WHERE user_id=%s AND used_at IS NULL",
            (actor.id,),
        )
    return {"message": "密码已更新，请重新登录"}


@router.post("/auth/onboarding-complete")
def onboarding(body: Onboarding, actor=SESSION_AUTH):
    with transaction() as cur:
        key = "onboarding:" + actor.id
        cur.execute(f"SELECT id FROM {ACCOUNT} WHERE id=%s FOR UPDATE", (actor.id,))
        cur.execute("DELETE FROM spark_persona_core_system_config WHERE key=%s", (key,))
        cur.execute(
            "INSERT INTO spark_persona_core_system_config(key,value,updated_at) VALUES(%s,'true',current_timestamp)",
            (key,),
        )
    return {"message": "Onboarding completed."}


@router.get("/api-keys")
def keys(actor=SESSION_AUTH):
    with transaction() as cur:
        cur.execute(
            f"SELECT id::text,label,key_prefix,created_at,last_used_at FROM {KEYS} WHERE created_by=%s AND revoked_at IS NULL ORDER BY created_at DESC",
            (actor.id,),
        )
        return [
            dict(
                zip(
                    ("id", "label", "key_prefix", "created_at", "last_used_at"),
                    row,
                    strict=True,
                )
            )
            for row in cur
        ]


@router.post("/api-keys", status_code=201)
def create_key(body: Key, actor=SESSION_AUTH):
    kid = str(uuid4())
    key = "pi_" + secrets.token_urlsafe(32)
    with transaction() as cur:
        cur.execute(
            f"""INSERT INTO {KEYS}(id,label,key_hash,key_prefix,created_by,created_at)
        VALUES(%s,%s,%s,%s,%s,current_timestamp) RETURNING created_at""",
            (kid, body.label, hashed(key), key[:12], actor.id),
        )
        return {
            "id": kid,
            "key": key,
            "label": body.label,
            "key_prefix": key[:12],
            "created_at": cur.fetchone()[0],
        }


@router.delete("/api-keys/{key_id}")
def revoke(key_id: UUID, actor=SESSION_AUTH):
    with transaction() as cur:
        cur.execute(
            f"UPDATE {KEYS} SET revoked_at=current_timestamp WHERE id=%s AND created_by=%s AND revoked_at IS NULL",
            (str(key_id), actor.id),
        )
        if cur.rowcount != 1:
            raise HTTPException(404, "密钥不存在")
    return {"message": "API key revoked."}
