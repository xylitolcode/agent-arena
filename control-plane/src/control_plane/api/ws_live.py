"""M5 实时观战/对战 WebSocket：/ws/live/{session_id}。

一个 session 只有一份对局状态（_Room），所有连接共享：
- 第一个连上的人负责把驱动器跑起来，后面的只是订阅，不会重置对局；
- 帧按座位生成：观战者看默认视角（seat 0），坐进 human 席位的玩家看自己的视角
  （扑克这类隐藏信息游戏，底牌只发本人）；
- human 席位由客户端 `{"type":"join","role":"player"}` 认领，`{"type":"action",...}` 出招；
  轮到它时服务端发 `your_turn`（带 legal_actions）并停表等待，不空转；
- 终局广播 end 帧，并把这一局落成回放（match_id = session_id）。
会话元数据来自 LiveSession 表；错误会话直接关闭 1008。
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


class _Sub:
    """一个观众/玩家连接。"""

    __slots__ = ("queue", "seat", "claimed")

    def __init__(self, seat: int = 0) -> None:
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        self.seat = seat
        self.claimed = False


class _Room:
    def __init__(self, session_id: str, meta: dict) -> None:
        self.session_id = session_id
        self.meta = meta
        seats_meta = sorted(meta["seats"], key=lambda s: s["seat_index"])
        self.driver = SteppedMatch(
            seed=meta["seed"],
            game_slug=meta.get("game_slug", "grid-forage"),
            seats_spec=[{"name": s["bot_name"], "kind": s.get("kind", "baseline")} for s in seats_meta],
        )
        self.subs: list[_Sub] = []
        self.task: asyncio.Task | None = None
        self.done = False
        self.end_frame: dict | None = None
        self.replay_id: str | None = None
        self._wake = asyncio.Event()
        self._claims: dict[int, _Sub] = {}

    # -- 订阅 -------------------------------------------------------------
    def subscribe(self, seat: int = 0, role: str = "viewer") -> _Sub:
        sub = _Sub(seat=seat)
        if role == "player":
            free = [s for s in self.driver.human_seats() if s not in self._claims]
            if free:
                sub.seat = free[0]
                sub.claimed = True
                self._claims[sub.seat] = sub
        self.subs.append(sub)
        if self.done:
            self._push(sub, self.end_frame or {"type": "end"})
        else:
            self._push(sub, self.driver.state_frame(sub.seat))
        return sub

    def unsubscribe(self, sub: _Sub) -> None:
        if sub in self.subs:
            self.subs.remove(sub)
        if sub.claimed and self._claims.get(sub.seat) is sub:
            self._claims.pop(sub.seat, None)

    def _push(self, sub: _Sub, frame: dict) -> None:
        try:
            sub.queue.put_nowait(frame)
        except asyncio.QueueFull:
            pass  # 追不上就丢帧，不拖慢对局

    def _broadcast(self, frame: dict) -> None:
        for sub in list(self.subs):
            self._push(sub, frame)

    def _broadcast_states(self) -> None:
        cache: dict[int, dict] = {}
        for sub in list(self.subs):
            frame = cache.get(sub.seat)
            if frame is None:
                frame = self.driver.state_frame(sub.seat)
                cache[sub.seat] = frame
            self._push(sub, frame)

    # -- 出招 -------------------------------------------------------------
    def submit(self, sub: _Sub, action: str) -> bool:
        if not sub.claimed:
            return False
        ok = self.driver.submit_action(sub.seat, {"action": action})
        if ok:
            self._wake.set()
        return ok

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
                frame = self.driver.step()
                if frame is None:
                    self._broadcast_states()
                    await asyncio.sleep(interval)
                    continue
                if frame.get("type") == "await":
                    self._broadcast_states()
                    seat = frame["seat"]
                    target = self._claims.get(seat)
                    if target is not None:
                        # 带上该座位视角的盘面，人类客户端不用自己拼 obs
                        turn_frame = self.driver.state_frame(seat)
                        turn_frame.update({
                            "type": "your_turn", "seat": seat, "tick": frame["tick"],
                            "legal_actions": frame["legal_actions"],
                        })
                        self._push(target, turn_frame)
                    # 停表等人出招；出招后 _wake 被 set，循环立刻继续
                    waited = 0.0
                    timeout_ms = int(self.meta.get("action_timeout_ms") or 0)
                    while True:
                        try:
                            await asyncio.wait_for(self._wake.wait(), timeout=0.5)
                            break
                        except asyncio.TimeoutError:
                            waited += 0.5
                        if timeout_ms and waited * 1000 >= timeout_ms:
                            # 超时兜底：能停就停，不能停就取第一个合法动作
                            fallback = "STAY" if "STAY" in frame["legal_actions"] \
                                else frame["legal_actions"][0]
                            self.driver.submit_action(seat, {"action": fallback})
                            break
                    self._wake.clear()
                    continue
                self._broadcast_states()
                if frame.get("type") == "end":
                    self.end_frame = frame
                    for sub in list(self.subs):
                        self._push(sub, self.driver.end_frame(sub.seat))
                    break
                self._broadcast(frame)
                await asyncio.sleep(interval)
            self._persist()
        except Exception:  # noqa: BLE001 —— 不能把 WS 协程带崩
            self.end_frame = {"type": "end", "error": True}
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

    # 第一条 join 帧决定身份：观战者或玩家（认领一个 human 席位）
    role = "viewer"
    seat = 0
    try:
        msg = await asyncio.wait_for(websocket.receive_json(), timeout=0.5)
        if isinstance(msg, dict) and msg.get("type") == "join":
            role = msg.get("role", "viewer")
            seat = int(msg.get("seat", 0) or 0)
    except (asyncio.TimeoutError, WebSocketDisconnect, Exception):  # noqa: BLE001
        pass

    room = _rooms.get(session_id)
    if room is None:
        room = _Room(session_id, meta)
        _rooms[session_id] = room
    room.ensure_running()

    sub = room.subscribe(seat=seat, role=role)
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
                accepted = room.submit(sub, msg.get("action"))
                await websocket.send_json({
                    "type": "action_ack", "accepted": accepted, "action": msg.get("action"),
                })
    except (WebSocketDisconnect, Exception):  # noqa: BLE001
        pass
    finally:
        send_task.cancel()
        room.unsubscribe(sub)
        if room.done and not room.subs:
            _rooms.pop(session_id, None)
