"""T2-3 自检：三档握手完整 + 强弱可区分（tier2 > tier1 > tier0）。

`uv run python selftest_baselines.py`
"""
import random

from arena_engine import GridFood
from baseline_bots import BOTS


def play(handler_a, handler_b, seed: int) -> tuple[int, int, int]:
    """跑一局 A(seat0) vs B(seat1)，返回 (A胜, B胜, 平)。"""
    game = GridFood()
    state = game.init(seed, {"size": 8, "max_ticks": 200, "food": 16}, 2)
    rng = random.Random(seed)
    while not game.is_terminal(state):
        actions = []
        for seat, h in enumerate((handler_a, handler_b)):
            obs = game.observe(state, seat)
            obs["deadline_ms"] = 50
            actions.append(h(obs))
        state = game.step(state, actions)
    r = game.result(state)
    s0, s1 = r["scores"]
    if s0 > s1:
        return 1, 0, 0
    if s1 > s0:
        return 0, 1, 0
    return 0, 0, 1


def battle(winner, loser, n: int = 30) -> tuple[int, int, int]:
    w = l = d = 0
    for i in range(n):
        a, b, dr = play(BOTS[winner], BOTS[loser], 1000 + i)
        w += a; l += b; d += dr
    return w, l, d


def main() -> None:
    # 握手：三档都能 health/reset/act
    for name, h in BOTS.items():
        obs = {
            "tick": 0, "you": {"seat": 0, "pos": [0, 0], "score": 0},
            "visible": {"food": [[2, 2]], "players": [{"seat": 0, "pos": [0, 0], "score": 0}, {"seat": 1, "pos": [7, 7], "score": 0}]},
            "legal_actions": ["N", "E", "STAY"], "deadline_ms": 50,
        }
        out = h(obs)
        assert out["action"] in obs["legal_actions"], (name, out)
        print(f"{name}: handshake ok -> {out['action']}")

    # 强弱：tier2 / tier1 都应明显赢 tier0；tier2 应占优 tier1
    w20, l20, d20 = battle("tier2_heuristic", "tier0_random")
    w10, l10, d10 = battle("tier1_rule", "tier0_random")
    w21, l21, d21 = battle("tier2_heuristic", "tier1_rule")
    print(f"tier2 vs tier0: 胜 {w20} 负 {l20} 平 {d20}")
    print(f"tier1 vs tier0: 胜 {w10} 负 {l10} 平 {d10}")
    print(f"tier2 vs tier1: 胜 {w21} 负 {l21} 平 {d21}")
    assert w20 > l20, "tier2 应明显强于 tier0"
    assert w10 > l10, "tier1 应强于 tier0"
    assert w21 > l21, "tier2 应占优 tier1"
    print("OK: 三档握手完整，强弱 tier2 > tier1 > tier0")


if __name__ == "__main__":
    main()
