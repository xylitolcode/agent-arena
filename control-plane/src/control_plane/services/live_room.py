"""一场实时对局的屋子：驱动器 + 广播 + 外部出招通道。

一个 session 只有一份 LiveRoom，所有接入方（网页 WS、agent HTTP 通道）共享：
- 第一个接入方触发 `ensure_running()`，之后对局一直跑到终局（agent 通道可以在
  没人看的时候先跑起来）；
- 帧按座位生成，隐藏信息只发给对应座位；
- 外部座位（kind=human）轮到它时驱动器停表等 `submit()`，不空转；
- 终局广播 end、把整局落成回放。
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from ..services import live_session
from ..services.ladder import apply_ranking
from ..services.live_driver import SteppedMatch
from ..services.replay_store import record_replay

MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))

# 外部座位单步思考上限（meta.action_timeout_ms 优先）。到点走合法动作兜底，
# 避免人不在时房间永远停在这里。
DEFAULT_HUMAN_TURN_TIMEOUT_MS = int(os.environ.get("ARENA_HUMAN_TURN_TIMEOUT_MS", 240_000))

# session_id -> LiveRoom
_rooms: dict[str, "LiveRoom"] = {}


def get_room(session_id: str) -> "LiveRoom | None":
    return _rooms.get(session_id)


def get_or_create(session_id: str, meta: dict, autostart: bool = False) -> "LiveRoom":
    room = _rooms.get(session_id)
    if room is None:
        room = LiveRoom(session_id, meta)
        _rooms[session_id] = room
    if autostart:
        room.ensure_running()
    return room


def active_rooms(owner: str) -> list["LiveRoom"]:
    return [r for r in _rooms.values() if r.agent_owner == owner]


def all_rooms() -> list["LiveRoom"]:
    """给 GC 用：拿一份快照，别让它边遍历边被改。"""
    return list(_rooms.values())


def drop_room(session_id: str) -> None:
    _rooms.pop(session_id, None)


class Sub:
    """一个订阅者（网页 WS 一条连接）。"""

    __slots__ = ("queue", "seat", "claimed", "own_view")

    def __init__(self, seat: int = 0, own_view: bool = False) -> None:
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        self.seat = seat
        self.claimed = False
        self.own_view = own_view          # 是否下发送座位的私有信息（自己底牌）


class LiveRoom:
    def __init__(self, session_id: str, meta: dict) -> None:
        self.session_id = session_id
        self.meta = meta
        seats_meta = sorted(meta["seats"], key=lambda s: s["seat_index"])
        self.driver = SteppedMatch(
            seed=meta["seed"],
            game_slug=meta.get("game_slug", "grid-forage"),
            seats_spec=[{"name": s["bot_name"], "kind": s.get("kind", "baseline")} for s in seats_meta],
        )
        self.subs: list[Sub] = []
        self.task: asyncio.Task | None = None
        self.done = False
        self.end_frame: dict | None = None
        self.replay_id: str | None = None
        self.version = 0                      # 每次推进 +1，HTTP 长轮询靠它判断「有没有新东西」
        self._changed = asyncio.Event()
        self._wake = asyncio.Event()
        self._claims: dict[int, Sub] = {}     # 网页玩家认领的座位
        self.agent_seat: int | None = None    # agent 通道占用的座位
        self.agent_owner: str | None = None
        # -- 生命周期（GC 判定用）--
        self.created_at = time.monotonic()
        self.last_seen = time.monotonic()     # 最后一次有人在用（订阅/轮询/出招）
        self.done_at: float | None = None     # 终局时间，宽限回收用
        self.aborted_with: str | None = None  # 非正常结束时记理由
        # -- 单局埋点（只统计 agent 座位，观众/网页玩家不算）--
        self.stats = {
            "actions": 0, "accepted": 0, "fallbacks": 0, "iters": 0,
            "decision_ms_sum": 0, "decision_ms_max": 0,
        }
        self._turn_ready_at: float | None = None
        self._finalized = False

    def note_iters(self, iters: int) -> None:
        """agent 每手如实上报的搜索迭代数，累计到这一局。"""
        if iters and iters > 0:
            self.stats["iters"] += int(iters)

    def _note_decision(self, ms: int) -> None:
        self.stats["decision_ms_sum"] += ms
        self.stats["decision_ms_max"] = max(self.stats["decision_ms_max"], ms)

    def touched(self) -> None:
        """有人碰这个房间就续命。"""
        self.last_seen = time.monotonic()

    def abort(self, reason: str) -> None:
        """异常收尾：停驱动器、给订阅者收摊帧、落 finished。不在这里摘 _rooms。"""
        self.aborted_with = reason
        if self.task is not None and not self.task.done():
            self.task.cancel()
        if not self.done:
            self.end_frame = {
                "type": "end", "aborted": True, "reason": reason,
                "session_id": self.session_id,
            }
            self._broadcast(self.end_frame)
        self.done = True
        self.done_at = self.done_at or time.monotonic()
        self._bump()
        try:
            self._finalize("aborted")
            live_session.finish_session(self.session_id)
        except Exception:  # noqa: BLE001 —— 回收入口不能自己抛
            pass

    # -- 订阅（网页 WS） ---------------------------------------------------
    def subscribe(self, seat: int = 0, role: str = "viewer", own_view: bool = False) -> Sub:
        self.touched()
        sub = Sub(seat=seat, own_view=own_view)
        if role == "player" and self.agent_seat is None:
            free = [s for s in self.driver.human_seats() if s not in self._claims]
            if free:
                sub.seat = free[0]
                sub.claimed = True
                sub.own_view = True
                self._claims[sub.seat] = sub
        self.subs.append(sub)
        if self.done:
            self._push(sub, self.end_frame or {"type": "end"})
        else:
            self._push(sub, self.driver.state_frame(sub.seat))
        return sub

    def unsubscribe(self, sub: Sub) -> None:
        if sub in self.subs:
            self.subs.remove(sub)
        if sub.claimed and self._claims.get(sub.seat) is sub:
            self._claims.pop(sub.seat, None)

    def _push(self, sub: Sub, frame: dict) -> None:
        if not sub.own_view and "private" in frame:
            frame = {k: v for k, v in frame.items() if k != "private"}
        try:
            sub.queue.put_nowait(frame)
        except asyncio.QueueFull:
            pass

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
    def submit(self, seat: int, action: str) -> bool:
        self.touched()
        awaited = self.driver.awaiting == seat
        ok = self.driver.submit_action(seat, {"action": action})
        if seat == self.agent_seat:
            st = self.stats
            st["actions"] += 1
            if ok:
                st["accepted"] += 1
            else:
                st["fallbacks"] += 1
            if awaited and self._turn_ready_at is not None:
                self._note_decision(int((time.monotonic() - self._turn_ready_at) * 1000))
            self._turn_ready_at = None
        if ok:
            self._wake.set()
        return ok

    def submit_by_sub(self, sub: Sub, action: str) -> bool:
        return self.submit(sub.seat, action) if sub.claimed else False

    # -- 给 agent HTTP 通道的只读视图 ---------------------------------------
    def snapshot(self, seat: int) -> dict:
        self.touched()
        state = self.driver.state_frame(seat)
        private = state.pop("private", None)   # 私有信息单独一层，state 只留公共
        awaiting = self.driver.awaiting
        out = {
            "type": "live_state",
            "session_id": self.session_id,
            "version": self.version,
            "finished": self.done,
            "state": state,
            "private": private,
            "awaiting_you": awaiting == seat,
            "awaiting_seat": awaiting,
            "legal_actions": self.driver.legal_actions(seat) if awaiting == seat else [],
        }
        if self.done:
            out["end"] = self.driver.end_frame(seat)
        return out

    async def wait_change(self, since: int, timeout_s: float = 8.0) -> None:
        """等到 version 变化或超时。HTTP 长轮询用。"""
        self.touched()
        if self.version != since:
            return
        self._changed.clear()
        try:
            await asyncio.wait_for(self._changed.wait(), timeout=timeout_s)
        except asyncio.TimeoutError:
            pass

    async def wait_for_turn(self, seat: int, timeout_s: float = 8.0) -> None:
        """等到「轮到这一座」或终局，或超时。

        按 version 等是错的：对手每动一步 version 都变，客户端就会跟着起身重新问一遍，
        一路把轮询额度烧光（tick_rate_ms=100 时正好 600 次/分，撞上限频）。这里只认
        「该我决策」这个语义事件，对手的 tick 不再把它叫醒。
        """
        self.touched()
        deadline = time.monotonic() + max(timeout_s, 0.0)
        while True:
            if self.done or self.driver.awaiting == seat:
                break
            left = deadline - time.monotonic()
            if left <= 0:
                return
            self._changed.clear()            # 先清再复查，避免丢唤醒
            if self.done or self.driver.awaiting == seat:
                break
            try:
                await asyncio.wait_for(self._changed.wait(), timeout=min(left, 1.0))
            except asyncio.TimeoutError:
                pass
        # 埋点：第一次看到「轮到 agent」就记起点，后面每手 submit 减出决策耗时。
        # 重复轮询不清零，否则耗时会被轮询间隔切成碎片。
        if seat == self.agent_seat and not self.done and self._turn_ready_at is None:
            self._turn_ready_at = time.monotonic()

    # -- 生命周期 ---------------------------------------------------------
    def ensure_running(self) -> None:
        if self.task is None:
            self.driver.start()
            self.task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        try:
            live_session.start_session(self.session_id)
            interval = max(self.meta.get("tick_rate_ms", 200), 20) / 1000
            while not self.driver.finished:
                frame = self.driver.step()
                if frame is None:
                    self._broadcast_states()
                    self._bump()
                    await asyncio.sleep(interval)
                    continue
                if frame.get("type") == "await":
                    self._broadcast_states()
                    self._bump()
                    seat = frame["seat"]
                    target = self._claims.get(seat)
                    if target is not None:
                        turn_frame = self.driver.state_frame(seat)
                        turn_frame.update({
                            "type": "your_turn", "seat": seat, "tick": frame["tick"],
                            "legal_actions": frame["legal_actions"],
                        })
                        self._push(target, turn_frame)
                    waited = 0.0
                    # human 默认也不是无限等：掉线/走神会把整局钉死在这里，
                    # 连带占着「一 owner 一局」名额。给个够长的思考上限兜底。
                    timeout_ms = int(self.meta.get("action_timeout_ms") or 0) \
                        or DEFAULT_HUMAN_TURN_TIMEOUT_MS
                    while True:
                        try:
                            await asyncio.wait_for(self._wake.wait(), timeout=0.5)
                            break
                        except asyncio.TimeoutError:
                            waited += 0.5
                        if timeout_ms and waited * 1000 >= timeout_ms:
                            fallback = "STAY" if "STAY" in frame["legal_actions"] \
                                else frame["legal_actions"][0]
                            self.driver.submit_action(seat, {"action": fallback})
                            if seat == self.agent_seat:
                                # 平台替 agent 兜底 = 它这手没交出来，记一次无效动作
                                self.stats["actions"] += 1
                                self.stats["fallbacks"] += 1
                                self._note_decision(int(waited * 1000))
                                self._turn_ready_at = None
                            break
                    self._wake.clear()
                    continue
                self._broadcast_states()
                self._bump()
                if frame.get("type") == "end":
                    self.end_frame = frame
                    for sub in list(self.subs):
                        self._push(sub, self.driver.end_frame(sub.seat))
                    break
                self._broadcast(frame)
                await asyncio.sleep(interval)
            self._persist()
        except Exception:  # noqa: BLE001 —— 不能把对局协程带崩
            self.end_frame = {"type": "end", "error": True}
            self._broadcast(self.end_frame)
        finally:
            live_session.finish_session(self.session_id)
            self._finalize("normal" if self.driver.finished else "error")
            self.done = True
            if self.done_at is None:
                self.done_at = time.monotonic()
            self._bump()

    def _finalize(self, reason: str) -> None:
        """终局落埋点 + 名次入榜。幂等，abort 与正常收尾都走这里。"""
        if self._finalized:
            return
        self._finalized = True
        seat = self.agent_seat
        result, score, rank = "aborted" if reason != "normal" else "", 0.0, 0
        scores: list[float] = []
        if reason == "normal" and seat is not None:
            try:
                fr = self.driver.end_frame(seat)
                scores = [float(x) for x in (fr.get("scores") or [])]
            except Exception:  # noqa: BLE001
                scores = []
            if seat < len(scores):
                score = scores[seat]
                rank = 1 + sum(1 for s in scores if s > score)
                best = max(scores)
                if score == best:
                    result = "draw" if scores.count(best) > 1 else "win"
                else:
                    result = "loss"
            else:
                result = "aborted"

        st = self.stats
        live_session.record_run(
            self.session_id,
            self_actions=st["actions"],
            self_accepted=st["accepted"],
            self_fallbacks=st["fallbacks"],
            iters_used=st["iters"],
            decision_ms_sum=st["decision_ms_sum"],
            decision_ms_max=st["decision_ms_max"],
            score=score,
            rank=rank,
            result=result or "aborted",
            finish_reason=reason,
        )

        # 名次入榜：正常终局 + 有归属才写，别把中止局当战绩。
        slug = self.meta.get("game_slug", "")
        if reason == "normal" and self.agent_owner and seat is not None and scores and slug:
            try:
                names = [self.driver.name_of(i) for i in range(len(scores))]
                # agent 座位在座位表里叫 "human"；榜单记到挑战者的 handle 上
                handle = live_session.owner_handle(self.agent_owner)
                if handle and 0 <= seat < len(names):
                    names[seat] = handle
                apply_ranking(names, scores, slug)
            except Exception:  # noqa: BLE001 —— 榜单写失败不能影响收尾
                pass

    def _bump(self) -> None:
        self.version += 1
        self._changed.set()

    def _persist(self) -> None:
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
