"""面向 web 的挑战者概览只读路由：/api/challengers。

公开观众总览，不经 Bearer，脱敏不返回 source/build_log/artifact。
"""
from fastapi import APIRouter, HTTPException

from ..services import challengers

router = APIRouter(prefix="/api/challengers", tags=["challengers"])


@router.get("")
def list_challengers() -> dict:
    return {"items": challengers.list_challengers()}


@router.get("/{handle}")
def get_challenger(handle: str) -> dict:
    c = challengers.get_challenger(handle)
    if c is None:
        raise HTTPException(status_code=404, detail="challenger not found")
    return c
