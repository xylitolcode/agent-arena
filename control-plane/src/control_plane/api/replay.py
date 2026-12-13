"""回放元数据查询与本体下载：GET /api/replays/{match_id}、/content。"""
from fastapi import APIRouter, HTTPException

from ..services.replay_store import get_replay, get_replay_content

router = APIRouter(prefix="/api", tags=["replay"])


@router.get("/replays/{match_id}")
def replay_meta(match_id: str) -> dict:
    meta = get_replay(match_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="replay not found")
    return meta


@router.get("/replays/{match_id}/content")
def replay_content(match_id: str) -> dict:
    body = get_replay_content(match_id)
    if body is None:
        raise HTTPException(status_code=404, detail="replay not found")
    return body
