"""五子棋本地冒烟：不依赖平台，直接驱动六方法 + 三档基线。

`python games/gomoku/selftest_gomoku.py`（或 `uv run python selftest_gomoku.py`）
校验：坐标编解码、同 seed 可复现、五连判胜、非法动作判负、封顶和棋、
基线 bot 全程动作合法、整局可跑完、指纹稳定。
"""
from __future__ import annotations

import random
import time

from bots import BOTS
from engine import Gomoku, format_action, parse_action

CFG = {"size": 15, "max_ticks": 225}


def run_script(game: Gomoku, state, names: list[str]):
    """按给出的一串代数坐标推进（每个 tick 一手，非当前手补 STAY）。"""
    for name in names:
        seat = state.turn
        acts = [{"action": "STAY"}, {"action": "STAY"}]
        acts[seat] = {"action": name}
        state = game.step(state, acts)
    return state


def main() -> None:
    game = Gomoku()

    # 1) 坐标编解码
    assert format_action(7, 7) == "H8"
    assert parse_action("h8", 15) == (7, 7)
    assert parse_action("P1", 15) is None
    assert parse_action("A16", 15) is None
    assert parse_action("STAY", 15) is None

    # 2) 同 seed / 同参数开局指纹一致
    a = game.init(2026, CFG, 2)
    b = game.init(2026, CFG, 2)
    assert game.hash(a) == game.hash(b), "同 seed 开局指纹应一致"
    assert a.turn == 0 and a.cells.count(-1) == 225

    # 3) 黑棋横向五连判胜，win_line 完整
    seq = ["A1", "A2", "B1", "B2", "C1", "C2", "D1", "D2", "E1"]
    s = run_script(game, a, seq)
    assert game.is_terminal(s) and s.winner == 0, (s.winner, s.tick)
    assert s.win_line == ((0, 0), (1, 0), (2, 0), (3, 0), (4, 0)), s.win_line
    assert game.result(s) == {"scores": [1, 0], "outcome": "win"}
    assert game.observe(s, 1)["visible"]["board"][0].startswith("BBBBB")

    # 4) 重复落子：当前手非法即判负，对手获胜
    s2 = run_script(game, a, ["A1", "A2", "A1"])
    assert s2.winner == 1 and s2.forfeit == 0 and s2.tick == 3, (s2.winner, s2.forfeit)
    assert game.result(s2) == {"scores": [0, 1], "outcome": "loss"}
    # 非当前手乱动被忽略，不判负
    acts = [{"action": "A1"}, {"action": "Z9"}]
    s3 = game.step(a, acts)
    assert s3.winner is None and s3.last_move == (0, 0) and s3.turn == 1

    # 5) 回合上限收口为和棋
    small = game.init(1, {"size": 5, "max_ticks": 3}, 2)
    s4 = run_script(game, small, ["A1", "A2", "B1"])
    assert game.is_terminal(s4) and s4.winner == -1, (s4.winner, s4.tick)
    assert game.result(s4) == {"scores": [0, 0], "outcome": "draw"}

    # 6) 三档基线整局对打：全程合法、能收口、指纹稳定
    pairs = [
        ("gomoku_minimax", "gomoku_greedy", 2026),
        ("gomoku_greedy", "gomoku_random", 7),
        ("gomoku_random", "gomoku_minimax", 42),
    ]
    worst_ms = 0.0
    for black, white, seed in pairs:
        state = game.init(seed, CFG, 2)
        rngs = [random.Random(seed), random.Random(seed + 1)]
        handlers = [BOTS[black], BOTS[white]]
        plies = 0
        while not game.is_terminal(state):
            acts = []
            for seat in (0, 1):
                obs = game.observe(state, seat)
                t0 = time.perf_counter()
                reply = handlers[seat](obs, rngs[seat])
                worst_ms = max(worst_ms, (time.perf_counter() - t0) * 1000)
                assert reply.get("action") in obs["legal_actions"], (
                    f"{black if seat == 0 else white} 动作 {reply} 不在合法集"
                )
                acts.append(reply)
            state = game.step(state, acts)
            plies += 1
            assert plies <= CFG["max_ticks"], "对局未在回合上限内收口"
        res = game.result(state)
        assert res["outcome"] in {"win", "loss", "draw"}
        # 同 seed 重放：动作序列由 seed 决定，逐步指纹必须一致
        replay = game.init(seed, CFG, 2)
        rngs2 = [random.Random(seed), random.Random(seed + 1)]
        while not game.is_terminal(replay):
            acts = [handlers[s](game.observe(replay, s), rngs2[s]) for s in (0, 1)]
            replay = game.step(replay, acts)
        assert game.hash(state) == game.hash(replay), f"{black}/{white} seed={seed} 重放指纹不一致"
        print(f"  {black:14s} vs {white:14s} seed={seed:<5d} plies={plies:3d} {res}")

    print(f"  worst single move: {worst_ms:.1f} ms")
    print("OK: 坐标编解码/seed 复现/五连判胜/非法判负/和棋收口/三档基线整局跑通")


if __name__ == "__main__":
    main()
