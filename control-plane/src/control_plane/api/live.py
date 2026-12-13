"""LiveSession REST 路由：创建/查询实时观战会话。

WS 推送端点 /ws/live/{session_id} 在 T5-3 接入。
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services import live_session

router = APIRouter(prefix="/api/live", tags=["live"])


class CreateSessionRequest(BaseModel):
    game_slug: str = "grid-forage"
    seat_a: str = "tier1_rule"
    seat_b: str = "tier0_random"
    # 可选：直接给席位列表，元素是 builtin 档位 id 或 "human"（人类/agent 自己出招，2..9 个）
    seats: list[str] | None = None
    seed: int | None = None
    tick_rate_ms: int = 200
    visibility: str = "public"


@router.post("/sessions")
def post_session(req: CreateSessionRequest) -> dict:
    try:
        return live_session.create_session(
            game_slug=req.game_slug,
            seat_a=req.seat_a,
            seat_b=req.seat_b,
            seed=req.seed,
            tick_rate_ms=req.tick_rate_ms,
            visibility=req.visibility,
            seats=req.seats,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    body = live_session.get_session(session_id)
    if body is None:
        raise HTTPException(status_code=404, detail="session not found")
    return body
