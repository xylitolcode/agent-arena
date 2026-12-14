"""T2-4 demo：本地跑一局 grid-forage 的 tier2 vs tier0，落盘 replay.json，并校验同 seed 可复现。

`uv run python run_demo.py`

内核与基线都从游戏包 `games/grid-forage/` 里按文件路径加载——引擎包与 runner
都不内置任何一款游戏，demo 只是演示 `run_match` 怎么用。
"""
import importlib.util
import json
import os
import sys

from arena_runner import InProcessBotClient, Seat, run_match, write_replay

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "games", "grid-forage")
CONFIG = {"size": 8, "max_ticks": 200, "food": 16, "game_version": "1.0.0"}
SEED = 8675309


def _load(module_name: str):
    """按文件路径加载游戏包内模块（命名空间隔离，不污染 sys.path）。"""
    path = os.path.join(PKG, f"{module_name}.py")
    spec = importlib.util.spec_from_file_location(f"_demo_{module_name}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def build_seats() -> list[Seat]:
    bots = _load("bots").BOTS
    return [
        Seat(InProcessBotClient(bots["tier2_heuristic"]), name="tier2_heuristic", kind="baseline"),
        Seat(InProcessBotClient(bots["tier0_random"]), name="tier0_random", kind="baseline"),
    ]


def main() -> None:
    game = _load("engine").GridFood()

    def play():
        return run_match(game, SEED, CONFIG, build_seats(), deadline_ms=50)

    m1 = play()
    m2 = play()

    # 可复现：同 seed 两次结果与每回合 hash 序列一致
    assert m1.result == m2.result, f"结果不一致 {m1.result} != {m2.result}"
    h1 = [t["hash"] for t in m1.replay["turns"]]
    h2 = [t["hash"] for t in m2.replay["turns"]]
    assert h1 == h2, "hash 序列不一致"

    out_dir = os.path.join(os.path.dirname(__file__), "artifacts")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "replay_demo.json")
    write_replay(m1.replay, out_path)

    print("result:", m1.result)
    print("outcomes:", m1.outcomes)
    print("turns:", len(m1.replay["turns"]))
    print("replay ->", out_path)
    print("OK: 本地对局跑通，replay 落盘，同 seed 可复现")


if __name__ == "__main__":
    main()
