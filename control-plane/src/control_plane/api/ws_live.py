"""M5 实时观战 WebSocket：/ws/live/{session_id}。

按 tick 节奏推 state/event/end 帧，处理客户端 join/leave。单机进程内驱动器，
会话元数据来自 T5-1 落库；错误会话直接关闭 1008。
"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..services import live_session
from ..services.live_driver import SteppedMatch

router = APIRouter(tags=["live-ws"])

# 单机进程内驱动器注册表：session_id -> SteppedMatch
_drivers: dict[str, SteppedMatch] = {}


def _build(meta: dict) -> SteppedMatch:
    seats = meta["seats"]
    return SteppedMatch(
        seed=meta["seed"],
        seat_a=seats[0]["bot_name"],
        seat_b=seats[1]["bot_name"],
        game_slug=meta.get("game_slug", "grid-forage"),
    )


@router.websocket("/ws/live/{session_id}")
async def ws_live(websocket: WebSocket, session_id: str) -> None:
    meta = live_session.get_session(session_id)
    if meta is None:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    # 读取可选的客户端 join 帧（无帧则忽略，不阻塞）
    try:
        msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.2)
        if isinstance(msg, dict) and msg.get("type") == "join":
            await websocket.send_json({"type": "joined", "session_id": session_id, "seat": msg.get("seat", 0)})
    except (asyncio.TimeoutError, WebSocketDisconnect, Exception):
        pass

    driver = _drivers.get(session_id) or _build(meta)
    _drivers[session_id] = driver
    driver.start()
    live_session.start_session(session_id)

    interval = max(meta.get("tick_rate_ms", 200), 50) / 1000
    try:
        while not driver.finished:
            await websocket.send_json(driver.state_frame())
            await asyncio.sleep(interval)
            # 间隙非阻塞检查客户端 leave
            try:
                cli = await asyncio.wait_for(websocket.receive_json(), timeout=0.01)
                if isinstance(cli, dict) and cli.get("type") == "leave":
                    break
            except (asyncio.TimeoutError, Exception):
                pass
            frame = driver.step()
            if frame is None:
                continue
            if frame["type"] == "end":
                await websocket.send_json(frame)
                break
            await websocket.send_json(frame)
    except WebSocketDisconnect:
        pass
    finally:
        live_session.finish_session(session_id)
        _drivers.pop(session_id, None)
