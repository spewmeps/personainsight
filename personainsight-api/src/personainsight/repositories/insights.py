"""Resolve registered subjects without scanning the console account registry."""

import json
import os
from contextlib import closing, contextmanager

from fastapi import HTTPException

from personainsight.core.config import ACCOUNTS, digest, encode
from personainsight.engine.profiles import block_filter
from personainsight.repositories.database import owner_id, transaction
from personainsight.repositories.local import UserNotOnboarded
from personainsight.services.site import Site


def resolve(query, allowed):
    tenant = os.getenv("MEM0_TENANT", "demo")
    scope = digest([tenant, "extended", None])
    aliases = {uid: name for name, uid in ACCOUNTS.items()}
    where = ["i.key='instance'", "coalesce(d.value,'false') <> 'true'"]
    args = []
    if query.uid:
        where.append("i.owner_id=%s")
        args.append(owner_id(scope, query.uid))
    else:
        where.append("i.owner_id LIKE %s AND trim(r.body::json->>'w3id')=%s")
        args.extend([scope + ":%", query.w3id])
    if allowed is not None:
        where.append("i.owner_id IN %s")
        args.append(tuple(owner_id(scope, uid) for uid in allowed))
    registered = "k.owner_id IS NOT NULL"
    if aliases:
        registered += " OR (a.value='true' AND i.owner_id IN %s)"
        args.append(tuple(owner_id(scope, uid) for uid in aliases))
    matches = []
    with transaction() as cur:
        cur.execute(
            f"""
            SELECT i.owner_id,i.value,r.body,b.value,v.value
            FROM spark_persona_core_sync_user_state i
            LEFT JOIN spark_persona_core_sync_user_state k ON k.owner_id=i.owner_id AND k.key='spark_keys'
            LEFT JOIN spark_persona_core_sync_user_state a ON a.owner_id=i.owner_id AND a.key='activity_imported'
            LEFT JOIN spark_persona_core_sync_user_state d ON d.owner_id=i.owner_id AND d.key='spark_deleted'
            LEFT JOIN spark_persona_core_sync_user_state b ON b.owner_id=i.owner_id AND b.key='blocked'
            LEFT JOIN spark_persona_core_sync_user_state v ON v.owner_id=i.owner_id AND v.key='revoked'
            LEFT JOIN spark_persona_core_source_record r ON r.owner_id=i.owner_id AND r.id='profile:P01:v1'
            WHERE {" AND ".join(where)} AND ({registered})
        """,
            tuple(args),
        )
        for owner, instance, raw, terms, revoked in cur:
            uid = owner[len(scope) + 1 :]
            if query.w3id:
                identity = json.loads(raw or "{}")
                if identity.get("article_id") in json.loads(
                    revoked or "[]"
                ) or block_filter(json.loads(terms or "[]"))(encode(identity)):
                    continue
            matches.append((uid, json.loads(instance)))
            if len(matches) > 1:
                raise HTTPException(409, "AMBIGUOUS_W3ID")
    if not matches:
        raise HTTPException(404, "USER_NOT_FOUND")
    uid, instance = matches[0]
    token = digest([tenant, "extended", uid, instance])
    return aliases.get(uid, uid), f"{uid}-extended-{token[:16]}"


@contextmanager
def open_subject(query, allowed):
    user, subject = resolve(query, allowed)
    try:
        site = Site(user, "extended")
    except UserNotOnboarded:
        raise HTTPException(404, "USER_NOT_FOUND") from None
    with closing(site.db), closing(site.engine):
        if site.subject != subject or site.get("spark_deleted", False):
            raise HTTPException(409, "SNAPSHOT_CHANGED")
        revision = site.revision()
        instance = site.get("instance")
        yield site
        if instance != site.get("instance") or revision != site.revision():
            raise HTTPException(409, "SNAPSHOT_CHANGED")
