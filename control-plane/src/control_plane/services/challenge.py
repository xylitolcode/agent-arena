"""挑战服务：选基线档位，调 runner 跑一局，落盘 replay，返回结果。

按 game_slug 从 manifest 装载内核 / default_config / builtins handler，
内核与档位一律从游戏包 manifest 反射；未知档位直接报错，平台不留任何游戏的内置表。
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

from arena_runner import InProcessBotClient, Seat, run_match, write_replay


from ..plugins import registry
from ..plugins.kernel_loader import load_builtin_handler, load_game
from .ladder import apply_ranking, apply_result
from .anticheat import scan_records
from .replay_store import record_replay

# 项目根/control-plane/matches（services -> control_plane -> src -> 根）
MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))


def _handler(game_slug: str, name: str):
    """按 manifest builtins 反射 handler；没有就是没有（不留某个游戏的后门表）。"""
    m = registry.get_manifest(game_slug)
    if m is not None:
        for b in m.backend.builtins:
            if b.id == name and b.handler:
                return load_builtin_handler(b.handler, game_slug)
    raise ValueError(f"未知基线档位: {name}（游戏 {game_slug}）")


def _seat(game_slug: str, name: str, kind: str) -> Seat:
    return Seat(InProcessBotClient(_handler(game_slug, name)), name=name, kind=kind)


def _players(game_slug: str) -> tuple[int, int]:
    m = registry.get_manifest(game_slug)
    return (m.backend.players.min, m.backend.players.max) if m else (2, 2)


def challenge(baseline: str, opponent: str = "tier0_random",
              affect_ladder: bool = False, seed: int | None = None,
              game_slug: str = "",
              seats: list[str] | None = None) -> dict:
    """baseline 坐 0 号位，seats 里依次是其余座位的人（内置档位名）。

    三人局（斗地主）前端只给 baseline + opponent 时会用 opponent 把桌补齐，
    同时也接受显式 seats 指定每人。
    """
    # 不传 game_slug 时用「游戏自己声明的缺省入口」，平台不点名某个游戏
    game_slug = game_slug or registry.default_game_slug()
    if registry.get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    pmin, pmax = _players(game_slug)
    m = registry.get_manifest(game_slug)
    decl = m.backend.teams if m is not None else None
    if decl is not None:
        raise ValueError(
            f"{game_slug} 是 {decl.count} 队 × {decl.size} 人的组队局："
            "网页单人挑战不带队伍编成，请走 POST /api/agent/matches，seats 里带 team"
        )

    names = [baseline] + [n for n in (seats or []) if n]
    if len(names) < 2:
        names.append(opponent)
    while len(names) < pmin:
        names.append(opponent)
    if not pmin <= len(names) <= pmax:
        raise ValueError(
            f"{game_slug} 需要 {pmin}..{pmax} 座，收到 {len(names)} 座"
            + ("；多人局用 seats=[...] 指定其余座位" if pmin == pmax else "")
        )
    for n in names:
        _handler(game_slug, n)

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    match_id = uuid.uuid4().hex[:12]

    game, config = load_game(game_slug)
    seats_objs = [
        _seat(game_slug, n, "user" if i == 0 else "baseline") for i, n in enumerate(names)
    ]
    result = run_match(game, seed, config, seats_objs, deadline_ms=50, game_slug=game_slug)

    os.makedirs(MATCH_DIR, exist_ok=True)
    replay_key = f"matches/{match_id}.json"
    write_replay(result.replay, os.path.join(MATCH_DIR, f"{match_id}.json"))
    record_replay(match_id, seed, result.replay, replay_key, game_slug=game_slug)
    # 反作弊检测：扫描非法动作/非法率，越阈自动落 pending flag
    scan_records(match_id, result.replay["turns"])

    scores = result.result["scores"]
    rating = None
    coop = bool(config.get("coop"))
    if affect_ladder and not coop:
        # 合作局没有对手可排名，不入 ELO 榜
        if len(scores) == 2:
            s0, s1 = scores
            score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)
            rating = apply_result(names[0], names[1], score_a, game_slug=game_slug)
        else:
            # 多人局：按名次两两算 ELO，返回每个座位的变动
            rating = apply_ranking(names, scores, game_slug)

    return {
        "match_id": match_id,
        "seed": seed,
        "game_slug": game_slug,
        "affect_ladder": affect_ladder,
        "seats": names,
        "scores": scores,
        "outcomes": result.outcomes,
        "replay_key": replay_key,
        "turns": len(result.replay["turns"]),
        "rating": rating,
    }
