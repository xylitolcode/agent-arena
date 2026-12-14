"""M5 实时观战/对战 WebSocket：/ws/live/{session_id}。

房间逻辑在 services/live_room.py（网页 WS 与 agent HTTP 通道共用同一份对局）。
这里只做连接层：
- 第一条 join 帧决定身份：观战者，或以 role=player 认领一个 human 席位；
- 轮到人时服务端发 your_turn（带盘面 + legal_actions），并停表等 action；
- 终局每座位一份 end 帧，整局落回放。
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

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
    try:
        msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.5)
        if isinstance(msg, dict) and msg.get("type") == "join":
            role = msg.get("role", "viewer")
            explicit_seat = msg.get("seat") is not None
            seat = int(msg.get("seat", 0) or 0)
    except (asyncio.TimeoutError, WebSocketDisconnect, Exception):  # noqa: BLE001
        pass

    room = live_room.get_or_create(session_id, meta)
    room.ensure_running()

    sub = room.subscribe(seat=seat, role=role, own_view=explicit_seat)
    await websocket.send_json({
        "type": "joined", "session_id": session_id, "seat": sub.seat,
        "role": "player" if sub.claimed else "viewer",
        "claimed": sub.claimed,
    })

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
                accepted = room.submit_by_sub(sub, msg.get("action"))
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
