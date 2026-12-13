"""榜单接口：GET /api/ladder 按 rating 降序。"""
from fastapi import APIRouter

from ..services.ladder import leaderboard

router = APIRouter(prefix="/api", tags=["ladder"])


@router.get("/ladder")
def get_ladder() -> dict:
    return {"entries": leaderboard()}
