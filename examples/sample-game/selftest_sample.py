"""样板游戏本地冒烟：不依赖平台，直接驱动六方法跑一局。

`python examples/sample-game/selftest_sample.py`（或进入该目录 `uv run python selftest_sample.py`）
校验：开局 seed 可复现、回合推进、终局结算、指纹稳定。
"""
from sample_game import LinearGrab


def main() -> None:
    game = LinearGrab()
    cfg = {"length": 10, "max_ticks": 30, "rewards": 5}

    # seed 复现：同 seed 两次开局状态指纹必须一致
    s_a = game.init(42, cfg, 2)
    s_b = game.init(42, cfg, 2)
    assert game.hash(s_a) == game.hash(s_b), "同 seed 开局指纹应相同"

    state = s_a
    ticks = 0
    while not game.is_terminal(state):
        # 模拟两个 bot：随便挑一个合法动作
        acts = []
        for seat in (0, 1):
            obs = game.observe(state, seat)
            acts.append({"action": obs["legal_actions"][0]})
        state = game.step(state, acts)
        ticks += 1

    res = game.result(state)
    assert "scores" in res and "outcome" in res
    assert ticks <= cfg["max_ticks"]
    assert game.is_terminal(state)

    print("ticks:", ticks, "result:", res, "hash:", game.hash(state))
    print("OK: 样板游戏六方法跑通，seed 可复现，终局结算正常")


if __name__ == "__main__":
    main()
