"""Agent 机器通道路由：/api/agent。

自描述、bot 提交与查询；matches 在 T7-3。owner 本期占位 local。
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services import agent_bot, agent_meta, agent_match, agent_budget
from ..services.agent_budget import BudgetExhausted
from ..services.replay_store import get_replay_content
from ..services.ladder import leaderboard

router = APIRouter(prefix="/api/agent", tags=["agent"])

OWNER = "local"


class SeatSpec(BaseModel):
    type: str  # baseline | bot
    id: str


class SubmitBotRequest(BaseModel):
    game_slug: str = "grid-forage"
    name: str
    source: str
    language: str = "python"
    entrypoint: str = "bot.py"


class CreateMatchRequest(BaseModel):
    game_slug: str = "grid-forage"
    seat_a: SeatSpec
    seat_b: SeatSpec
    seed: int | None = None
    affect_ladder: bool = False


class DuelRequest(BaseModel):
    game_slug: str = "grid-forage"
    bot_a: str
    bot_b: str
    rounds: int = 2
    seed: int | None = None
    affect_ladder: bool = False


class SessionRequest(BaseModel):
    time_budget_s: int = 1800
    trial_budget: int = 10


@router.get("/capabilities")
def get_capabilities() -> dict:
    return agent_meta.capabilities()


@router.post("/session", status_code=201)
def start_session(req: SessionRequest) -> dict:
    try:
        return agent_budget.start_session(
            owner_id=OWNER, time_budget_s=req.time_budget_s,
            trial_budget=req.trial_budget,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/session")
def get_session() -> dict:
    s = agent_budget.get_session(OWNER)
    return s or {"status": "open", "remaining_s": None, "trials_left": None}


@router.post("/bots", status_code=201)
def submit_bot(req: SubmitBotRequest) -> dict:
    try:
        return agent_bot.submit_bot(
            game_slug=req.game_slug, name=req.name, source=req.source,
            language=req.language, entrypoint=req.entrypoint, owner_id=OWNER,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/bots")
def list_bots(game_slug: str | None = None) -> dict:
    return {"items": agent_bot.list_bots(owner_id=OWNER, game_slug=game_slug)}


@router.get("/bots/{bot_id}")
def get_bot(bot_id: str) -> dict:
    bot = agent_bot.get_bot(bot_id, owner_id=OWNER)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    return bot


@router.post("/matches", status_code=201)
def create_match(req: CreateMatchRequest) -> dict:
    try:
        return agent_match.create_match(
            seat_a=req.seat_a.model_dump(),
            seat_b=req.seat_b.model_dump(),
            game_slug=req.game_slug,
            seed=req.seed,
            affect_ladder=req.affect_ladder,
            owner_id=OWNER,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except LookupError as e:
        msg = str(e)
        code = 409 if "未构建" in msg else 404
        raise HTTPException(status_code=code, detail=msg)


@router.post("/duel", status_code=201)
def post_duel(req: DuelRequest) -> dict:
    try:
        return agent_match.duel(
            bot_a=req.bot_a, bot_b=req.bot_b, rounds=req.rounds,
            game_slug=req.game_slug, seed=req.seed,
            affect_ladder=req.affect_ladder, owner_id=OWNER,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except LookupError as e:
        msg = str(e)
        code = 409 if "未构建" in msg else 404
        raise HTTPException(status_code=code, detail=msg)


@router.get("/matches")
def list_matches(status: str | None = None) -> dict:
    return {"items": agent_match.list_matches(owner_id=OWNER, status=status)}


@router.get("/matches/{match_id}")
def get_match(match_id: str) -> dict:
    m = agent_match.get_match(match_id, owner_id=OWNER)
    if m is None:
        raise HTTPException(status_code=404, detail="match not found")
    return m


@router.get("/matches/{match_id}/replay")
def get_match_replay(match_id: str) -> dict:
    if agent_match.get_match(match_id, owner_id=OWNER) is None:
        raise HTTPException(status_code=404, detail="match not found")
    body = get_replay_content(match_id)
    if body is None:
        raise HTTPException(status_code=404, detail="replay not found")
    return body


@router.get("/ladder")
def agent_ladder(game_slug: str | None = None) -> dict:
    return {"entries": leaderboard()}

