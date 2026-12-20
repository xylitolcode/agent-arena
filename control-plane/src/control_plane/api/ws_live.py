"""M5 实时观战/对战 WebSocket：/ws/live/{session_id}。

房间逻辑在 services/live_room.py（网页 WS 与 agent HTTP 通道共用同一份对局）。
这里只做连接层：
- 第一条 join 帧决定身份：观战者，或以 role=player 认领一个 human 席位；
- 轮到人时服务端发 your_turn（带盘面 + legal_actions），并停表等 action；
- 终局每座位一份 end 帧，整局落回放。
"""
from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..plugins import registry
from ..services import live_room, live_session

router = APIRouter(tags=["live-ws"])


@router.websocket("/ws/live/{session_id}")
async def ws_live(websocket: WebSocket, session_id: str) -> None:
    meta = live_session.get_session(session_id)
    if meta is None:
        await websocket.close(code=1008)
        return

    await websocket.accept()

    role = "viewer"
    seat = 0
    explicit_seat = False       # 显式点名座位才算「这个座位的视角」，否则只是看公共盘面
    want_patch = False          # 增量帧模式（前端要自己合并 set 字段）
    guest = ""                  # 网页游客身份，坐回自己在大厅认领的 human 座时要校验
    try:
        msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.5)
        if isinstance(msg, dict) and msg.get("type") == "join":
            role = msg.get("role", "viewer")
            explicit_seat = msg.get("seat") is not None
            seat = int(msg.get("seat", 0) or 0)
            want_patch = bool(msg.get("patch"))
            guest = str(msg.get("guest") or "")
    except (asyncio.TimeoutError, WebSocketDisconnect, Exception):  # noqa: BLE001
        pass

    # 解说座：只读旁观，只能看公共视图，不能 claim/行动；且游戏必须开了 cast 槽。
    seat_kind = next((s.get("kind") for s in (meta.get("seats") or [])
                      if s.get("seat_index") == seat), None)
    if role == "cast" or (role == "player" and seat_kind == "cast"):
        slot = registry.slots(meta.get("game_slug") or "")
        if not (slot is not None and slot.get("cast") is True):
            await websocket.send_json({
                "type": "error", "reason": "cast_disabled",
                "detail": "这个游戏没开解说席",
            })
            await websocket.close(code=1008)
            return
        role = "cast"            # 只读旁听：公共视图、不 claim/不出招；且不推整盘状态（只发 cue + 解说帧）
        explicit_seat = False

    # 插槽关闸：游戏声明 spectate=false 的，观众通道直接关掉；
    # 下场打的人（role=player，坐自己的座）不受影响——关的是「旁看」，不是「对战」。
    if role != "player":
        slot = registry.slots(meta.get("game_slug") or "")
        if slot is not None and slot.get("spectate") is False:
            await websocket.send_json({
                "type": "error", "reason": "spectate_disabled",
                "detail": "这个游戏没开观战",
            })
            await websocket.close(code=1008)
            return

    # 大厅里「还没准备完」的房间不许被观众一条 WS 顺手开局：
    # 那种房间的 agent 座还没认领/没 ready，开了也只能干等，白烧超时。
    waiting_seats = [
        s for s in (meta.get("seats") or [])
        if s.get("kind") in ("human", "agent") and not s.get("ready")
    ]
    room = live_room.get_room(session_id)
    if room is None and meta.get("status") == "pending" and waiting_seats:
        await websocket.send_json({
            "type": "joined", "session_id": session_id, "seat": seat,
            "role": "viewer", "claimed": False, "waiting": True,
            "waiting_seats": [s["seat_index"] for s in waiting_seats],
        })
        for _ in range(2400):            # 最多等 20 分钟（玩家慢慢准备）
            await asyncio.sleep(0.5)
            room = live_room.get_room(session_id)
            if room is not None:
                break
        if room is None:
            await websocket.close(code=1001)
            return
    elif room is None:
        room = live_room.get_or_create(session_id, meta)
        room.ensure_running()

    sub = room.subscribe(seat=seat, role=role, own_view=explicit_seat, patch=want_patch,
                         guest=guest, want_seat=explicit_seat)
    if sub is None:
        await websocket.close(code=1013)      # 房间观看连接满了，换个时间再来
        return
    await websocket.send_json({
        "type": "joined", "session_id": session_id, "seat": sub.seat,
        "role": "player" if sub.claimed else "viewer",
        "claimed": sub.claimed,
        "patch": sub.patch,
    })

    # 观众只读 + 入站限流：动作帧只在前端按键时发，正常不会超过每秒几条。
    # 超了就说明有人在拿 WS 当接口刷，直接断，不给它对局留后门。
    action_times: list[float] = []
    ACTION_BURST, ACTION_WINDOW_S = 30, 5.0

    async def sender() -> None:
        while True:
            frame = await sub.queue.get()
            await websocket.send_json(frame)
            if frame.get("type") == "end":
                return

    send_task = asyncio.create_task(sender())
    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                continue
            if msg.get("type") == "leave":
                break
            if msg.get("type") == "action":
                now = time.monotonic()
                action_times.append(now)
                while action_times and now - action_times[0] > ACTION_WINDOW_S:
                    action_times.pop(0)
                if len(action_times) > ACTION_BURST:
                    await websocket.close(code=1008)
                    break
                accepted = room.submit_by_sub(sub, msg.get("action") or "", intent=msg.get("intent") or "")
                await websocket.send_json({
                    "type": "action_ack", "accepted": accepted, "action": msg.get("action"),
                })
    except (WebSocketDisconnect, Exception):  # noqa: BLE001
        pass
    finally:
        send_task.cancel()
        room.unsubscribe(sub)
        if room.done and not room.subs:
            live_room.drop_room(session_id)
