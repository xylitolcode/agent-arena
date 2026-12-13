"""M5 实时观战 WebSocket：/ws/live/{session_id}。

一个 session 只有一份对局状态（_Room），多个观众共享：
- 第一个连上的人负责把驱动器跑起来，后面的只是订阅，不会重置对局；
- 所有人拿到同一串 state/event 帧，后进来的人从当前 tick 接着看；
- 终局广播 end 帧，并把这一局落成回放（match_id = session_id），观战可回看。
单机进程内驱动器，会话元数据来自 LiveSession 表；错误会话直接关闭 1008。
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..services import live_session
from ..services.live_driver import SteppedMatch
from ..services.replay_store import record_replay

router = APIRouter(tags=["live-ws"])

# session_id -> _Room
_rooms: dict[str, "_Room"] = {}

MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))


class _Room:
    """一局实时对局 + 若干订阅者队列。"""

    def __init__(self, session_id: str, meta: dict) -> None:
        self.session_id = session_id
        self.meta = meta
        seats = meta["seats"]
        self.driver = SteppedMatch(
            seed=meta["seed"],
            seat_a=seats[0]["bot_name"],
            seat_b=seats[1]["bot_name"],
            game_slug=meta.get("game_slug", "grid-forage"),
        )
        self.subs: set[asyncio.Queue] = set()
        self.task: asyncio.Task | None = None
        self.done = False
        self.end_frame: dict | None = None
        self.replay_id: str | None = None

    # -- 订阅 -------------------------------------------------------------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        self.subs.add(q)
        if self.done:
            q.put_nowait(self.end_frame or {"type": "end"})
        else:
            q.put_nowait(self.driver.state_frame())
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subs.discard(q)

    def _broadcast(self, frame: dict) -> None:
        for q in list(self.subs):
            try:
                q.put_nowait(frame)
            except asyncio.QueueFull:
                pass  # 追不上就丢帧，不拖慢对局

    # -- 生命周期 ---------------------------------------------------------
    def ensure_running(self) -> None:
        if self.task is None:
            self.driver.start()
            self.task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        try:
            live_session.start_session(self.session_id)
            interval = max(self.meta.get("tick_rate_ms", 200), 50) / 1000
            while not self.driver.finished:
                self._broadcast(self.driver.state_frame())
                await asyncio.sleep(interval)
                frame = self.driver.step()
                if frame is None:
                    continue
                self._broadcast(frame)
                if frame.get("type") == "end":
                    self.end_frame = frame
                    break
            if self.end_frame is None:
                self.end_frame = self.driver.end_frame()
            self._broadcast(self.end_frame)
            self._persist()
        except Exception:  # noqa: BLE001 —— 不能把 WS 协程带崩
            self.end_frame = self.end_frame or {"type": "end", "error": True}
            self._broadcast(self.end_frame)
        finally:
            live_session.finish_session(self.session_id)
            self.done = True

    def _persist(self) -> None:
        """把这一局写成回放：观战结束能在 /replay?match_id= 里回看，也是手牌历史的前身。"""
        try:
            replay = self.driver.replay()
            os.makedirs(MATCH_DIR, exist_ok=True)
            key = f"matches/{self.session_id}.json"
            with open(os.path.join(MATCH_DIR, f"{self.session_id}.json"), "w", encoding="utf-8") as f:
                json.dump(replay, f, ensure_ascii=False, indent=2)
            record_replay(self.session_id, self.driver.seed, replay, key)
            self.replay_id = self.session_id
        except Exception:  # noqa: BLE001
            self.replay_id = None


@router.websocket("/ws/live/{session_id}")
async def ws_live(websocket: WebSocket, session_id: str) -> None:
    meta = live_session.get_session(session_id)
    if meta is None:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    room = _rooms.get(session_id)
    if room is None:
        room = _Room(session_id, meta)
        _rooms[session_id] = room
    room.ensure_running()

    # 可选 join 帧：不改对局，只回 seat 号（观众位）
    try:
        msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.2)
        if isinstance(msg, dict) and msg.get("type") == "join":
            await websocket.send_json({"type": "joined", "session_id": session_id,
                                       "seat": msg.get("seat", 0)})
    except (asyncio.TimeoutError, WebSocketDisconnect, Exception):  # noqa: BLE001
        pass

    q = room.subscribe()
    idle = 0.0
    try:
        while True:
            try:
                frame = await asyncio.wait_for(q.get(), timeout=0.05)
            except asyncio.TimeoutError:
                idle += 0.05
                if room.done and not room.subs and idle > 5:
                    _rooms.pop(session_id, None)
                    break
                continue
            await websocket.send_json(frame)
            if frame.get("type") == "end":
                break
            # 非阻塞读 leave
            try:
                cli = await asyncio.wait_for(websocket.receive_json(), timeout=0.01)
                if isinstance(cli, dict) and cli.get("type") == "leave":
                    break
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                pass
    except WebSocketDisconnect:
        pass
    finally:
        room.unsubscribe(q)
        if room.done and not room.subs:
            _rooms.pop(session_id, None)
