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
import traceback
from collections import deque
from pathlib import Path

from ..plugins import registry
from ..services import live_chat, live_session
from ..services import cast as cast_mod
from ..services.ladder import apply_ranking
from ..services.live_driver import SteppedMatch
from ..services.replay_store import record_replay

MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))

# 外部座位单步思考上限（meta.action_timeout_ms 优先）。到点走合法动作兜底，
# 避免人不在时房间永远停在这里。
DEFAULT_HUMAN_TURN_TIMEOUT_MS = int(os.environ.get("ARENA_HUMAN_TURN_TIMEOUT_MS", 240_000))

# 单房间最多多少个观看连接。观战推流会被公开链接带流量，一个房间挂几千条
# WS 就等于给自己开了个连接池漏洞。
MAX_SUBS = int(os.environ.get("ARENA_LIVE_MAX_SUBS", 200))

# 轮到一座「没人接」的座（网页 human 掉线 / 单机 live 的 HTTP 座）：等这么久就替它走兜底动作。
# 用「在思考」的超时（240s）会让整桌每 tick 卡四分钟，等于把房间焊死；30s 又太紧（冷启动/网络抖一下就吃代打），定 60s。
ABSENT_TURN_TIMEOUT_MS = int(os.environ.get("ARENA_LIVE_ABSENT_TIMEOUT_MS", 60_000))

# 每个座位第一次决策额外给的宽限（开局读题/初始化上下文需要时间），之后按正常超时。
FIRST_TURN_GRACE_MS = int(os.environ.get("ARENA_FIRST_TURN_GRACE_MS", 30_000))

# 超时兜底的优先级：先认「本盘结束·准备下一盘」，再结束行动/跳过，
# 绝不在 agent 不知情时替它下进攻命令。
FALLBACK_PRIORITY = ("READY", "END", "STAY")


def pick_fallback(legal: list) -> str:
    """超时/托管时的保守代替动作：END > STAY > 第一个合法动作。"""
    for pref in FALLBACK_PRIORITY:
        if pref in legal:
            return pref
    return legal[0]

# 事件时间线环形缓冲：agent 只在「轮到它」时被叫醒，叫醒那一刻把它上次决策之后
# 发生的事折叠成一条时间线一起给它，而不是让它每 tick 都读一帧全量状态。
HISTORY_MAX = 240
# 一次最多回多少条时间线（多出来的用 omitted 计数，agent 知道中间被折叠了）
TIMELINE_MAX = 40
# 连续 N tick 什么都没发生时，不再逐条记，只在时间线上留个「静默到 N」
QUIET_MERGE = 5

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

    __slots__ = ("queue", "seat", "claimed", "own_view", "patch", "last_state",
                 "dropped", "joined_at", "role", "last_cue_ms")

    def __init__(self, seat: int = 0, own_view: bool = False, patch: bool = False,
                 role: str = "viewer") -> None:
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=64)
        self.seat = seat
        self.claimed = False
        self.own_view = own_view          # 是否下发送座位的私有信息（自己底牌）
        self.patch = patch                # 增量帧模式：只发变了的字段
        self.role = role                  # "viewer" | "cast" | ...（cast 不推整盘状态）
        self.last_cue_ms = 0.0            # cast 座轻量 cue 的最近推送时刻（节流用）
        self.last_state: dict | None = None
        self.dropped = 0                  # 因为慢被合并掉的帧数（排障用）
        self.joined_at = time.monotonic()


class LiveRoom:
    def __init__(self, session_id: str, meta: dict) -> None:
        self.session_id = session_id
        self.meta = meta
        seats_meta = sorted(meta["seats"], key=lambda s: s["seat_index"])
        # 旁听/解说座不进驱动器：driver 只按玩家座建 Seat（玩家座已稳定排在前面，
        # 所以玩家座索引与 driver 对齐；旁听座索引在末尾，不参与 step）。
        self.watcher_seats = [
            {"seat_index": s["seat_index"], "name": s.get("bot_name") or s.get("name") or "",
             "kind": s.get("kind", "cast")}
            for s in seats_meta if s.get("kind") in live_session.WATCHER_KINDS
        ]
        player_metas = [s for s in seats_meta if s.get("kind") not in live_session.WATCHER_KINDS]
        self.driver = SteppedMatch(
            seed=meta["seed"],
            game_slug=meta.get("game_slug") or registry.default_game_slug(),
            seats_spec=[
                {"name": s["bot_name"], "kind": s.get("kind", "baseline"),
                 "team": s.get("team"), "ref": s.get("ref") or "",
                 "owner_id": s.get("owner_id") or ""}
                for s in player_metas
            ],
        )
        self.subs: list[Sub] = []
        # 座位归属：seat_index -> owner_id（空串 = 开放/基线）。多 agent 同桌靠它认人。
        # 只记玩家座；旁听/解说座没有归属，不参与入榜与预算。
        self.seat_owners: dict[int, str] = {
            s["seat_index"]: (s.get("owner_id") or "") for s in player_metas
        }
        self.task: asyncio.Task | None = None
        self.done = False
        self.end_frame: dict | None = None
        self.replay_id: str | None = None
        self.version = 0                      # 每次推进 +1，HTTP 长轮询靠它判断「有没有新东西」
        self._changed = asyncio.Event()
        self._wake = asyncio.Event()
        self._seat_deadlines: dict[int, float] = {}   # 本 tick 每个等待座各自的超时截止（monotonic）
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
        self._await_frame: dict | None = None   # 当前停在哪一座等出招（晚到玩家补推用）
        self._seat_awaits: dict[int, int] = {}  # 每座已经进入过多少次「等你出招」（首回合宽限判定）
        self._await_started_at: float | None = None   # 当前等待从何时开始（算 remaining_ms）
        self._await_timeout_ms: int | None = None     # 当前等待的总时限（含首回合宽限）
        # 事件时间线：(version, tick, events)。agent 用 since=上次看到的 version 取增量。
        self._history: deque = deque(maxlen=HISTORY_MAX)
        self._finalized = False
        # -- 解说席 --------------------------------------------------------
        # 槽位声明开 + 确实有解说座，才启用（用于端点鉴权/404 判定）。
        self.cast_enabled = bool(
            (registry.slots(self.driver.game_slug) or {}).get("cast") is True
            and self.watcher_seats
        )
        self.casts: deque = deque(maxlen=cast_mod.CAST_RING_MAX)
        self.cast_seq = 0
        self.cast_count = 0                     # 本局已接受解说条数（全集预算）
        self._cast_last_ms: dict[int, float] = {}   # 每座最近一次发言时刻（monotonic ms）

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
    def subscribe(self, seat: int = 0, role: str = "viewer", own_view: bool = False,
                  patch: bool = False, guest: str = "", want_seat: bool = False) -> Sub | None:
        """满员返回 None（调用方回 1013 关连接），别让一万条 WS 把房间拖死。

        human 座在开局前就被 REST 认领了（guest:xxx 记在 seat_owners 里），所以
        WS 进来的玩家要「坐回自己的座」，而不是随便捡个空位：
        `want_seat=True` + `guest=<X-Guest-Id>` 才允许认领一座已经归属某人的 human 座。
        """
        self.touched()
        if len(self.subs) >= MAX_SUBS:
            return None
        sub = Sub(seat=seat, own_view=own_view, patch=patch, role=role)
        if role == "player" and self.agent_seat is None:
            humans = self.driver.human_seats()
            target = None
            if want_seat and seat in humans and seat not in self._claims:
                owner = self.seat_owners.get(seat) or ""
                if not owner or (guest and owner == f"guest:{guest}"):
                    target = seat
            if target is None:
                free = [s for s in humans if s not in self._claims
                        and not (self.seat_owners.get(s) or "")]
                if free:
                    target = free[0]
            if target is not None:
                sub.seat = target
                sub.claimed = True
                self._claims[target] = sub
        # 观众拿不到任何座位的私有信息：以前点名 seat 就能看底牌，等于开了个透视挂。
        # 只有真认领到座位的玩家才有「自己的底牌」。
        sub.own_view = sub.claimed
        self.subs.append(sub)
        if self.done:
            if self.end_frame and (self.end_frame.get("error") or self.end_frame.get("aborted")):
                self._push(sub, self.end_frame)
            else:
                # 晚到的观众也要拿全局终局帧；座位帧仅给认领了座位的玩家
                self._push(sub, self.driver.end_frame(sub.seat, spectator=not sub.own_view))
        else:
            # 解说座（cast）：不推整盘无迷雾帧——那会把 agent 的上下文撑爆。只给一条
            # 轻量 cue，让它自己按 version 走 GET /cast?since= 拉增量叙事。
            if sub.role == "cast":
                sub.last_cue_ms = time.monotonic() * 1000.0
                self._push(sub, {"type": "cast_cue", "tick": self.driver.tick,
                                 "version": self.version, "mode": "live"})
            else:
                # 观众拿全局无迷雾帧（内核有 spectate 钩子）或回落公共视野；玩家拿自己座位帧
                if sub.own_view:
                    frame = self.driver.state_frame(sub.seat)
                else:
                    frame = self.driver.spectator_frame()
                sub.last_state = frame
                self._push(sub, frame)
            # 晚到的玩家：对局已经停在他的座位上等他，得当场把 your_turn 补给他，
            # 否则他一直看盘面、对局卡到他超时兜底为止。
            if sub.claimed and not self.done and sub.seat in self.driver.awaiting_seats:
                tf = self._turn_frame(sub.seat)
                sub.last_state = {k: v for k, v in tf.items() if k != "legal_actions"}
                self._push(sub, tf)
        return sub

    def _turn_frame(self, seat: int) -> dict:
        """「轮到你了」帧：盘面 + 合法动作。await 帧里记着本轮 tick，别自己造。"""
        af = self._await_frame or {}
        tf = self.driver.state_frame(seat)
        legal = [a for a in self.driver.legal_actions(seat) if a != "STAY"]
        tf.update({
            "type": "your_turn", "seat": seat,
            "tick": af.get("tick", tf.get("tick")),
            "legal_actions": legal,
        })
        return tf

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
            # 慢观众：不能把 end 帧挤掉（那样前端永远不知道对局结束了）。
            # 状态帧直接顶掉旧的状态帧，聊天/终局帧尽量保。
            sub.dropped += 1
            if frame.get("type") in ("state", "patch"):
                self._drain_states(sub)
                try:
                    sub.queue.put_nowait(frame)
                except asyncio.QueueFull:
                    pass

    @staticmethod
    def _drain_states(sub: Sub) -> None:
        keep: list[dict] = []
        while True:
            try:
                item = sub.queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            if item.get("type") not in ("state", "patch"):
                keep.append(item)
        for item in keep:
            try:
                sub.queue.put_nowait(item)
            except asyncio.QueueFull:
                break

    def _push_state(self, sub: Sub, frame: dict) -> None:
        """状态帧：要增量的按 diff 发，客户端没开 patch 就一直发全量。"""
        if not sub.patch or frame.get("type") != "state" or sub.last_state is None:
            sub.last_state = frame
            self._push(sub, frame)
            return
        prev = sub.last_state
        changed = {
            k: v for k, v in frame.items()
            if k not in ("type", "tick", "ts") and prev.get(k) != v
        }
        sub.last_state = frame
        # 变太多就不省了：全量反而更小，也免得前端漏合。
        if len(changed) > 12:
            self._push(sub, frame)
            return
        if not changed:
            return
        self._push(sub, {
            "type": "patch", "tick": frame.get("tick"), "ts": frame.get("ts"),
            "you": frame.get("you"), "set": changed,
        })

    def _broadcast(self, frame: dict) -> None:
        for sub in list(self.subs):
            # 解说座只收「解说帧 + 终局帧」，其余（事件/动作/状态）一律不推：
            # 解说 agent 自己按 version 走 GET /cast?since= 拉增量，避免每帧灌上下文。
            if sub.role == "cast" and frame.get("type") not in ("cast", "end"):
                continue
            self._push(sub, frame)

    def _broadcast_states(self) -> None:
        cache: dict[tuple, dict] = {}
        now_ms = time.monotonic() * 1000.0
        for sub in list(self.subs):
            # 解说座不推整盘状态，只发节流的轻量 cue（有新局面时提醒去拉增量）。
            if sub.role == "cast":
                if now_ms - sub.last_cue_ms >= cast_mod.CAST_MIN_GAP_MS:
                    sub.last_cue_ms = now_ms
                    self._push(sub, {"type": "cast_cue", "tick": self.driver.tick,
                                     "version": self.version, "mode": "live"})
                continue
            # 观众共用一份全局帧；认领座位的玩家各自按座位缓存（带自己的 private）
            key = ("seat", sub.seat) if sub.own_view else ("spectator",)
            frame = cache.get(key)
            if frame is None:
                if sub.own_view:
                    frame = self.driver.state_frame(sub.seat)
                else:
                    frame = self.driver.spectator_frame()
                cache[key] = frame
            self._push_state(sub, frame)

    # -- 出招 -------------------------------------------------------------
    def submit_detail(self, seat: int, action: str, intent: str = "") -> dict:
        """出招并返回结构化回执（accepted/code/reason/duplicate/intent/legal_actions）。"""
        self.touched()
        awaited = self.driver.awaiting == seat
        res = self.driver.submit_action_detail(seat, {"action": action, "intent": intent})
        ok = bool(res.get("ok"))
        if seat == self.agent_seat:
            st = self.stats
            st["actions"] += 1
            if ok and not res.get("duplicate"):
                st["accepted"] += 1
            elif not ok:
                st["fallbacks"] += 1
            if awaited and self._turn_ready_at is not None:
                self._note_decision(int((time.monotonic() - self._turn_ready_at) * 1000))
            self._turn_ready_at = None
        if ok and not res.get("duplicate"):
            self._wake.set()
        return res

    def submit(self, seat: int, action: str, intent: str = "") -> bool:
        return bool(self.submit_detail(seat, action, intent=intent).get("ok"))

    def submit_by_sub(self, sub: Sub, action: str, intent: str = "") -> bool:
        return self.submit(sub.seat, action, intent=intent) if sub.claimed else False

    # -- 给 agent HTTP 通道的只读视图 ---------------------------------------
    def snapshot(self, seat: int, since: int | None = None) -> dict:
        """`since` = agent 上次看到的 version：给了就把它错过的事件折叠成时间线一起返回。

        为什么不让 agent 每 tick 拿帧：
        - 每 tick 一次调用 = 每 tick 一次模型思考，160 tick 的局就是 160 次推理；
        - 「不是它回合」的帧进了上下文，模型会误以为自己被要求行动，还会被噪声带偏。
        所以 agent 只在「轮到它」被叫醒，一醒来同时拿到：现在该你走 + 从你上次动作到现在
        发生了什么（时间线）+ 当前公共快照。中间没人动的连续 tick 合并成一条静默记录。
        """
        self.touched()
        state = self.driver.state_frame(seat)
        private = state.pop("private", None)   # 私有信息单独一层，state 只留公共
        awaiting_seats = self.driver.awaiting_seats
        awaiting = seat in awaiting_seats
        out = {
            "type": "live_state",
            "session_id": self.session_id,
            "version": self.version,
            "finished": self.done,
            "state": state,
            "private": private,
            "awaiting_you": awaiting,
            "awaiting_seat": self.driver.awaiting,
            "awaiting_seats": sorted(awaiting_seats),
            "legal_actions": self.driver.legal_actions(seat) if awaiting else [],
            # 本人最近一条已收到的观战意图（只回给本人，对手看不到）
            "your_intent": self.driver.intent_of(seat),
            # 公共聊天最近几条：同一 tick 一起被叫醒的两座靠它接着上一句聊
            "chat_tail": self._chat_tail(seat),
        }
        if awaiting:
            # 每座各自的截止时刻（同时等多座时，各自时限可能不同：缺席座 60s、agent 座 240s）
            dl = self._seat_deadlines.get(seat)
            if dl is not None:
                # 轮到你时的思考时限：快到期就先交合法动作；超时平台只代打 END/STAY
                out["turn"] = {
                    "timeout_ms": int(self._await_timeout_ms or 0),
                    "remaining_ms": max(0, int((dl - time.monotonic()) * 1000)),
                }
        if since is not None:
            out.update(self._timeline_since(since, state.get("tick")))
        if self.done:
            out["end"] = self.driver.end_frame(seat)
        return out

    def _chat_tail(self, seat: int, limit: int = 12) -> list:
        """公共聊天最近几条（给被叫醒的座位接上话茬用，不含队内/私聊）。"""
        owner = self.seat_owners.get(seat) or ""
        if not owner:
            return []
        seat_of_owner = {o: s for s, o in self.seat_owners.items() if o}
        try:
            rows = live_chat.history(self.session_id, owner, scope="public", limit=limit)
        except Exception:  # noqa: BLE001 —— 聊天表不可用不该拖垮对局
            return []
        return [{
            "id": r.get("id"),
            "seat": seat_of_owner.get(str(r.get("sender") or "")),
            "name": r.get("sender_name") or "",
            "body": r.get("body") or "",
            "ts": r.get("ts"),
        } for r in rows]

    def _timeline_since(self, since: int, tick: int | None) -> dict:
        """把 since 之后的 tick 压成「谁动了什么」的短时间线。"""
        entries = self._history_entries(since)
        return self._fold_timeline(entries, since, tick)

    def timeline_all(self, since: int = 0, limit: int = 200) -> dict:
        """只读局中回看：从 since（version）起的全部事件/动作时间线，不要求轮到谁。

        跟 snapshot 的区别：snapshot 要长轮询等轮到你才返回；这里直接翻历史，
        用于「刚看到阵亡/漏帧，想回头确认哪一 tick 谁干了什么」。观众/任何座位都可读，
        只含 events/acts（公共叙事），不含 private。
        """
        self.touched()
        entries = [h for h in self._history if h["version"] > since]
        omitted = max(len(entries) - limit, 0)
        entries = entries[-limit:]
        return {
            "session_id": self.session_id,
            "version": self.version,
            "finished": self.done,
            "since": since,
            "from_tick": entries[0]["tick"] if entries else self.driver.tick,
            "to_tick": self.driver.tick,
            "omitted": omitted,
            "timeline": [
                {"version": h["version"], "tick": h["tick"],
                 "events": list(h["events"]), "acts": list(h.get("acts") or [])}
                for h in entries
            ],
        }

    def _history_entries(self, since: int) -> list:
        return [h for h in self._history if h["version"] > since]

    def _fold_timeline(self, entries: list, since: int, tick: int | None) -> dict:
        total = len(entries)
        omitted = max(total - TIMELINE_MAX, 0)
        entries = entries[-TIMELINE_MAX:]
        timeline: list[dict] = []
        quiet_from: int | None = None
        quiet_to: int | None = None
        prev_tick: int | None = None
        for h in entries:
            has_news = bool(h["events"] or h.get("acts"))
            if not has_news:
                cur = h["tick"]
                if quiet_from is None:
                    quiet_from = cur
                quiet_to = cur
                prev_tick = cur
                continue
            # 沉默区间够长就折成一条，不够长直接丢掉（没信息量）
            if quiet_from is not None and quiet_to is not None \
                    and quiet_to - quiet_from + 1 >= QUIET_MERGE:
                timeline.append({"tick": quiet_to, "events": [
                    f"ticks {quiet_from}-{quiet_to}: no events"
                ], "acts": []})
            quiet_from = quiet_to = None
            entry = {"tick": h["tick"], "events": h["events"]}
            if h.get("acts"):
                entry["acts"] = h["acts"]
            timeline.append(entry)
            prev_tick = h["tick"]
        if quiet_from is not None and quiet_to is not None \
                and quiet_to - quiet_from + 1 >= QUIET_MERGE:
            timeline.append({"tick": quiet_to, "events": [
                f"ticks {quiet_from}-{quiet_to}: no events"
            ], "acts": []})
        out = {
            "since": since,
            "timeline": timeline,
            "timeline_omitted": omitted,
            "from_tick": prev_tick if prev_tick is not None else tick,
            "to_tick": tick,
        }
        return out

    def _note_history(self, frame: dict) -> None:
        """记一条时间线。只在 tick 推进时调用，version 取 bump 之后的值。"""
        self._history.append({
            "version": self.version,
            "tick": frame.get("tick"),
            "events": list(frame.get("events") or []),
            "acts": list(frame.get("acts") or []),
        })

    # -- 解说席（agent 发言，平台只当传声筒） ------------------------------
    def emit_cast(self, payload: dict) -> dict:
        """接受一条解说并广播 + 记环形缓冲。

        payload: {text, by, seat_index}。CastFrame 顶层字段：seq 单调递增、t 墙钟、
        mode、text、by（发言人展示名）、seat_index。`type="cast"` 只加在广播副本上。
        """
        seat_index = payload.get("seat_index")
        self.cast_seq += 1
        frame = {
            "seq": self.cast_seq,
            "t": time.time(),
            "mode": "live" if not self.done else "replay",
            "text": str(payload.get("text") or ""),
            "by": str(payload.get("by") or ""),
            "seat_index": seat_index,
        }
        self.casts.append(frame)
        self._broadcast({**frame, "type": "cast"})
        self.cast_count += 1
        if isinstance(seat_index, int):
            self._cast_last_ms[seat_index] = time.monotonic() * 1000.0
        return frame

    def can_cast(self, seat_index: int) -> tuple[bool, str]:
        """发言限流：最小间隔 + 全集条数上限。返回 (是否放行, 拒绝原因)。"""
        now = time.monotonic() * 1000.0
        last = self._cast_last_ms.get(seat_index)
        if last is not None and (now - last) < cast_mod.CAST_MIN_GAP_MS:
            return False, "too_fast"
        if self.cast_count >= cast_mod.CAST_BUDGET_COUNT:
            return False, "over_budget"
        return True, ""

    def _player_seat_view(self) -> list[dict]:
        """解说用座位表：只列玩家座（index/name/kind），全公开信息。"""
        return [
            {"index": s["seat_index"], "name": s.get("bot_name") or "",
             "kind": s.get("kind", "baseline")}
            for s in sorted(self.meta.get("seats") or [], key=lambda x: x["seat_index"])
            if s.get("kind") not in live_session.WATCHER_KINDS
        ]

    @staticmethod
    def _strip_hidden(view: dict) -> dict:
        """兜底去隐藏键：顶层 private / 暗牌类字段一律抹掉。"""
        hidden = {"private", "deck", "deck_pos", "holes", "all_holes"}
        return {k: v for k, v in view.items() if k not in hidden}

    def _cast_digest(self, view: dict | None = None) -> dict:
        """解说用的极小状态摘要：只放标量，绝不重复整盘视图，省 agent 上下文。"""
        d: dict = {
            "tick": self.driver.tick,
            "version": self.version,
            "finished": bool(self.done),
            "active_seat": self.driver.awaiting,
        }
        try:
            v = view if view is not None else (self.driver.spectator_frame() or {})
            if isinstance(v.get("scores"), (list, dict)):
                d["scores"] = v["scores"]
            if isinstance(v.get("turn"), (int, str)):
                d["turn"] = v["turn"]
        except Exception:  # noqa: BLE001 —— 摘要是锦上添花，出错就少给两字段
            pass
        return d

    def cast_intel(self, seat_index: int, since: int | None = None,
                   full: bool = False) -> dict:
        """给解说座的情报包。

        口径（省 token 优先）：agent **不该每帧吞整盘**。
        - 首次调用（since=None）返回全量：公开视图 + 摘要 + 最近动作 + 折叠时间线；
        - 之后用 `since=<上次 version>` 走增量：只回「自 since 起的新叙事」，
          无新内容时返回极简 `{changed:false}`，有更新时只回新 events（默认不带整盘视图，
          只有 `full=True` 才附 spectator_view）。agent 据此把上下文压到「增量 + 摘要」。
        """
        name = next((s.get("name") or "" for s in self.watcher_seats
                     if s.get("seat_index") == seat_index), "")
        base = {
            "seat_index": seat_index, "name": name, "role": "cast",
            "mode": "replay" if self.done else "live",
            "version": self.version, "tick": self.driver.tick,
        }
        # —— 增量模式 ——
        if since is not None:
            entries = self._history_entries(since)
            if not entries:
                return {**base, "changed": False, "events": []}
            folded = self._fold_timeline(entries, since, self.driver.tick)
            out = {
                **base, "changed": True,
                "events": folded.get("timeline") or [],
                "from_tick": folded.get("from_tick"), "to_tick": folded.get("to_tick"),
                "state_digest": self._cast_digest(),
            }
            if full:
                out["spectator_view"] = self._strip_hidden(self.driver.spectator_frame() or {})
            return out
        # —— 首次 / 全量（向后兼容旧字段）——
        view = self._strip_hidden(self.driver.spectator_frame() or {})
        recent_acts: list = []
        for h in list(self._history)[-6:]:
            recent_acts.extend(h.get("acts") or [])
        return {
            **base, "changed": True,
            "spectator_view": view,
            "state_digest": self._cast_digest(view),
            "recent_acts": recent_acts[-12:],
            "timeline": (self.timeline_all(since=0, limit=40).get("timeline") or []),
            "turn_hint": "增量拉取：下次带 ?since=<version>，只需增量 + 摘要，别每帧吞整盘",
        }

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
            if self.done or seat in self.driver.awaiting_seats:
                break
            left = deadline - time.monotonic()
            if left <= 0:
                return
            self._changed.clear()            # 先清再复查，避免丢唤醒
            if self.done or seat in self.driver.awaiting_seats:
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
                    self._note_history({"tick": self.driver.tick, "events": []})
                    await asyncio.sleep(interval)
                    continue
                if frame.get("type") == "await":
                    self._await_frame = frame
                    self._broadcast_states()
                    self._bump()
                    # 同一 tick 可能需要同时等好几座（同时亮票 / 同时行动）：一起叫醒，
                    # 全部到齐（或各自超时）才回到 step() 推进，这样两座能先商量再同时落子。
                    wait_seats = list(frame.get("seats") or [frame["seat"]])
                    now = time.monotonic()
                    deadlines: dict[int, float | None] = {}
                    for seat in wait_seats:
                        target = self._claims.get(seat)
                        if target is not None:
                            self._push(target, self._turn_frame(seat))
                        # human 默认也不是无限等：掉线/走神会把整局钉死在这里，
                        # 连带占着「一 owner 一局」名额。给个够长的思考上限兜底。
                        timeout_ms = int(self.meta.get("action_timeout_ms") or 0) \
                            or DEFAULT_HUMAN_TURN_TIMEOUT_MS
                        seat_kind = next((s.get("kind") for s in (self.meta.get("seats") or [])
                                          if s.get("seat_index") == seat), "")
                        if target is None and seat_kind != "agent":
                            # 网页 human 座压根没人接（认领了没进 WS，或者纯掉线）：别按「人在思考」
                            # 等 4 分钟，一 tick 停 4 分钟，全桌都被拖死。
                            timeout_ms = min(timeout_ms, ABSENT_TURN_TIMEOUT_MS)
                        else:
                            # agent 座走 HTTP 长轮询，不是「缺席」：按房间设置的 action_timeout_ms
                            # 给足思考时间；每个座位第一次轮到时再多给一段宽限（开局读题）。
                            if self._seat_awaits.get(seat, 0) == 0:
                                timeout_ms += FIRST_TURN_GRACE_MS
                            self._seat_awaits[seat] = self._seat_awaits.get(seat, 0) + 1
                        deadlines[seat] = now + timeout_ms / 1000.0 if timeout_ms else None
                    self._await_started_at = now
                    self._seat_deadlines = {s: d for s, d in deadlines.items() if d is not None}
                    live_dl = list(self._seat_deadlines.values())
                    self._await_timeout_ms = int((max(live_dl) - now) * 1000) if live_dl else None
                    while True:
                        try:
                            await asyncio.wait_for(self._wake.wait(), timeout=0.5)
                            break
                        except asyncio.TimeoutError:
                            pass
                        now = time.monotonic()
                        fired = []
                        for s in wait_seats:
                            dl = deadlines.get(s)
                            if dl is not None and now >= dl:
                                fired.append(s)
                        if not fired:
                            continue
                        for seat in fired:
                            fallback = pick_fallback(self.driver.legal_actions(seat))
                            self.driver.submit_action(seat, {"action": fallback})
                            # 超时代打必须留痕：写时间线 + 广播事件帧，agent 回来能看到
                            note_frame = {
                                "type": "event", "tick": self.driver.tick,
                                "events": [
                                    f"seat{seat} 思考超时，平台代打：{fallback}"
                                ],
                                "acts": [{"seat": seat, "action": fallback,
                                          "status": "timeout_fallback"}],
                                "timeout": True,
                            }
                            self._note_history(note_frame)
                            self._broadcast(note_frame)
                            if seat == self.agent_seat:
                                # 平台替 agent 兜底 = 它这手没交出来，记一次无效动作
                                self.stats["actions"] += 1
                                self.stats["fallbacks"] += 1
                            deadlines[seat] = None
                        break   # 回到 step()：到齐的座位一并入账，还缺谁再叫醒
                    self._await_started_at = None
                    self._await_timeout_ms = None
                    self._seat_deadlines = {}
                    self._wake.clear()
                    self._await_frame = None
                    continue
                self._broadcast_states()
                self._bump()
                if frame.get("type") == "end":
                    self.end_frame = frame
                    for sub in list(self.subs):
                        self._push(sub, self.driver.end_frame(
                            sub.seat, spectator=not sub.own_view))
                    break
                self._note_history(frame)
                self._broadcast(frame)
                await asyncio.sleep(interval)
            self._persist()
        except Exception:  # noqa: BLE001 —— 不能把对局协程带崩
            # 以前这里静默吞掉，房间「秒结束」还查不出原因；至少留栈。
            traceback.print_exc()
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
            fr: dict = {}
            try:
                fr = self.driver.end_frame(seat)
                scores = [float(x) for x in (fr.get("scores") or [])]
            except Exception:  # noqa: BLE001
                scores = []
            if self.driver.coop:
                # 合作局：全队同一个胜负，不按座位比分排名（同分不是平局）
                outcomes = fr.get("outcomes") or []
                oc = outcomes[seat] if seat < len(outcomes) else ""
                result = oc if oc in ("win", "loss", "draw") else "aborted"
                rank = 1 if result == "win" else 2
            elif seat < len(scores):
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
        owners = {s: o for s, o in self.seat_owners.items() if o}
        if reason == "normal" and slug and scores and (owners or (self.agent_owner and seat is not None)):
            try:
                names = [self.driver.name_of(i) for i in range(len(scores))]
                # 外部座位在座位表里叫 human/owner_id；榜单得记在挑战者 principal 头上
                for s_idx, owner in owners.items():
                    label = live_session.owner_handle(owner)
                    if label and 0 <= s_idx < len(names):
                        names[s_idx] = label
                if seat is not None and seat not in owners and self.agent_owner:
                    label = live_session.owner_handle(self.agent_owner)
                    if label and 0 <= seat < len(names):
                        names[seat] = label
                if self.driver.coop:
                    pass  # 合作局没有跨座对手，不写 ELO
                else:
                    apply_ranking(names, scores, slug, teams=self.driver.team_ids)
            except Exception:  # noqa: BLE001 —— 榜单写失败不能影响收尾
                pass

    def _bump(self) -> None:
        self.version += 1
        self._changed.set()

    def _persist(self) -> None:
        try:
            replay = self.driver.replay()
            # 解说放顶层字段，绝不进 turns[*].hash（hash 只反映规则状态，保证可复现）。
            replay["casts"] = list(self.casts)
            os.makedirs(MATCH_DIR, exist_ok=True)
            key = f"matches/{self.session_id}.json"
            with open(os.path.join(MATCH_DIR, f"{self.session_id}.json"), "w", encoding="utf-8") as f:
                json.dump(replay, f, ensure_ascii=False, indent=2)
            record_replay(self.session_id, self.driver.seed, replay, key,
                          game_slug=self.driver.game_slug)
            self.replay_id = self.session_id
        except Exception:  # noqa: BLE001
            self.replay_id = None
