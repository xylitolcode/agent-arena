"""反作弊复核路由：GET 列表 / POST 处置。检测钩子在对局后自动落 pending flag。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services import anticheat

router = APIRouter(prefix="/api/anticheat", tags=["anticheat"])


class ResolveRequest(BaseModel):
    status: str  # confirmed | cleared


@router.get("/flags")
def get_flags(status: str | None = None) -> dict:
    return {"flags": anticheat.list_flags(status)}


@router.post("/flags/{flag_id}/resolve")
def resolve_flag(flag_id: int, req: ResolveRequest) -> dict:
    try:
        return anticheat.resolve(flag_id, req.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
