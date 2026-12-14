"""挑战接口：POST /api/challenge 发起一局基线对局。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.challenge import challenge

router = APIRouter(prefix="/api", tags=["challenge"])


class ChallengeRequest(BaseModel):
    baseline: str
    opponent: str = "tier0_random"
    affect_ladder: bool = False
    game_slug: str = "grid-forage"
    # 多人局其余座位（内置档位名）；不给就用 opponent 把桌补齐
    seats: list[str] | None = None


@router.post("/challenge")
def post_challenge(req: ChallengeRequest) -> dict:
    try:
        return challenge(
            req.baseline, req.opponent, req.affect_ladder,
            game_slug=req.game_slug, seats=req.seats,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
