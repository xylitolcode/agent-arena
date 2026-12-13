"""T2-4 demo：本地跑一局 tier2 vs tier0，落盘 replay.json，并校验同 seed 可复现。

`uv run python run_demo.py`
"""
import os

from arena_engine import GridFood
from arena_runner import InProcessBotClient, Seat, run_match, write_replay
from baseline_bots import BOTS

CONFIG = {"size": 8, "max_ticks": 200, "food": 16, "game_version": "1.0.0"}
SEED = 8675309


def build_seats() -> list[Seat]:
    return [
        Seat(InProcessBotClient(BOTS["tier2_heuristic"]), name="tier2_heuristic", kind="baseline"),
        Seat(InProcessBotClient(BOTS["tier0_random"]), name="tier0_random", kind="baseline"),
    ]


def main() -> None:
    game = GridFood()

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
