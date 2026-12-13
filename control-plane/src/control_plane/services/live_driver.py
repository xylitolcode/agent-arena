"""可步进对局驱动器：把 run_match 的阻塞循环拆成逐 tick 推进，供 WS 逐帧推送。

不阻塞整局；每步产出 state 帧，终局产出 end 帧。同 seed 复现。
帧格式对齐 docs/api/backend-api.md 第 6 节 M5 Live WS 草案。
"""
from __future__ import annotations

import time

from arena_engine import GridFood
from arena_runner import InProcessBotClient, Seat, is_legal
from baseline_bots import BOTS

CONFIG = {"size": 8, "max_ticks": 200, "food": 16, "game_version": "1.0.0"}


class SteppedMatch:
    """持有引擎状态，逐步推进，产出 state/event/end 帧。"""

    def __init__(self, seed: int, seat_a: str, seat_b: str, config: dict | None = None,
                 deadline_ms: int = 50):
        self.seed = seed
        self.config = config or dict(CONFIG)
        self.deadline_ms = deadline_ms
        self.game = GridFood()
        self.seats = [
            Seat(InProcessBotClient(BOTS[seat_a]), name=seat_a, kind="baseline"),
            Seat(InProcessBotClient(BOTS[seat_b]), name=seat_b, kind="baseline"),
        ]
        self._state = None
        self._finished = False
        self._last_scores: tuple[int, int] = (0, 0)

    def start(self) -> None:
        self._state = self.game.init(self.seed, self.config, len(self.seats))
        for i, s in enumerate(self.seats):
            s.client.reset(self.seed, i)
        self._last_scores = tuple(self._state.scores)

    @property
    def finished(self) -> bool:
        return self._finished

    def state_frame(self) -> dict:
        """当前状态快照（tick/you/players/food）。"""
        obs = self.game.observe(self._state, 0)
        return {
            "type": "state",
            "tick": self._state.tick,
            "you": 0,
            "players": obs["visible"]["players"],
            "food": obs["visible"]["food"],
            "ts": int(time.time()),
        }

    def step(self) -> dict | None:
        """推进一个 tick。返回本步 event 帧；终局后再调返回 None。

        调用方先取 state_frame 推送，再 step 推 event；终局时返回 end 帧。
        """
        if self._finished or self._state is None:
            return None
        if self.game.is_terminal(self._state):
            self._finished = True
            return self.end_frame()

        actions, events = [], []
        for seat, s in enumerate(self.seats):
            obs = self.game.observe(self._state, seat)
            reply = s.client.act(obs, self.deadline_ms)
            action = reply.action
            if reply.status != "ok" or not is_legal(action, obs["legal_actions"]):
                action = {"action": "STAY"}
            actions.append(action)

        prev = self._last_scores
        self._state = self.game.step(self._state, actions)
        cur = tuple(self._state.scores)
        for i, (p, c) in enumerate(zip(prev, cur)):
            if c > p:
                events.append(f"seat{i} ate food")
        self._last_scores = cur

        if self.game.is_terminal(self._state):
            self._finished = True
            return self.end_frame()

        return {"type": "event", "tick": self._state.tick, "events": events} if events else None

    def end_frame(self) -> dict:
        result = self.game.result(self._state)
        s0, s1 = result["scores"]
        outcome = result["outcome"]
        outcomes = [
            outcome,
            "loss" if outcome == "win" else ("win" if outcome == "loss" else "draw"),
        ]
        return {
            "type": "end",
            "scores": [s0, s1],
            "outcomes": outcomes,
            "stop": "full_time",
        }
