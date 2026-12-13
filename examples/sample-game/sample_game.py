"""【新游戏开发样板】一维赛道抢点 LinearGrab —— 不耦合平台，纯标准库。

这是给开发者照抄的示范，不是平台内置游戏：
  - 不要被 control-plane / engine 包 import，不要注册进 challenge。
  - 接入平台时，再让本类实现 arena_engine.GameKernel 的六个方法（鸭子类型已满足签名）。

玩法：2 名玩家在一条长度 N 的一维赛道上，每回合可选 L / R / STAY，
踩到随机撒布的奖励点得 1 分，奖励点被踩即消失；固定回合数结束，比分定胜负。
seed 相同则开局奖励与过程完全可复现。

六个方法就是平台薄内核契约（见 docs/guides/09）：
  init / observe / step / result / is_terminal / hash
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

ACTIONS = ("L", "R", "STAY")
_DELTA = {"L": -1, "R": 1, "STAY": 0}


@dataclass(frozen=True)
class LinearState:
    length: int
    tick: int
    max_ticks: int
    rewards: frozenset[int]
    positions: tuple[int, int]
    scores: tuple[int, int]


class LinearGrab:
    """最小双人回合制样板，演示六个内核方法怎么填。"""

    # --- 1) 开局：按 seed/config/seats 生成初始状态 ---
    def init(self, seed: int, config: dict, seats: int) -> LinearState:
        length = int(config.get("length", 10))
        max_ticks = int(config.get("max_ticks", 30))
        reward_count = int(config.get("rewards", length // 2))

        rng = random.Random(seed)
        starts = (0, length - 1)
        pool = [i for i in range(length) if i not in starts]
        rewards = frozenset(rng.sample(pool, min(reward_count, len(pool))))

        return LinearState(
            length=length,
            tick=0,
            max_ticks=max_ticks,
            rewards=rewards,
            positions=starts[:seats],
            scores=(0,) * seats,
        )

    # --- 2) 观察：按座位裁剪的可见状态（这里完全信息，原样给） ---
    def observe(self, state: LinearState, seat: int) -> dict:
        legal = [a for a in ACTIONS if self._legal(state, seat, a)]
        return {
            "tick": state.tick,
            "you": {"seat": seat, "pos": state.positions[seat], "score": state.scores[seat]},
            "visible": {
                "rewards": sorted(state.rewards),
                "players": [
                    {"seat": i, "pos": p, "score": s}
                    for i, (p, s) in enumerate(zip(state.positions, state.scores))
                ],
            },
            "legal_actions": legal,
        }

    # --- 3) 推进一回合：收 actions=[{action}, ...]，返回新状态（frozen） ---
    def step(self, state: LinearState, actions: list[dict]) -> LinearState:
        new_positions, new_scores = [], list(state.scores)
        rewards_left = set(state.rewards)

        for seat, act in enumerate(actions):
            name = act.get("action", "STAY")
            nx = self._move(state, seat, name)
            new_positions.append(nx)
            if nx in rewards_left:
                rewards_left.discard(nx)
                new_scores[seat] += 1

        return LinearState(
            length=state.length,
            tick=state.tick + 1,
            max_ticks=state.max_ticks,
            rewards=frozenset(rewards_left),
            positions=tuple(new_positions),
            scores=tuple(new_scores),
        )

    # --- 4) 结算：{scores, outcome}，outcome 给 seat0 视角 ---
    def result(self, state: LinearState) -> dict:
        s0, s1 = state.scores[0], state.scores[1]
        outcome = "win" if s0 > s1 else ("loss" if s1 > s0 else "draw")
        return {"scores": [s0, s1], "outcome": outcome}

    # --- 5) 终局判定 ---
    def is_terminal(self, state: LinearState) -> bool:
        return state.tick >= state.max_ticks or not state.rewards

    # --- 6) 状态指纹：参与回放可复现校验，必须覆盖影响局面的全部字段 ---
    def hash(self, state: LinearState) -> str:
        payload = (state.length, state.tick, state.max_ticks,
                    sorted(state.rewards), state.positions, state.scores)
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # --- 私有辅助，游戏自己的规则，平台不关心 ---
    def _move(self, state: LinearState, seat: int, name: str) -> int:
        nxt = state.positions[seat] + _DELTA.get(name, 0)
        return nxt if 0 <= nxt < state.length else state.positions[seat]

    def _legal(self, state: LinearState, seat: int, name: str) -> bool:
        nxt = state.positions[seat] + _DELTA[name]
        return 0 <= nxt < state.length
