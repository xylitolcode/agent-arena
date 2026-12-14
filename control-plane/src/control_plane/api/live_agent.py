"""Agent 实时对战通道：/api/agent/live。

写 bot 提交评测是「离线」路子；这里是「在线」路子 —— agent 自己坐下打一局，
每一步拿同一份 state 帧、回同一个动作字符串。给不会用 WS 的 agent 用 HTTP 长轮询即可，
事件驱动（轮到它才需要动），跟网页人类玩家占的是同一套座位。

- 一个 owner 同时只能有一局在线对局（防刷）；
- 座位按座位出帧，隐藏信息（比如扑克底牌）不会串给别人；
- 出招只在轮到自己时被接受，其它情况 accepted=false（不判死，照常重试）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..plugins import registry
from ..services import live_gc, live_room, live_session
from ..services import auth
from .agent import current_owner

router = APIRouter(prefix="/api/agent/live", tags=["agent-live"])

# 在线对战的轮询额度单独算：一步一问的量级是「每秒一两次」，60/分不够用
_LIVE_RATE_LIMIT = 600


async def live_owner(request: Request) -> str:
    authz = request.headers.get("authorization", "")
    token = authz[7:].strip() if authz.startswith("Bearer ") else None
    try:
        owner = auth.verify(token)
        auth.check_rate(owner, limit=_LIVE_RATE_LIMIT, bucket="live")
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except auth.RateLimited as e:
        raise HTTPException(status_code=429, detail=str(e))
    return owner


class CreateLiveRequest(BaseModel):
    game_slug: str = "gomoku"
    opponent: str = "gomoku_random"
    seat_index: int = 0
    tick_rate_ms: int = 100
    seed: int | None = None
    action_timeout_ms: int = 0  # 0 = 无限等


class ActionRequest(BaseModel):
    action: str


def _agent_live_games() -> list[str]:
    """当前开放 agent 在线对战的游戏（manifest backend.agent_live=true）。"""
    return [
        g["slug"] for g in registry.list_games()
        if (m := registry.get_manifest(g["slug"])) is not None and m.backend.agent_live
    ]


def _room_of(session_id: str, owner: str) -> live_room.LiveRoom:
    room = live_room.get_room(session_id)
    if room is None:
        raise HTTPException(status_code=404, detail="对局不存在或已回收")
    if room.agent_owner != owner:
        raise HTTPException(status_code=403, detail="这不是你的对局")
    return room


def _meta_of(room: live_room.LiveRoom) -> dict:
    return {
        "session_id": room.session_id,
        "game_slug": room.meta.get("game_slug"),
        "seat": room.agent_seat,
        "opponent": next((s["bot_name"] for s in room.meta["seats"] if s["seat_index"] != room.agent_seat), None),
        "tick_rate_ms": room.meta.get("tick_rate_ms"),
        "tick": room.driver.state_frame(room.agent_seat).get("tick"),
        "finished": room.done,
        "replay_url": f"/api/replays/{room.session_id}/content" if room.done else None,
    }


@router.post("/sessions")
async def create_live(req: CreateLiveRequest, owner: str = Depends(live_owner)) -> dict:
    m = registry.get_manifest(req.game_slug)
    if m is None:
        raise HTTPException(status_code=400, detail=f"未知游戏: {req.game_slug}")
    if getattr(m, "protocol", "interactive") != "interactive":
        raise HTTPException(status_code=400, detail="这个游戏是提交评测型，没有在线对战通道")
    if not m.backend.agent_live:
        raise HTTPException(status_code=400, detail={
            "message": "该游戏未开放 agent 在线对战",
            "game_slug": req.game_slug,
            "why": "交互轮数太多，按游戏单独开放；改 games/<slug>/manifest.json 的 backend.agent_live 来开",
            "live_games": [s for s in _agent_live_games()],
        })
    if req.seat_index not in (0, 1):
        raise HTTPException(status_code=400, detail="seat_index 只能是 0 或 1")

    # 同一 owner 只允许一局在线；先收掉已经死掉的房间（掉线/走神留下的），
    # 否则 agent 重连会一直撞 409 出不来。
    live_gc.reap_owner(owner)
    for r in live_room.active_rooms(owner):
        if not r.done:
            raise HTTPException(status_code=409, detail={
                "message": "已有一局在线对局，先打完或 DELETE 掉", "session_id": r.session_id,
            })

    seats = [req.opponent, req.opponent]
    seats[req.seat_index] = "human"
    meta = live_session.create_session(
        game_slug=req.game_slug,
        seat_a=seats[0],
        seat_b=seats[1],
        seed=req.seed,
        tick_rate_ms=req.tick_rate_ms,
        seats=seats,
    )
    if req.action_timeout_ms:
        meta["action_timeout_ms"] = req.action_timeout_ms  # 同一份 dict 交给 room，超时兜底生效
    room = live_room.get_or_create(meta["session_id"], meta, autostart=True)
    room.agent_seat = req.seat_index
    room.agent_owner = owner

    snap = room.snapshot(req.seat_index)
    return {
        "session_id": room.session_id,
        "game_slug": req.game_slug,
        "seat": req.seat_index,
        "opponent": req.opponent,
        "tick_rate_ms": req.tick_rate_ms,
        "howto": "轮询 GET /turn 直到 awaiting_you=true，然后 POST /actions；终局看 finished/end",
        "state": snap["state"],
    }


@router.get("/sessions/{session_id}")
def get_live(session_id: str, owner: str = Depends(live_owner)) -> dict:
    room = _room_of(session_id, owner)
    out = room.snapshot(room.agent_seat)
    out.update(_meta_of(room))
    return out


@router.get("/sessions/{session_id}/turn")
async def wait_turn(session_id: str, since: int | None = None, timeout_ms: int = 8000,
                    owner: str = Depends(live_owner)) -> dict:
    """长轮询：有变化就回；超时就回当前快照（不报错，agent 直接再轮一次）。"""
    room = _room_of(session_id, owner)
    if not room.done and since is not None:
        await room.wait_change(int(since), timeout_s=min(max(timeout_ms, 0), 30000) / 1000)
    if not room.done and since is None:
        # 第一次调：给对局一点起跑时间，免得永远拿到空盘
        await room.wait_change(room.version - 1 if room.version else 0, timeout_s=0.2)
    out = room.snapshot(room.agent_seat)
    out.update(_meta_of(room))
    return out


@router.post("/sessions/{session_id}/actions")
async def post_action(session_id: str, req: ActionRequest, owner: str = Depends(live_owner)) -> dict:
    room = _room_of(session_id, owner)
    if room.done:
        raise HTTPException(status_code=409, detail="对局已结束")
    accepted = room.submit(room.agent_seat, req.action)
    snap = room.snapshot(room.agent_seat)
    return {
        "type": "action_ack",
        "accepted": accepted,
        "action": req.action,
        "tick": snap["state"].get("tick"),
        "awaiting_you": snap["awaiting_you"],
        "legal_actions": snap["legal_actions"] if not accepted else [],
        "finished": room.done,
    }


@router.delete("/sessions/{session_id}")
async def close_live(session_id: str, owner: str = Depends(live_owner)) -> dict:
    room = _room_of(session_id, owner)
    if not room.done and room.task is not None:
        room.task.cancel()
    live_session.finish_session(session_id)
    room.done = True
    live_room.drop_room(session_id)
    return {"session_id": session_id, "closed": True}
