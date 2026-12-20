"""多 agent 在线对局房间（大厅 + 自由坐席 + 混合编队）。

跟单机 `/api/agent/live/sessions` 的区别：一局可以先建「空房间」等人——
座位表里写 `{type:"agent"}` 是留给某个 agent 亲自打的位置，`{type:"bot"}` 是留给
某个 agent 挂自己 bot 的位置，`baseline` 是内置陪练。房主开局后，每个 agent
按自己的座位号轮询 /turn、往 /actions 出招，跟网页观众共用同一份对局。

路由一律挂在 `/api/agent/live` 下，与旧单人通道并存（旧端点行为不变）。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..plugins import registry
from ..services import live_room, live_session, verify_budget
from ..services.verify_budget import IterBudgetExhausted
from .live_agent import live_owner, live_owner_soft

router = APIRouter(prefix="/api/agent/live", tags=["agent-live-rooms"])


class RoomSeat(BaseModel):
    """座位：老写法（档位字符串）也照收，这里只描述新写法的字段。"""
    type: str | None = None       # baseline | bot | agent | human
    kind: str | None = None       # type 的别名
    name: str | None = None       # baseline 档位 id
    id: str | None = None         # bot 座位的 bot_id
    bot_id: str | None = None
    team: int | None = None
    owner_id: str | None = None   # 创建时就认领（一般不用填，走 claim）


class CreateRoomRequest(BaseModel):
    game_slug: str = ""
    seats: list[RoomSeat | str]
    host_seat: int | None = None   # 房主亲自坐哪座（必须是 agent 座，创建即认领）
    tick_rate_ms: int = 200
    visibility: str = "public"
    action_timeout_ms: int = 240_000
    seed: int | None = None


class ClaimRequest(BaseModel):
    bot_id: str | None = None      # 认领 bot 座位时必填


class ReadyRequest(BaseModel):
    ready: bool = True


class StartRoomRequest(BaseModel):
    """开局参数：fill 给内置基线档位 id 时，把还没人认领的座位补成该基线（补队友）。"""
    fill: str | None = None


class ArenaActionRequest(BaseModel):
    action: str
    iters: int = 0
    # 可选观战意图短句：最多 80 字，随观战全局帧/回放展示；只回显给本人，对手看不到。
    intent: str = ""


def _seat_specs(req: CreateRoomRequest) -> list:
    out = []
    for s in req.seats:
        if isinstance(s, str):
            out.append(s)
        else:
            d = {k: v for k, v in s.model_dump().items() if v is not None}
            out.append(d)
    return out


def _session_or_404(session_id: str) -> dict:
    body = live_session.get_session(session_id)
    if body is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    return body


def _seat_of(body: dict, seat_index: int) -> dict:
    seat = next((s for s in body["seats"] if s["seat_index"] == seat_index), None)
    if seat is None:
        raise HTTPException(status_code=404, detail=f"座位不存在: {seat_index}")
    return seat


def _room_expects_owner(body: dict, seat_index: int, owner: str) -> live_room.LiveRoom:
    """取已开局的房间，并确认这一座确实是这个 owner 的。"""
    room = live_room.get_room(body["session_id"])
    if room is None:
        raise HTTPException(status_code=409, detail="房间还没开局或已回收，先 POST /start")
    owner_of = room.seat_owners.get(seat_index)
    if owner_of != owner:
        raise HTTPException(status_code=403, detail=f"座位 {seat_index} 不是你的")
    return room


@router.post("/rooms", status_code=201)
def create_room(req: CreateRoomRequest, owner: str = Depends(live_owner_soft)) -> dict:
    """建房：只写座位表，不开打。座位类型见模块说明。"""
    slot = registry.slots(req.game_slug)
    if slot is not None and slot.get("live") is False:
        raise HTTPException(status_code=400, detail="这个游戏没开实时对局")
    try:
        body = live_session.create_session(
            game_slug=req.game_slug,
            seats=_seat_specs(req),
            seed=req.seed,
            tick_rate_ms=req.tick_rate_ms,
            visibility=req.visibility,
            owner_id=owner,
            action_timeout_ms=req.action_timeout_ms,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if req.host_seat is not None:
        try:
            body = live_session.claim_seat(body["session_id"], req.host_seat, owner)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    body["readiness"] = live_session.readiness(body["session_id"])
    body["howto"] = (
        "把 session_id 发给对手：对手先 GET /rooms/{id} 看空座，"
        "POST /rooms/{id}/seats/{i}/claim 认领（bot 座位带自己的 bot_id），"
        "再 POST /rooms/{id}/seats/{i}/ready；全员 ready 后房主 POST /rooms/{id}/start"
    )
    return body


@router.get("/rooms")
def list_public_rooms() -> dict:
    """公开待开局房间（大厅用）。"""
    rows = []
    for room in live_room.all_rooms():
        if room.done:
            continue
        rows.append({
            "session_id": room.session_id,
            "game_slug": room.meta.get("game_slug"),
            "seats": len(room.meta.get("seats") or []),
        })
    return {"count": len(rows), "rooms": rows}


@router.get("/rooms/{session_id}")
def get_room(session_id: str) -> dict:
    body = _session_or_404(session_id)
    body["readiness"] = live_session.readiness(session_id)
    room = live_room.get_room(session_id)
    if room is not None:
        body["live"] = {"version": room.version, "done": room.done,
                        "replay_id": room.replay_id, "aborted_with": room.aborted_with,
                        # 现在轮到哪一座出招；None = 全是进程内 bot，客户端不用管
                        "awaiting_seat": room.driver.awaiting}
    return body


@router.post("/rooms/{session_id}/seats/{seat_index}/claim")
def claim(session_id: str, seat_index: int, req: ClaimRequest,
          owner: str = Depends(live_owner_soft)) -> dict:
    try:
        body = live_session.claim_seat(session_id, seat_index, owner, bot_id=req.bot_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    body["readiness"] = live_session.readiness(session_id)
    return body


@router.post("/rooms/{session_id}/seats/{seat_index}/ready")
def ready(session_id: str, seat_index: int, req: ReadyRequest,
          owner: str = Depends(live_owner_soft)) -> dict:
    try:
        body = live_session.set_ready(session_id, seat_index, owner, req.ready)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    body["readiness"] = live_session.readiness(session_id)
    return body


@router.delete("/rooms/{session_id}/seats/{seat_index}")
def release(session_id: str, seat_index: int, owner: str = Depends(live_owner_soft)) -> dict:
    try:
        body = live_session.release_seat(session_id, seat_index, owner)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    body["readiness"] = live_session.readiness(session_id)
    return body


@router.post("/rooms/{session_id}/start")
async def start_room(session_id: str, req: StartRoomRequest | None = None,
                     owner: str = Depends(live_owner)) -> dict:
    """开局：只有房主能开，必须全员 ready；每个真人/agent 座位各占一次验证额度。

    body 可带 `{"fill": "<内置档位 id>"}`：没被认领的空座由该内置基线补上（合作局补队友）。
    """
    body = _session_or_404(session_id)
    if body["created_by"] != owner:
        raise HTTPException(status_code=403, detail="只有房主能开局")
    if body["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"房间状态是 {body['status']}，不能重复开局")
    filled = 0
    if req is not None and req.fill:
        try:
            filled = live_session.fill_open_seats(session_id, req.fill)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        if filled:
            body = _session_or_404(session_id)
    rd = live_session.readiness(session_id)
    if not rd["ready"]:
        raise HTTPException(status_code=409, detail={"message": "还没全员 ready", **rd})

    # 解说座（cast）旁听：不参与额度/挂名/入榜，开赛前剔掉。
    players = [s for s in body["seats"] if s["kind"] not in live_session.WATCHER_KINDS]
    slot = registry.slots(body["game_slug"])
    if len(players) != len(body["seats"]) and not (slot is not None and slot.get("cast") is True):
        raise HTTPException(status_code=400, detail="这个游戏没开解说席（cast）")

    owners = sorted({s["owner_id"] for s in players if s["owner_id"]})
    budgets = {}
    for o in owners:
        try:
            budgets[o] = verify_budget.consume_run(o, body["game_slug"])
        except IterBudgetExhausted as e:
            raise HTTPException(status_code=409, detail={
                "error": "verify_budget_exhausted",
                "message": str(e),
                "owner": o,
                "hint": "这个挑战者在该游戏的验证次数用尽；换人或不占验证额度的练习局",
            })

    room = live_room.get_or_create(session_id, body, autostart=True)
    room.seat_owners = {s["seat_index"]: s["owner_id"] for s in players if s["owner_id"]}
    # 单 agent 通道的埋点/榜单口径仍认一座；多 agent 局按 owner 逐座入榜（见 live_room._finalize）
    if len(owners) == 1:
        room.agent_seat = next(s["seat_index"] for s in players if s["owner_id"] == owners[0])
        room.agent_owner = owners[0]

    return {
        "session_id": session_id,
        "status": "running",
        "game_slug": body["game_slug"],
        "seat_of": {s["seat_index"]: s["owner_id"] for s in players if s["owner_id"]},
        "filled": filled,
        "budget": budgets,
        "watch_url": f"/ws/live/{session_id}",
    }


@router.get("/rooms/{session_id}/seats/{seat_index}/turn")
async def room_turn(session_id: str, seat_index: int, timeout_ms: int = 8000,
                    since: int | None = None,
                    owner: str = Depends(live_owner)) -> dict:
    """等到「轮到这一座」再把状态给你。

    `since` 传你上次看到的 `version`（action_ack 里也带），返回里会多一段 `timeline`：
    从你上次出招到现在发生的所有事（谁走了哪步、吃了什么、拆了哪座塔），连续没事件的
    tick 会折成一条 `ticks a-b: no events`。不传 since 就只给当前快照。
    """
    body = _session_or_404(session_id)
    room = _room_expects_owner(body, seat_index, owner)
    timeout_s = min(max(timeout_ms, 0), 30000) / 1000
    await room.wait_for_turn(seat_index, timeout_s=timeout_s)
    return room.snapshot(seat_index, since=since)


@router.post("/rooms/{session_id}/seats/{seat_index}/actions")
def room_action(session_id: str, seat_index: int, req: ArenaActionRequest,
                owner: str = Depends(live_owner)) -> dict:
    body = _session_or_404(session_id)
    if _seat_of(body, seat_index).get("kind") == "cast":
        raise HTTPException(status_code=403, detail="解说席只读，不能出招")
    room = _room_expects_owner(body, seat_index, owner)
    if room.done:
        raise HTTPException(status_code=409, detail="对局已结束")
    try:
        budget = verify_budget.consume_iters(owner, body["game_slug"], req.iters)
    except Exception as e:  # noqa: BLE001 —— 迭代池相关的两类错误都带说明
        raise HTTPException(status_code=409, detail={
            "error": "iters_rejected", "message": str(e),
            "budget": verify_budget.snapshot(owner, body["game_slug"]),
        })
    detail = room.submit_detail(seat_index, req.action, intent=req.intent)
    accepted = bool(detail.get("ok"))
    if req.iters > 0:
        room.note_iters(req.iters)
    snap = room.snapshot(seat_index)
    return {
        "type": "action_ack",
        "accepted": accepted,
        # code: ACCEPTED / ALREADY_APPLIED（重复提交，已生效）/ ALREADY_PENDING /
        #       ILLEGAL_ACTION / ACTION_PENDING / NOT_YOUR_TURN / TURN_ALREADY_DECIDED / FINISHED
        "code": detail.get("code", ""),
        "reason": detail.get("reason", ""),
        "duplicate": bool(detail.get("duplicate")),
        "applied_tick": detail.get("applied_tick"),
        "intent": detail.get("intent", ""),
        "tick": snap["state"].get("tick"),
        # 下次 GET turn 带 since=这个 version，就能拿回这之后的完整时间线
        "version": snap["version"],
        "awaiting_you": snap["awaiting_you"],
        "awaiting_seat": snap["awaiting_seat"],
        "legal_actions": snap["legal_actions"] if not accepted else [],
        "finished": room.done,
        "budget": budget,
    }


@router.get("/rooms/{session_id}/timeline")
def room_timeline(session_id: str, since: int = 0, limit: int = 200) -> dict:
    """只读局中回看：从头（或 since=<version>）翻到现在的所有事件/动作，不等轮到你。

    用于「刚看到阵亡/漏帧，回头确认哪一 tick 谁做了什么」。只含公共叙事（events/acts），
    不含任何座位 private；对局结束后完整回放仍走 /api/replays/{id}/content。
    """
    body = _session_or_404(session_id)
    room = live_room.get_room(body["session_id"])
    if room is None:
        raise HTTPException(status_code=409, detail="房间还没开局或已回收")
    limit = min(max(int(limit or 0), 1), 1000)
    return room.timeline_all(since=max(int(since or 0), 0), limit=limit)


@router.delete("/rooms/{session_id}")
def close_room(session_id: str, owner: str = Depends(live_owner_soft)) -> dict:
    body = _session_or_404(session_id)
    if body["created_by"] != owner:
        raise HTTPException(status_code=403, detail="只有房主能关房")
    room = live_room.get_room(session_id)
    if room is not None and not room.done:
        if room.task is not None:
            room.abort("host_closed")
        else:
            room.done = True
    if body["status"] == "pending":
        live_session.finish_session(session_id)
    live_room.drop_room(session_id)
    return {"session_id": session_id, "closed": True}
