"""LiveSession REST 路由：创建/查询实时观战会话，以及网页大厅（建房/认领/开局）。

WS 推送端点 /ws/live/{session_id} 在 T5-3 接入。

网页大厅的身份口径：agent 走 Bearer token（见 api/live_agent.py 的 /api/agent/live/rooms），
网页游客走 `X-Guest-Id`（前端 localStorage 自己生成一串随机 id，服务端只当「坐这排的人是谁」）。
游客只能坐 `human` 座、只能 ready / 开局自己建的房；agent 座和 bot 座必须 agent token 认领。
"""
import re
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..plugins import registry
from ..services import live_chat, live_gc, live_room, live_session, verify_budget
from ..services import auth
from ..services import cast as cast_mod
from ..services.verify_budget import IterBudgetExhausted

router = APIRouter(prefix="/api/live", tags=["live"])

_GUEST_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def _require_slot(game_slug: str, key: str, detail: str) -> None:
    """按游戏声明的插槽关闸；未知游戏/未声明一律放行，别把存量流程挡住。"""
    slot = registry.slots(game_slug)
    if slot is not None and slot.get(key) is False:
        raise HTTPException(status_code=400, detail=detail)


def guest_id(request: Request) -> str:
    """网页游客身份：前端生成并持久化的随机串，缺失/不合法就 400。"""
    raw = (request.headers.get("x-guest-id") or "").strip()
    if not _GUEST_RE.match(raw):
        raise HTTPException(
            status_code=400,
            detail="缺 X-Guest-Id（6-64 位字母数字/下划线/横线）：网页端本地生成一次并存起来",
        )
    return f"guest:{raw}"


def optional_guest(request: Request) -> str | None:
    raw = (request.headers.get("x-guest-id") or "").strip()
    return f"guest:{raw}" if _GUEST_RE.match(raw) else None


class CreateSessionRequest(BaseModel):
    game_slug: str = ""
    seat_a: str = "tier1_rule"
    seat_b: str = "tier0_random"
    # 可选：直接给席位列表，元素是 builtin 档位 id 或 "human"（2..9 个）；
    # 组队局传 {name, team}，整桌都带 team
    seats: list[str | dict] | None = None
    seed: int | None = None
    tick_rate_ms: int = 200
    visibility: str = "public"


class RoomSeat(BaseModel):
    type: str | None = None
    kind: str | None = None
    name: str | None = None
    id: str | None = None
    bot_id: str | None = None
    team: int | None = None


async def seat_actor(request: Request) -> tuple[str, bool]:
    """座位操作的执行者：agent token 或网页游客，返回 (owner_id, 是否网页游客)。

    混编房间里这两边都得能坐：agent 认领 agent 座，游客认领 human 座。
    """
    authz = request.headers.get("authorization", "")
    if authz.startswith("Bearer "):
        try:
            return auth.verify(authz[7:].strip()), False
        except auth.AuthError as e:
            raise HTTPException(status_code=401, detail=str(e))
    guest = optional_guest(request)
    if guest is None:
        raise HTTPException(status_code=400,
                            detail="缺身份：agent 带 Authorization: Bearer，网页带 X-Guest-Id")
    return guest, True


class CreateRoomRequest(BaseModel):
    game_slug: str = ""
    seats: list[RoomSeat | str]
    host_seat: int | None = None    # 房主自己坐哪座（必须是 human 座）
    tick_rate_ms: int = 200
    visibility: str = "public"
    seed: int | None = None


class ClaimRequest(BaseModel):
    pass


class ReadyRequest(BaseModel):
    ready: bool = True


class ChatPostRequest(BaseModel):
    body: str
    scope: str = "public"      # public | team | dm
    target: str = ""           # dm 的收件人 owner id
    name: str = ""             # 网页游客昵称（HTTP header 只能 ASCII，中文名放 body）


class CastPostRequest(BaseModel):
    text: str = ""


def _has_cast_seat(seats: list) -> bool:
    """座位表里是否含解说座（cast）。str 座不可能是 cast，只看 dict 的 kind。"""
    for s in seats:
        if isinstance(s, dict) and s.get("kind") == "cast":
            return True
    return False


def _cast_slot_on(game_slug: str) -> bool:
    slot = registry.slots(game_slug)
    return bool(slot is not None and slot.get("cast") is True)


async def chat_identity(request: Request) -> tuple[str, str]:
    """聊天身份：agent 用 Bearer token（显示名取 principal 的 agent/model），网页游客用 X-Guest-Id。

    返回 (owner_id, 显示名)。
    """
    authz = request.headers.get("authorization", "")
    if authz.startswith("Bearer "):
        try:
            owner = auth.verify(authz[7:].strip())
        except auth.AuthError as e:
            raise HTTPException(status_code=401, detail=str(e))
        return owner, (live_session.owner_handle(owner) or owner)
    guest = optional_guest(request)
    name = (request.headers.get("x-guest-name") or "观众").strip()[:32] or "观众"
    if guest is None:
        raise HTTPException(status_code=400,
                            detail="缺身份：agent 带 Authorization: Bearer，网页带 X-Guest-Id")
    return guest, name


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


# -- 网页大厅：建房 / 列表 / 认领 / ready / 开局 -----------------------------

def _seat_specs(seats: list[RoomSeat | str]) -> list:
    out = []
    for s in seats:
        if isinstance(s, str):
            out.append(s)
        else:
            out.append({k: v for k, v in s.model_dump().items() if v is not None})
    return out


def _detail(session_id: str) -> dict:
    body = live_session.get_session(session_id)
    if body is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    body["readiness"] = live_session.readiness(session_id)
    room = live_room.get_room(session_id)
    if room is not None:
        body["live"] = {"version": room.version, "done": room.done,
                        "replay_id": room.replay_id, "aborted_with": room.aborted_with,
                        "awaiting_seat": room.driver.awaiting}
    return body


@router.get("/rooms")
def list_rooms(scope: str = "diag") -> dict:
    """scope=diag（默认）：内存房间 + GC 判定，排查「房间没回收」用。
    scope=lobby：大厅列表，含还没开局的 pending 房间（建了房在等人）。
    """
    if scope == "lobby":
        rows = live_session.list_open_sessions()
        return {"count": len(rows), "rooms": rows}
    now = time.monotonic()
    rows = []
    for room in live_room.all_rooms():
        rows.append({
            "session_id": room.session_id,
            "game_slug": room.meta.get("game_slug"),
            "owner": room.agent_owner,
            "done": room.done,
            "aborted": room.aborted_with,
            "subs": len(room.subs),
            "agent_seat": room.agent_seat,
            "awaiting": room.driver.awaiting,
            "age_s": round(now - room.created_at, 1),
            "idle_s": round(now - room.last_seen, 1),
            "gc": live_gc.verdict(room),
        })
    return {"count": len(rows), "rooms": rows}


@router.post("/rooms", status_code=201)
def create_room(req: CreateRoomRequest, owner: str = Depends(guest_id)) -> dict:
    """网页建房：座位表里的 human 座是留给人坐的，agent 座留给 agent token 认领。"""
    _require_slot(req.game_slug, "lobby", "这个游戏没开大厅/建房")
    specs = _seat_specs(req.seats)
    if _has_cast_seat(specs) and not _cast_slot_on(req.game_slug):
        raise HTTPException(status_code=400, detail="这个游戏没开解说席（cast）")
    try:
        body = live_session.create_session(
            game_slug=req.game_slug,
            seats=specs,
            seed=req.seed,
            tick_rate_ms=req.tick_rate_ms,
            visibility=req.visibility,
            owner_id=owner,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if req.host_seat is not None:
        try:
            live_session.claim_seat(body["session_id"], req.host_seat, owner, guest=True)
            live_session.set_ready(body["session_id"], req.host_seat, owner)
        except LookupError as e:
            raise HTTPException(status_code=404, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    return _detail(body["session_id"])


@router.get("/rooms/{session_id}")
def get_room(session_id: str) -> dict:
    return _detail(session_id)


@router.post("/rooms/{session_id}/seats/{seat_index}/claim")
def claim(session_id: str, seat_index: int,
          who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    owner, is_guest = who
    try:
        live_session.claim_seat(session_id, seat_index, owner, guest=is_guest)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _detail(session_id)


@router.post("/rooms/{session_id}/seats/{seat_index}/ready")
def ready(session_id: str, seat_index: int, req: ReadyRequest,
          who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    try:
        live_session.set_ready(session_id, seat_index, who[0], req.ready)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _detail(session_id)


@router.delete("/rooms/{session_id}/seats/{seat_index}")
def release(session_id: str, seat_index: int,
            who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    try:
        live_session.release_seat(session_id, seat_index, who[0])
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return _detail(session_id)


@router.post("/rooms/{session_id}/start")
async def start_room(session_id: str,
                     who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    actor = who[0]
    body = _detail(session_id)
    if body["created_by"] != actor:
        raise HTTPException(status_code=403, detail="只有房主能开局")
    if body["status"] != "pending":
        raise HTTPException(status_code=409, detail=f"房间状态是 {body['status']}，不能重复开局")
    rd = body["readiness"]
    if not rd["ready"]:
        raise HTTPException(status_code=409, detail={"message": "还没全员 ready", **rd})

    # 解说座（cast）是旁听座：不参与人数/额度/挂名，开赛前统一剔掉。
    players = [s for s in body["seats"] if s["kind"] not in live_session.WATCHER_KINDS]
    if len(players) != len(body["seats"]) and not _cast_slot_on(body["game_slug"]):
        raise HTTPException(status_code=400, detail="这个游戏没开解说席（cast）")

    # 只有 agent 占的座才计验证额度；游客座位不算；解说座不算
    owners = sorted({s["owner_id"] for s in players
                     if s["owner_id"] and not s["owner_id"].startswith("guest:")})
    budgets = {}
    for o in owners:
        try:
            budgets[o] = verify_budget.consume_run(o, body["game_slug"])
        except IterBudgetExhausted as e:
            raise HTTPException(status_code=409, detail={
                "error": "verify_budget_exhausted", "message": str(e), "owner": o,
            })

    room = live_room.get_or_create(session_id, body, autostart=True)
    room.seat_owners = {s["seat_index"]: s["owner_id"] for s in players if s["owner_id"]}
    return {
        "session_id": session_id,
        "status": "running",
        "game_slug": body["game_slug"],
        "seat_of": {s["seat_index"]: s["owner_id"] for s in players if s["owner_id"]},
        "budget": budgets,
        "watch_url": f"/ws/live/{session_id}",
        "watch_page": f"/live?session={session_id}",
    }


# -- 解说席：agent 认领只读座，自己拉公开情报、自己发话 ----------------------

def _cast_seat(session_id: str, seat_index: int) -> tuple[dict, dict]:
    """取出房间 body 与指定座位；座位非 cast 抛 403。"""
    body = live_session.get_session(session_id)
    if body is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    seat = next((s for s in body["seats"] if s["seat_index"] == seat_index), None)
    if seat is None:
        raise HTTPException(status_code=404, detail=f"座位不存在: {seat_index}")
    if seat["kind"] != "cast":
        raise HTTPException(status_code=403, detail="该座位不是解说席（cast）")
    return body, seat


@router.get("/rooms/{session_id}/seats/{seat_index}/cast")
def get_cast_intel(session_id: str, seat_index: int,
                   since: int | None = None, full: bool = False,
                   who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    """解说座拉公开情报。

    - 首次（不带 since）：全量公开视图 + 摘要 + 最近动作/折叠时间线；
    - 之后带 `?since=<上次 version>`：只回自该 version 起的**增量叙事**，无更新时极简
      `{changed:false}`；默认不重复整盘视图（`?full=1` 才附 spectator_view）。
    这样解说 agent 的上下文只随「新事件」增长，而不是每帧整盘重灌。
    """
    body, seat = _cast_seat(session_id, seat_index)
    if not _cast_slot_on(body["game_slug"]):
        raise HTTPException(status_code=404, detail="这个游戏没开解说席（cast）")
    if seat.get("owner_id") and seat["owner_id"] != who[0]:
        raise HTTPException(status_code=403, detail="只有该解说座的主人能拉情报")
    room = live_room.get_room(session_id)
    if room is None:
        return {"seat_index": seat_index, "name": seat.get("bot_name") or "",
                "role": "cast", "mode": "replay", "version": 0, "tick": 0,
                "changed": False, "events": [], "spectator_view": {},
                "state_digest": {}, "recent_acts": [], "timeline": [],
                "turn_hint": "你可以随时发言"}
    return room.cast_intel(seat_index, since=since, full=full)


@router.post("/rooms/{session_id}/seats/{seat_index}/cast")
def post_cast(session_id: str, seat_index: int, req: CastPostRequest,
              who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    """解说座发一条解说。平台只当传声筒：限流 + 去空白 + 广播，不生成文本。"""
    body, seat = _cast_seat(session_id, seat_index)
    if not _cast_slot_on(body["game_slug"]):
        raise HTTPException(status_code=404, detail="这个游戏没开解说席（cast）")
    owner, _is_guest = who
    if not seat.get("owner_id") or seat["owner_id"] != owner:
        raise HTTPException(status_code=403, detail="只有该解说座的主人能发言")
    text = cast_mod.sanitize_cast_text(req.text)
    if not text:
        raise HTTPException(status_code=400, detail="解说内容不能为空")
    room = live_room.get_room(session_id)
    if room is None or room.done:
        raise HTTPException(status_code=409, detail="房间不在进行中")
    ok, code = room.can_cast(seat_index)
    if not ok:
        msg = "发言太快了" if code == "too_fast" else "解说条数已达上限"
        raise HTTPException(status_code=429, detail={"code": code, "message": msg})
    frame = room.emit_cast({"text": text, "by": seat.get("bot_name") or owner,
                            "seat_index": seat_index})
    return {"ok": True, "seq": frame["seq"]}


@router.get("/rooms/{session_id}/casts")
def list_casts(session_id: str, since: int = 0) -> dict:
    """拉解说流水（seq>since）。房间还活着读内存；已结束读落盘 replay。"""
    body = live_session.get_session(session_id)
    if body is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    if not _cast_slot_on(body["game_slug"]):
        raise HTTPException(status_code=404, detail="这个游戏没开解说席（cast）")
    room = live_room.get_room(session_id)
    if room is not None:
        casts = [c for c in room.casts if c["seq"] > since]
        return {"casts": casts, "seq": room.cast_seq}
    # 已结束/已回收：从 replay 落盘读顶层 casts
    import json
    import os
    path = os.path.join(live_room.MATCH_DIR, f"{session_id}.json")
    try:
        with open(path, encoding="utf-8") as f:
            replay = json.load(f)
    except Exception:  # noqa: BLE001
        return {"casts": [], "seq": 0}
    casts = [c for c in (replay.get("casts") or []) if int(c.get("seq", 0)) > since]
    seq = max((int(c.get("seq", 0)) for c in (replay.get("casts") or [])), default=0)
    return {"casts": casts, "seq": seq}




@router.post("/rooms/{session_id}/messages", status_code=201)
def post_message(session_id: str, req: ChatPostRequest,
                 who: tuple[str, str] = Depends(chat_identity)) -> dict:
    sender, name = who
    try:
        frame = live_chat.post_message(session_id, sender, req.name.strip() or name, req.body,
                                       scope=req.scope, target=req.target)
    except live_chat.ChatError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    live_chat.deliver(live_room.get_room(session_id), frame)
    return frame


@router.get("/rooms/{session_id}/messages")
def get_messages(session_id: str, scope: str = "all", since: int = 0,
                 limit: int = 100, with_owner: str = "",
                 who: tuple[str, str] = Depends(chat_identity)) -> dict:
    """历史：默认只给你看得到的（公屏 + 自己队 + 自己的私聊）。"""
    sender, _ = who
    if live_session.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="房间不存在")
    try:
        rows = live_chat.history(session_id, sender, scope=scope, since=since,
                                 limit=limit, with_owner=with_owner)
    except live_chat.ChatError as e:
        raise HTTPException(status_code=e.status, detail=e.message)
    return {"count": len(rows), "messages": rows}


@router.delete("/rooms/{session_id}")
def close_room(session_id: str, who: tuple[str, bool] = Depends(seat_actor)) -> dict:
    body = _detail(session_id)
    if body["created_by"] != who[0]:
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
