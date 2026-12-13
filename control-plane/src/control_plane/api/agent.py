"""Agent 机器通道路由：/api/agent。

自描述、bot 提交与查询；matches 在 T7-3。owner 本期占位 local。
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services import agent_bot, agent_meta

router = APIRouter(prefix="/api/agent", tags=["agent"])

OWNER = "local"


class SubmitBotRequest(BaseModel):
    game_slug: str = "grid-forage"
    name: str
    source: str
    language: str = "python"
    entrypoint: str = "bot.py"


@router.get("/capabilities")
def get_capabilities() -> dict:
    return agent_meta.capabilities()


@router.post("/bots", status_code=201)
def submit_bot(req: SubmitBotRequest) -> dict:
    try:
        return agent_bot.submit_bot(
            game_slug=req.game_slug, name=req.name, source=req.source,
            language=req.language, entrypoint=req.entrypoint, owner_id=OWNER,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/bots")
def list_bots(game_slug: str | None = None) -> dict:
    return {"items": agent_bot.list_bots(owner_id=OWNER, game_slug=game_slug)}


@router.get("/bots/{bot_id}")
def get_bot(bot_id: str) -> dict:
    bot = agent_bot.get_bot(bot_id, owner_id=OWNER)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    return bot
