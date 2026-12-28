from fastapi import APIRouter, HTTPException

from personainsight.tools import registry

router = APIRouter(prefix="/api/v1/tools", tags=["tools"])


@router.get("")
async def available():
    return {"tools": registry.describe(catalog=registry.HTTP_TOOLS)}


@router.post("/{name}")
async def call(name: str, arguments: dict):
    try:
        return await registry.invoke(name, arguments, catalog=registry.HTTP_TOOLS)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from None
