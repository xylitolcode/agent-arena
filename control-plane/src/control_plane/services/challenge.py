"""挑战服务：选基线档位，调 runner 跑一局，落盘 replay，返回结果。

M3 不落 ELO，只打通发起-跑局-返回；容器 backend 由 MatchSandbox 预留。
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from arena_engine import GridFood
from arena_runner import InProcessBotClient, Seat, run_match, write_replay
from baseline_bots import BOTS

from .ladder import apply_result
from .anticheat import scan_records
from .replay_store import record_replay

CONFIG = {"size": 8, "max_ticks": 200, "food": 16, "game_version": "1.0.0"}
# 项目根/control-plane/matches（services -> control_plane -> src -> 根）
MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))


def _seat(name: str, kind: str) -> Seat:
    return Seat(InProcessBotClient(BOTS[name]), name=name, kind=kind)


def challenge(baseline: str, opponent: str = "tier0_random",
              affect_ladder: bool = False, seed: int | None = None) -> dict:
    if baseline not in BOTS:
        raise ValueError(f"未知基线档位: {baseline}")
    if opponent not in BOTS:
        raise ValueError(f"未知对手档位: {opponent}")

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    match_id = uuid.uuid4().hex[:12]

    seats = [
        _seat(baseline, "user"),
        _seat(opponent, "baseline"),
    ]
    result = run_match(GridFood(), seed, CONFIG, seats, deadline_ms=50)

    os.makedirs(MATCH_DIR, exist_ok=True)
    replay_key = f"matches/{match_id}.json"
    write_replay(result.replay, os.path.join(MATCH_DIR, f"{match_id}.json"))
    record_replay(match_id, seed, result.replay, replay_key)
    # 反作弊检测：扫描非法动作/非法率，越阈自动落 pending flag
    scan_records(match_id, result.replay["turns"])

    # 由比分推 seat0(baseline) 得分：胜1 / 平0.5 / 负0
    s0, s1 = result.result["scores"]
    score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)

    rating = None
    if affect_ladder:
        rating = apply_result(baseline, opponent, score_a)

    return {
        "match_id": match_id,
        "seed": seed,
        "affect_ladder": affect_ladder,
        "scores": result.result["scores"],
        "outcomes": result.outcomes,
        "replay_key": replay_key,
        "turns": len(result.replay["turns"]),
        "rating": rating,
    }
