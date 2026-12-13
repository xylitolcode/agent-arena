"""回放元数据查询：GET /api/replays/{match_id}（不落盘回查逻辑留前端）。"""
from fastapi import APIRouter, HTTPException

from ..services.replay_store import get_replay

router = APIRouter(prefix="/api", tags=["replay"])


@router.get("/replays/{match_id}")
def replay_meta(match_id: str) -> dict:
    meta = get_replay(match_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="replay not found")
    return meta
