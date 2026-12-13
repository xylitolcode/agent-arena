"""可步进对局驱动器：把 run_match 的阻塞循环拆成逐 tick 推进，供 WS 逐帧推送。

不阻塞整局；每步产出 state 帧，终局产出 end 帧。同 seed 复现。
按 game_slug 从 manifest 装载内核 / default_config / builtins handler，
state 帧把 observe()["visible"] 里前端认识的键（players/food/board/last_move/
win_line/turn/size）原样透传，grid-forage 与 gomoku 共用同一条链路。
帧格式对齐 docs/api/backend-api.md 第 6 节 M5 Live WS 草案。
"""
from __future__ import annotations

import time

from arena_runner import InProcessBotClient, Seat, is_legal
from baseline_bots import BOTS

from ..plugins import registry
from ..plugins.kernel_loader import load_builtin_handler, load_game

# 前端 state 帧透传的白名单：只认这些键，避免把座位私有字段漏出去。
_VISIBLE_KEYS = ("players", "food", "board", "size", "turn", "last_move", "win_line", "winner")


def _resolve_handler(slug: str, bot_id: str):
    """先按 manifest builtins 反射 handler，找不到回退进程内 BOTS（grid-forage 兼容）。"""
    m = registry.get_manifest(slug)
    if m is not None:
        for b in m.backend.builtins:
            if b.id == bot_id and b.handler:
                return load_builtin_handler(b.handler, slug)
    if slug == "grid-forage" and bot_id in BOTS:
        return BOTS[bot_id]
    raise ValueError(f"未知对手档位: {bot_id}（游戏 {slug}）")


class SteppedMatch:
    """持有引擎状态，逐步推进，产出 state/event/end 帧。"""

    def __init__(self, seed: int, seat_a: str, seat_b: str, config: dict | None = None,
                 deadline_ms: int = 50, game_slug: str = "grid-forage"):
        self.seed = seed
        self.game_slug = game_slug
        self.deadline_ms = deadline_ms
        self.game, default_cfg = load_game(game_slug)
        self.config = dict(default_cfg)
        if config:
            self.config.update(config)
        self.seats = [
            Seat(InProcessBotClient(_resolve_handler(game_slug, seat_a)), name=seat_a, kind="baseline"),
            Seat(InProcessBotClient(_resolve_handler(game_slug, seat_b)), name=seat_b, kind="baseline"),
        ]
        self._state = None
        self._finished = False
        self._last_visible: dict = {}
        # 逐步记 turn，终局拼成和 run_match 同构的回放
        self._turns: list[dict] = []

    def start(self) -> None:
        self._state = self.game.init(self.seed, self.config, len(self.seats))
        for i, s in enumerate(self.seats):
            s.client.reset(self.seed, i)
        self._last_visible = self._visible(0)

    @property
    def finished(self) -> bool:
        return self._finished

    def _visible(self, seat: int = 0) -> dict:
        return self.game.observe(self._state, seat).get("visible") or {}

    def state_frame(self) -> dict:
        """当前状态快照：白名单透传 visible，兼容 grid2d 与 gomoku 等棋盘。"""
        visible = self._visible(0)
        frame = {"type": "state", "tick": self._state.tick, "you": 0, "ts": int(time.time())}
        for key in _VISIBLE_KEYS:
            if key in visible:
                frame[key] = visible[key]
        frame.setdefault("players", [])
        frame.setdefault("food", [])
        return frame

    def step(self) -> dict | None:
        """推进一个 tick。返回本步 event 帧；终局后再调返回 None。

        调用方先取 state_frame 推送，再 step 推 event；终局时返回 end 帧。
        """
        if self._finished or self._state is None:
            return None
        if self.game.is_terminal(self._state):
            self._finished = True
            return self.end_frame()

        prev = self._last_visible
        prev_turn = prev.get("turn")
        actions = []
        records = []
        obs_frames = []
        for seat, s in enumerate(self.seats):
            obs = self.game.observe(self._state, seat)
            reply = s.client.act(obs, self.deadline_ms)
            action = reply.action
            status = reply.status
            if status != "ok" or not is_legal(action, obs["legal_actions"]):
                action = {"action": "STAY"}
                if status == "ok":
                    status = "illegal"
            actions.append(action)
            records.append({"seat": seat, "status": status, "action": action})
            obs_frames.append({"seat": seat, "visible": obs.get("visible", {})})

        self._turns.append({
            "t": self._state.tick,
            "obs": obs_frames,
            "actions": records,
            "events": [],
            "hash": self.game.hash(self._state),
        })

        self._state = self.game.step(self._state, actions)
        cur = self._visible(0)
        self._last_visible = cur

        events: list[str] = []
        # 计分类游戏（grid-forage）：有 food 且分数上涨即事件；gomoku 的 food 恒为空
        if cur.get("food") or prev.get("food"):
            for i, (p, c) in enumerate(zip(prev.get("players") or [], cur.get("players") or [])):
                if (c.get("score") or 0) > (p.get("score") or 0):
                    events.append(f"seat{i} ate food")
        # 落子类游戏（gomoku）：last_move 变化即事件
        if cur.get("last_move") != prev.get("last_move") and cur.get("last_move") is not None:
            mover = prev_turn if prev_turn is not None else 0
            events.append(f"seat{mover} plays {actions[mover].get('action')}")
        if cur.get("winner") is not None and prev.get("winner") is None:
            winner = cur["winner"]
            events.append("draw" if winner == -1 else f"seat{winner} wins")

        if self.game.is_terminal(self._state):
            self._finished = True
            return self.end_frame()

        return {"type": "event", "tick": self._state.tick, "events": events} if events else None

    def replay(self) -> dict:
        """把已推进的 turn 拼成 arena-replay 文档（结构与 run_match 一致，含终局帧）。"""
        result = self.game.result(self._state)
        n = len(self.seats)
        return {
            "format": "arena-replay",
            "version": 1,
            "gameVersion": self.config.get("game_version", "1.0.0"),
            "seed": self.seed,
            "config": {k: v for k, v in self.config.items() if k != "game_version"},
            "bots": [{"seat": i, "name": s.name, "kind": s.kind} for i, s in enumerate(self.seats)],
            "turns": self._turns,
            "final": {
                "t": self.state_frame()["tick"],
                "obs": [{"seat": i, "visible": self._visible(i)} for i in range(n)],
            },
            "results": {
                "scores": result["scores"],
                "stop": {"rule": "full_time", "turn": self._state.tick},
            },
        }

    def end_frame(self) -> dict:
        result = self.game.result(self._state)
        s0, s1 = result["scores"]
        outcome = result["outcome"]
        outcomes = [
            outcome,
            "loss" if outcome == "win" else ("win" if outcome == "loss" else "draw"),
        ]
        # 带上终局快照：最后一手、胜负线、终局棋盘要能渲染，不能只发比分。
        frame = self.state_frame()
        frame.update({
            "type": "end",
            "scores": [s0, s1],
            "outcomes": outcomes,
            "stop": "full_time",
        })
        return frame
