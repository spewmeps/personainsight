"""Read-only user insights for administrators and explicitly granted API keys."""

import logging
import os
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, TypeAdapter, ValidationError

from personainsight.models.insights import Input, Query, Result, Uid
from personainsight.repositories.insights import open_subject
from personainsight.security.identity import AUTHENTICATED
from personainsight.services.user_insights import read_insights

router = APIRouter(prefix="/api/v1/users", tags=["insights"])
audit = logging.getLogger("uvicorn.error.insights")
SCOPES = {
    "raw_data": "raw",
    "panorama": "panorama",
    "memories": "memory",
    "observations": "observation",
    "profiles": "profile",
}


class Grant(Input):
    tenant: str
    uids: set[Uid] = Field(min_length=1)
    scopes: set[str]


def authorize(actor, query):
    if actor.admin:
        return None, True
    if actor.kind != "key" or not actor.key_id:
        raise HTTPException(403, "ACCESS_DENIED")
    try:
        grants = TypeAdapter(dict[str, Grant]).validate_json(
            os.getenv("INSIGHTS_GRANTS", "{}")
        )
    except ValidationError:
        raise HTTPException(503, "INVALID_GRANTS") from None
    grant = grants.get(actor.key_id)
    needed = {f"insights:{SCOPES[name]}:read" for name in query.include}
    if query.expand_evidence:
        needed.add("insights:evidence:read")
    if (
        not grant
        or grant.tenant != os.getenv("MEM0_TENANT", "demo")
        or not needed <= grant.scopes
    ):
        raise HTTPException(403, "ACCESS_DENIED")
    return grant.uids, "insights:raw:read" in grant.scopes


@router.post("/insights", response_model=Result, response_model_exclude_unset=True)
def insights(query: Query, request: Request, response: Response, actor=AUTHENTICATED):
    trace = getattr(request.state, "trace", None) or uuid4().hex
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Request-ID"] = trace
    outcome = "error"
    subject = "-"
    try:
        allowed, raw_access = authorize(actor, query)
        with open_subject(query, allowed) as site:
            subject = request.state.site_subject = site.subject
            result = read_insights(site, query, raw_access, trace)
        outcome = result.status
        return result
    except HTTPException as exc:
        outcome = exc.status_code
        raise
    finally:
        audit.info(
            "insights request=%s actor=%s subject=%s dimensions=%s evidence=%s outcome=%s",
            trace,
            actor.key_id or actor.id,
            subject,
            ",".join(query.include),
            query.expand_evidence,
            outcome,
        )
