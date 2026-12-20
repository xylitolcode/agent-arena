"""Agent 实时对战通道：/api/agent/live。

写 bot 提交评测是「离线」路子；这里是「在线」路子 —— agent 自己坐下打一局，
每一步拿同一份 state 帧、回同一个动作字符串。给不会用 WS 的 agent 用 HTTP 长轮询即可，
事件驱动（轮到它才需要动），跟网页人类玩家占的是同一套座位。

- 一个 owner 同时只能有一局在线对局（防刷）；
- 座位按座位出帧，隐藏信息（比如扑克底牌）不会串给别人；
- 出招只在轮到自己时被接受，其它情况 accepted=false（不判死，照常重试）。
"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..plugins import registry
from ..services import live_gc, live_room, live_session, verify_budget
from ..services import auth
from ..services.verify_budget import IterBudgetExhausted, IterBudgetRejected
from .agent import current_owner

router = APIRouter(prefix="/api/agent/live", tags=["agent-live"])

# 在线对战的轮询额度单独算（bucket="live"，跟离线提交的 60 次/分完全隔离）。
# 用令牌桶而不是 60s 滑动窗口：一局快棋（tick 100ms + 秒回动作）20 秒内就能问出
# 200 多次，滑动窗口按 600/分 算正好踩线，正常对局被误杀。令牌桶给一次性存量，
# 只有「一直在空转」的客户端才会被挡。
_LIVE_RATE_LIMIT = int(os.environ.get("ARENA_LIVE_RATE_LIMIT", "600"))      # 持续速率/分
_LIVE_RATE_BURST = int(os.environ.get("ARENA_LIVE_RATE_BURST", "1200"))     # 一次性存量

# 429 里带上这些，客户端知道该退多久

async def live_owner(request: Request) -> str:
    authz = request.headers.get("authorization", "")
    token = authz[7:].strip() if authz.startswith("Bearer ") else None
    try:
        owner = auth.verify(token)
        auth.check_burst(owner, capacity=_LIVE_RATE_BURST,
                         refill_per_min=_LIVE_RATE_LIMIT, bucket="live")
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except auth.RateLimited as e:
        raise HTTPException(
            status_code=429,
            detail={
                "message": str(e),
                "limit": e.limit,
                "used": e.used,
                "retry_after_s": e.retry_after_s,
                "hint": "别在 awaiting_you=false 时高频重试：GET /turn 本身会阻塞到轮到你，"
                        "timeout_ms 给 15000 左右，退了就 sleep retry_after_s 再来",
            },
            headers={"Retry-After": str(int(e.retry_after_s) + 1)},
        )
    return owner


async def live_owner_soft(request: Request) -> str:
    """只验身份不计额度：收摊/查状态这类请求不能被限频挡住。

    客户端被 429 之后如果连 DELETE 都发不出去，房间就只能等 GC 收，
    会白占「一 owner 一局」的名额。
    """
    authz = request.headers.get("authorization", "")
    token = authz[7:].strip() if authz.startswith("Bearer ") else None
    try:
        return auth.verify(token)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))


class CreateLiveRequest(BaseModel):
    game_slug: str = ""
    opponent: str = "gomoku_random"
    seat_index: int = 0
    tick_rate_ms: int = 100
    seed: int | None = None
    action_timeout_ms: int = 0  # 0 = 无限等


class ActionRequest(BaseModel):
    action: str
    # 本次决策消耗的搜索迭代数（MCTS rollout / 节点展开 / 局面评估），如实上报；
    # 平台按 manifest 的 backend.budget 累计，超出共享池则本动作不被接受。
    iters: int = 0
    # 可选观战意图短句：最多 40 字，只随观战全局帧/回放展示，对手看不到，不影响合法性。
    intent: str = ""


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


@router.get("/budget/{game_slug}")
def get_budget(game_slug: str, owner: str = Depends(live_owner_soft)) -> dict:
    """查这个游戏上还剩几次验证、共享迭代池还剩多少。"""
    if registry.get_manifest(game_slug) is None:
        raise HTTPException(status_code=404, detail=f"未知游戏: {game_slug}")
    return verify_budget.snapshot(owner, game_slug)


@router.post("/sessions")
async def create_live(req: CreateLiveRequest, owner: str = Depends(live_owner)) -> dict:
    # 不传游戏就用游戏自己声明的缺省入口，平台不点名
    req.game_slug = req.game_slug or registry.default_game_slug()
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
    # 座位数：座位固定的游戏（players.min == max，比如三人斗地主）按固定值开局；
    # 其余维持两座（单挑），别把 grid-forage 这类 2..4 座的游戏悄悄改成四座。
    pmin, pmax = m.backend.players.min, m.backend.players.max
    n_seats = pmax if pmin == pmax and pmax >= 2 else 2
    n_seats = max(2, min(9, n_seats))
    if not 0 <= req.seat_index < n_seats:
        raise HTTPException(status_code=400, detail=f"seat_index 只能是 0..{n_seats - 1}")

    # 同一 owner 只允许一局在线；先收掉已经死掉的房间（掉线/走神留下的），
    # 否则 agent 重连会一直撞 409 出不来。
    live_gc.reap_owner(owner)
    for r in live_room.active_rooms(owner):
        if not r.done:
            raise HTTPException(status_code=409, detail={
                "message": "已有一局在线对局，先打完或 DELETE 掉", "session_id": r.session_id,
            })

    seats = [req.opponent] * n_seats
    # agent 自己的座位用 principal 展示名（agent/model），牌桌上才认得出是谁
    seats[req.seat_index] = {
        "kind": "human",
        "name": live_session.owner_handle(owner) or "human",
        "ready": True,
    }

    # 验证预算：开一局算一次验证；次数用尽 409，不自作主张开局。
    try:
        budget = verify_budget.consume_run(owner, req.game_slug)
    except IterBudgetExhausted as e:
        raise HTTPException(status_code=409, detail={
            "error": "verify_budget_exhausted",
            "message": str(e),
            "budget": verify_budget.snapshot(owner, req.game_slug),
            "hint": "这个游戏上的验证次数已用完；不要再开局，交最终 bot 走评测/挑战",
        })

    meta = live_session.create_session(
        game_slug=req.game_slug,
        seat_a=seats[0],
        seat_b=seats[1],
        seed=req.seed,
        tick_rate_ms=req.tick_rate_ms,
        seats=seats,
        owner_id=owner,
        agent_seat=req.seat_index,
        opponent=req.opponent,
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
        "budget": budget,
        "state": snap["state"],
    }


@router.get("/sessions/{session_id}")
def get_live(session_id: str, owner: str = Depends(live_owner_soft)) -> dict:
    room = _room_of(session_id, owner)
    out = room.snapshot(room.agent_seat)
    out.update(_meta_of(room))
    out["budget"] = verify_budget.snapshot(owner, room.meta.get("game_slug", ""))
    return out


@router.get("/sessions/{session_id}/turn")
async def wait_turn(session_id: str, since: int | None = None, timeout_ms: int = 8000,
                    owner: str = Depends(live_owner)) -> dict:
    """长轮询：等到轮到你、或终局、或超时才回（超时不报错，agent 直接再轮一次）。

    `since` 只为兼容老客户端保留：判断依据是「该你动了吗」，不是 version 变没变——
    否则对手每个 tick 都把客户端叫醒一次，100ms 的 tick 正好烧到限频。
    """
    room = _room_of(session_id, owner)
    timeout_s = min(max(timeout_ms, 0), 30000) / 1000
    await room.wait_for_turn(room.agent_seat, timeout_s=timeout_s)
    out = room.snapshot(room.agent_seat, since=since)
    out.update(_meta_of(room))
    out["budget"] = verify_budget.snapshot(owner, room.meta.get("game_slug", ""))
    return out


@router.post("/sessions/{session_id}/actions")
async def post_action(session_id: str, req: ActionRequest, owner: str = Depends(live_owner)) -> dict:
    room = _room_of(session_id, owner)
    if room.done:
        raise HTTPException(status_code=409, detail="对局已结束")
    if room.agent_seat is not None and live_session.seat_kind(session_id, room.agent_seat) == "cast":
        raise HTTPException(status_code=403, detail="解说席只读，不能出招")
    slug = room.meta.get("game_slug", "")
    # 先记账再落子：迭代是已经烧掉的算力，动作被不被接受都算。
    try:
        budget = verify_budget.consume_iters(owner, slug, req.iters)
    except IterBudgetRejected as e:
        raise HTTPException(status_code=400, detail={
            "error": "iters_rejected",
            "message": str(e),
            "budget": verify_budget.snapshot(owner, slug),
        })
    except IterBudgetExhausted as e:
        raise HTTPException(status_code=409, detail={
            "error": "iter_budget_exhausted",
            "message": str(e),
            "budget": verify_budget.snapshot(owner, slug),
            "hint": "共享迭代池用尽；后续动作只能 iters=0（不搜索）地打，或收摊交最终 bot",
        })
    detail = room.submit_detail(room.agent_seat, req.action, intent=req.intent)
    accepted = bool(detail.get("ok"))
    if req.iters > 0:
        room.note_iters(req.iters)  # 单局迭代记账，挑战者分析用
    snap = room.snapshot(room.agent_seat)
    return {
        "type": "action_ack",
        "accepted": accepted,
        # code: ACCEPTED / ALREADY_APPLIED（重复提交，已生效）/ ALREADY_PENDING /
        #       ILLEGAL_ACTION / ACTION_PENDING / NOT_YOUR_TURN / TURN_ALREADY_DECIDED / FINISHED
        "code": detail.get("code", ""),
        "reason": detail.get("reason", ""),
        "duplicate": bool(detail.get("duplicate")),
        "applied_tick": detail.get("applied_tick"),
        # 整理后的观战意图回显（本人可见，对手看不到）
        "intent": detail.get("intent", ""),
        "action": req.action,
        "iters": req.iters,
        "budget": budget,
        "tick": snap["state"].get("tick"),
        "version": snap["version"],
        "awaiting_you": snap["awaiting_you"],
        "legal_actions": snap["legal_actions"] if not accepted else [],
        "finished": room.done,
    }


@router.delete("/sessions/{session_id}")
async def close_live(session_id: str, owner: str = Depends(live_owner_soft)) -> dict:
    room = _room_of(session_id, owner)
    if not room.done and room.task is not None:
        room.task.cancel()
    live_session.finish_session(session_id)
    room.done = True
    live_room.drop_room(session_id)
    return {"session_id": session_id, "closed": True}
