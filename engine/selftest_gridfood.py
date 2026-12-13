"""T2-1 自检：内核可复现、终局结算。直接 `uv run python selftest_gridfood.py`。"""
import random

from arena_engine import ACTIONS, GridFood


def run_once(seed: int):
    game = GridFood()
    state = game.init(seed, {"size": 8, "max_ticks": 200, "food": 16}, 2)
    rng = random.Random(seed)
    hashes = [game.hash(state)]
    while not game.is_terminal(state):
        actions = [{"action": rng.choice(ACTIONS)} for _ in range(2)]
        state = game.step(state, actions)
        hashes.append(game.hash(state))
    return game.result(state), hashes


def main() -> None:
    # 可复现：同 seed 两次跑，结果与每回合 hash 序列必须完全一致
    r1, h1 = run_once(8675309)
    r2, h2 = run_once(8675309)
    assert r1 == r2, f"结果不一致: {r1} != {r2}"
    assert h1 == h2, "hash 序列不一致"

    # 不同 seed 通常不同（不强求，但打印）
    r3, _ = run_once(1)

    print("result:", r1)
    print("final_hash:", h1[-1])
    print("seed1 result:", r3)
    print("OK: 可复现，结果与 hash 序列两次一致")


if __name__ == "__main__":
    main()
