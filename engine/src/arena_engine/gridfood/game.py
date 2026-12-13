"""网格抢食游戏：完全信息、1v1、回合同时移动、吃豆计分、固定 tick 结束。"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

from ..kernel import GameKernel

ACTIONS = ("N", "S", "E", "W", "STAY")
_DELTA = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0), "STAY": (0, 0)}


@dataclass(frozen=True)
class GridState:
    size: int
    tick: int
    max_ticks: int
    food: frozenset[tuple[int, int]]
    positions: tuple[tuple[int, int], ...]
    scores: tuple[int, int]


class GridFood(GameKernel):
    """最小完全信息 1v1 网格抢食，seed 可复现。"""

    def init(self, seed: int, config: dict, seats: int) -> GridState:
        size = int(config.get("size", 8))
        max_ticks = int(config.get("max_ticks", 200))
        food_count = int(config.get("food", size * size // 4))

        rng = random.Random(seed)
        cells = [(x, y) for y in range(size) for x in range(size)]
        # 避开两个初始角
        starts = [(0, 0), (size - 1, size - 1)]
        pool = [c for c in cells if c not in starts]
        food = frozenset(rng.sample(pool, min(food_count, len(pool))))

        return GridState(
            size=size,
            tick=0,
            max_ticks=max_ticks,
            food=food,
            positions=tuple(starts[:seats]),
            scores=(0,) * seats,
        )

    def observe(self, state: GridState, seat: int) -> dict:
        legal = [a for a in ACTIONS if self._in_bounds(state, seat, a)]
        return {
            "tick": state.tick,
            "you": {"seat": seat, "pos": list(state.positions[seat]), "score": state.scores[seat]},
            "visible": {
                "food": [list(p) for p in sorted(state.food)],
                "players": [{"seat": i, "pos": list(p), "score": s} for i, (p, s) in enumerate(zip(state.positions, state.scores))],
            },
            "legal_actions": legal,
        }

    def step(self, state: GridState, actions: list[dict]) -> GridState:
        new_positions = []
        eaten = set(state.food)
        new_scores = list(state.scores)

        for seat, act in enumerate(actions):
            name = act.get("action", "STAY")
            nx, ny = self._move(state, seat, name)
            new_positions.append((nx, ny))
            if (nx, ny) in eaten:
                eaten.discard((nx, ny))
                new_scores[seat] += 1

        return GridState(
            size=state.size,
            tick=state.tick + 1,
            max_ticks=state.max_ticks,
            food=frozenset(eaten),
            positions=tuple(new_positions),
            scores=tuple(new_scores),
        )

    def result(self, state: GridState) -> dict:
        s0, s1 = state.scores[0], state.scores[1]
        if s0 > s1:
            outcome = "win"
        elif s1 > s0:
            outcome = "loss"
        else:
            outcome = "draw"
        return {"scores": [s0, s1], "outcome": outcome}

    def is_terminal(self, state: GridState) -> bool:
        return state.tick >= state.max_ticks or not state.food

    def hash(self, state: GridState) -> str:
        payload = (
            state.size, state.tick, state.max_ticks,
            sorted(state.food), state.positions, state.scores,
        )
        raw = repr(payload).encode()
        return hashlib.sha256(raw).hexdigest()[:16]

    # --- helpers ---
    def _move(self, state: GridState, seat: int, name: str) -> tuple[int, int]:
        x, y = state.positions[seat]
        dx, dy = _DELTA.get(name, (0, 0))
        nx, ny = x + dx, y + dy
        if 0 <= nx < state.size and 0 <= ny < state.size:
            return nx, ny
        return x, y  # 撞墙留原地

    def _in_bounds(self, state: GridState, seat: int, name: str) -> bool:
        x, y = state.positions[seat]
        dx, dy = _DELTA[name]
        nx, ny = x + dx, y + dy
        return 0 <= nx < state.size and 0 <= ny < state.size
