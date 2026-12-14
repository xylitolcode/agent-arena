"""挑战服务：选基线档位，调 runner 跑一局，落盘 replay，返回结果。

按 game_slug 从 manifest 装载内核 / default_config / builtins handler，
不再写死 GridFood 与 baseline_bots.BOTS；未知档位回退 BOTS（grid-forage 兼容）。
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from arena_runner import InProcessBotClient, Seat, run_match, write_replay
from baseline_bots import BOTS

from ..plugins import registry
from ..plugins.kernel_loader import load_builtin_handler, load_game
from .ladder import apply_result
from .anticheat import scan_records
from .replay_store import record_replay

# 项目根/control-plane/matches（services -> control_plane -> src -> 根）
MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))


def _handler(game_slug: str, name: str):
    """按 manifest builtins 反射 handler；找不到回退进程内 BOTS。"""
    m = registry.get_manifest(game_slug)
    if m is not None:
        for b in m.backend.builtins:
            if b.id == name and b.handler:
                return load_builtin_handler(b.handler, game_slug)
    if game_slug == "grid-forage" and name in BOTS:
        return BOTS[name]
    raise ValueError(f"未知基线档位: {name}（游戏 {game_slug}）")


def _seat(game_slug: str, name: str, kind: str) -> Seat:
    return Seat(InProcessBotClient(_handler(game_slug, name)), name=name, kind=kind)


def challenge(baseline: str, opponent: str = "tier0_random",
              affect_ladder: bool = False, seed: int | None = None,
              game_slug: str = "grid-forage") -> dict:
    if registry.get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    _handler(game_slug, baseline)
    _handler(game_slug, opponent)

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    match_id = uuid.uuid4().hex[:12]

    game, config = load_game(game_slug)
    seats = [
        _seat(game_slug, baseline, "user"),
        _seat(game_slug, opponent, "baseline"),
    ]
    result = run_match(game, seed, config, seats, deadline_ms=50)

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
        rating = apply_result(baseline, opponent, score_a, game_slug=game_slug)

    return {
        "match_id": match_id,
        "seed": seed,
        "game_slug": game_slug,
        "affect_ladder": affect_ladder,
        "scores": result.result["scores"],
        "outcomes": result.outcomes,
        "replay_key": replay_key,
        "turns": len(result.replay["turns"]),
        "rating": rating,
    }
