"""Agent 对局服务：bot vs 基线（P1），同步跑完落记录与回放。

seat 规格：{type:"baseline", id:"tier1_rule"} 或 {type:"bot", id:"b_..."}。
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from arena_runner import InProcessBotClient, Seat, run_match, write_replay
from baseline_bots import BOTS
from sqlalchemy import select

from ..plugins import registry
from ..plugins.kernel_loader import load_game, load_builtin_handler
from ..models.agent_match import AgentMatch
from ..models.db import SessionLocal
from .agent_bot import get_bot, get_handler
from .catalog import get_game
from . import agent_budget
from .ladder import apply_ranking, apply_result, placement_state
from .anticheat import scan_records
from .replay_store import record_replay

MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))


def _resolve_builtin(sid: str, game_slug: str | None):
    """按 game_slug 从 manifest builtins 按 id 反射 handler；找不到/无 handler 返回 None。"""
    m = registry.get_manifest(game_slug) if game_slug else None
    if m is None:
        return None
    for b in m.backend.builtins:
        if b.id == sid and b.handler:
            return load_builtin_handler(b.handler, game_slug)
    return None


def _resolve_seat(spec: dict, owner: str, game_slug: str | None = None) -> Seat:
    stype, sid = spec.get("type"), spec.get("id")
    if stype == "baseline":
        handler = _resolve_builtin(sid, game_slug)
        if handler is None:
            if sid not in BOTS:
                raise ValueError(f"未知基线档位: {sid}")
            handler = BOTS[sid]
        return Seat(InProcessBotClient(handler), name=sid, kind="baseline")
    if stype == "bot":
        bot = get_bot(sid, owner)
        if bot is None:
            raise LookupError(f"bot 不存在: {sid}")
        if bot.get("lifecycle_status") == "retired":
            raise LookupError(f"bot 已退役: {sid}")
        if bot["build_status"] != "built":
            raise LookupError(f"bot 未构建完成: {sid}")
        handler = get_handler(sid)
        return Seat(InProcessBotClient(handler), name=sid, kind="user")
    raise ValueError(f"非法对手类型: {stype}")


def _required_players(game_slug: str) -> tuple[int, int]:
    """manifest 声明的座位范围；拿不到就给 (2, 2)，别把老游戏放坏。"""
    m = registry.get_manifest(game_slug)
    if m is None:
        return 2, 2
    return m.backend.players.min, m.backend.players.max


def _check_seats(n: int, game_slug: str) -> None:
    pmin, pmax = _required_players(game_slug)
    if not pmin <= n <= pmax:
        hint = ""
        if pmin == pmax:
            hint = f"；这是一桌 {pmin} 人局，用 seats=[...] 把整桌传全（seat_a/seat_b 只够两人）"
        raise ValueError(f"{game_slug} 需要 {pmin}..{pmax} 座，收到 {n} 座{hint}")


def _fan_out(specs: list[dict]) -> tuple[list[dict], str | None]:
    """归一化座位列表：优先 seats，退回 seat_a/seat_b。"""
    if specs:
        return [dict(s) for s in specs], None
    return [], "要么给 seats 数组，要么给 seat_a + seat_b"


def _play_one(specs: list[dict], seed: int, game_slug: str,
              owner: str, affect_ladder: bool) -> dict:
    """跑一局并落库。2 座返回 a/b/draw，3 座以上返回 winner_seat。"""
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    _check_seats(len(specs), game_slug)

    seats = [_resolve_seat(s, owner, game_slug) for s in specs]
    game, cfg = load_game(game_slug)
    result = run_match(game, seed, cfg, seats, deadline_ms=50)

    os.makedirs(MATCH_DIR, exist_ok=True)
    match_id = uuid.uuid4().hex[:12]
    replay_key = f"matches/{match_id}.json"
    write_replay(result.replay, os.path.join(MATCH_DIR, f"{match_id}.json"))
    record_replay(match_id, seed, result.replay, replay_key)
    scan_records(match_id, result.replay["turns"])

    scores = [float(s) for s in result.result["scores"]]
    names = [s.name for s in seats]
    winner = None
    winner_seat = None
    rating = None

    if len(scores) == 2:
        s0, s1 = scores
        score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)
        winner = "a" if s0 > s1 else ("b" if s1 > s0 else "draw")
        if affect_ladder:
            rating = apply_result(names[0], names[1], score_a, game_slug=game_slug)
    else:
        winner_seat = max(range(len(scores)), key=lambda i: scores[i])
        if affect_ladder:
            # 多人局按名次两两算，别拿"第一 vs 其余"糊一个假胜负
            rating = apply_ranking(names, scores, game_slug)

    with SessionLocal() as session:
        row = AgentMatch(
            match_id=match_id,
            owner_id=owner,
            game_slug=game_slug,
            seat_a=json.dumps(specs[0]),
            seat_b=json.dumps(specs[1]) if len(specs) > 1 else "{}",
            seats=json.dumps(specs),
            status="finished",
            seed=seed,
            scores=json.dumps(scores),
            outcomes=json.dumps(result.outcomes),
            turns=len(result.replay["turns"]),
            rating=json.dumps(rating) if rating else None,
            finished_at=datetime.now(timezone.utc),
        )
        session.add(row)
        session.commit()

    return {
        "match_id": match_id,
        "game_slug": game_slug,
        "status": "finished",
        "seed": seed,
        "seat_a": specs[0],
        "seat_b": specs[1] if len(specs) > 1 else {},
        "scores": scores,
        "outcomes": result.outcomes,
        "turns": len(result.replay["turns"]),
        "winner": winner,
        "winner_seat": winner_seat,
        "seats": specs,
        "rating": rating,
    }


def _fill_specs(specs: list[dict], game_slug: str, fill: str | None) -> list[dict]:
    """把座位补到 manifest 的最小人数：不够就用 fill（默认该游戏第一个内置基线）。"""
    pmin, _pmax = _required_players(game_slug)
    out = list(specs)
    if len(out) >= pmin:
        return out
    filler = fill
    if not filler:
        m = registry.get_manifest(game_slug)
        bins = (m.backend.builtins or []) if m else []
        pick = next((b for b in bins if getattr(b, "is_default", False)), bins[0] if bins else None)
        filler = pick.id if pick else None
        if filler is None:
            raise ValueError(f"{game_slug} 是 {pmin} 人局，缺的座位请用 fill 指定内置基线")
    while len(out) < pmin:
        out.append({"type": "baseline", "id": filler})
    return out


def duel(bot_a: str, bot_b: str, rounds: int = 2, game_slug: str = "grid-forage",
         seed: int | None = None, affect_ladder: bool = False,
         owner_id: str = "local", fill: str | None = None) -> dict:
    """两 built bot 互打 N 局，每局轮转座位（先手公平），聚合到 bot_a 视角 w/d/l。

    三人局（斗地主）里第三个座位由 fill 指定，默认该游戏第一个内置基线。
    """
    if rounds < 1 or rounds > 20:
        raise ValueError("rounds 需在 1..20")
    agent_budget.check_time(owner_id)
    base = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF

    core = _fill_specs(
        [{"type": "bot", "id": bot_a}, {"type": "bot", "id": bot_b}], game_slug, fill
    )
    n = len(core)
    if affect_ladder:
        # 定级期只能打基线；bot-vs-bot 的正式分等出定级再说
        _assert_placement(core, game_slug, owner_id)

    games = []
    w = d = l = 0
    for i in range(rounds):
        shift = i % n            # 轮转座位，谁先手都不吃亏
        specs = core[shift:] + core[:shift]
        a_pos = shift            # bot_a 转到了第几座
        r = _play_one(specs, base + i, game_slug, owner_id, affect_ladder)
        if n == 2:
            # 2 座沿用 a/b 归一：shift=1 时 seat_a 实为 bot_b
            norm = {"a": "b", "b": "a", "draw": "draw"}[r["winner"]] if shift else r["winner"]
        else:
            others = [j for j in range(n) if j != a_pos]
            if a_pos == r["winner_seat"]:
                norm = "a"
            elif r["scores"][a_pos] == max(r["scores"][j] for j in others):
                norm = "draw" if r["scores"][a_pos] == r["scores"][r["winner_seat"]] else "b"
            else:
                norm = "b"
        if norm == "a":
            w += 1
        elif norm == "draw":
            d += 1
        else:
            l += 1
        if n == 2:
            first = "bot_b" if shift else "bot_a"
        else:
            first = f"seat{a_pos}"
        games.append({
            "match_id": r["match_id"],
            "seed": r["seed"],
            "first": first,
            "bot_a_seat": a_pos,
            "winner": norm,
            "winner_seat": r["winner_seat"],
            "scores": r["scores"],
            "seats": r["seats"],
        })

    return {
        "bot_a": bot_a,
        "bot_b": bot_b,
        "game_slug": game_slug,
        "rounds": rounds,
        "wins": w,
        "draws": d,
        "losses": l,
        "fill": [s.get("id") for s in core[2:]],
        "games": games,
    }


def _assert_placement(specs: list[dict], game_slug: str, owner: str) -> None:
    """定级赛护栏：还没打满 PLACEMENT_ROUNDS 的 bot，正式局只能打内置基线。

    没这条，新 bot 上来就点名第一名：赢了白捡十几分，榜单没有任何梯度；
    有了这条，前 3 局只能跟基线打，初分才代表它自己的水平。
    """
    for s in specs:
        if s.get("type") != "bot":
            continue
        st = placement_state(game_slug, s.get("id", ""))
        if not st["provisional"]:
            continue
        rivals = [o for o in specs if o is not s and o.get("type") != "baseline"]
        if rivals:
            raise ValueError(
                f"{s.get('id')} 还在定级赛（{st['played']}/{st['required']} 局）："
                f"定级期正式局只能打内置基线，还剩 {st['remaining']} 局"
                f"（晋级试玩/在线对局都算）。想看自己跟别人差多少，用 affect_ladder=false 打。"
            )


def create_match(seats: list[dict] | None = None, game_slug: str = "grid-forage",
                 seat_a: dict | None = None, seat_b: dict | None = None,
                 seed: int | None = None, affect_ladder: bool = False,
                 owner_id: str = "local") -> dict:
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")

    specs = [dict(s) for s in seats] if seats else []
    if not specs:
        if not seat_a or not seat_b:
            raise ValueError("要么给 seats 数组，要么给 seat_a + seat_b")
        specs = [seat_a, seat_b]
    _check_seats(len(specs), game_slug)
    if affect_ladder:
        _assert_placement(specs, game_slug, owner_id)

    agent_budget.check_time(owner_id)
    # 对内置基线的试玩占配额；bot-vs-bot 不占
    if any(s.get("type") == "baseline" for s in specs):
        agent_budget.consume_trial(owner_id)

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    return _play_one(specs, seed, game_slug, owner_id, affect_ladder)


def get_match(match_id: str, owner_id: str = "local") -> dict | None:
    with SessionLocal() as session:
        row = session.execute(
            select(AgentMatch).where(
                AgentMatch.match_id == match_id, AgentMatch.owner_id == owner_id
            )
        ).scalar_one_or_none()
        return _dump(row) if row else None


def list_matches(owner_id: str = "local", status: str | None = None) -> list[dict]:
    with SessionLocal() as session:
        stmt = select(AgentMatch).where(AgentMatch.owner_id == owner_id)\
            .order_by(AgentMatch.created_at.desc())
        if status:
            stmt = stmt.where(AgentMatch.status == status)
        rows = session.execute(stmt).scalars().all()
        return [_dump(r) for r in rows]


def _dump(row: AgentMatch) -> dict:
    seat_a = json.loads(row.seat_a)
    seat_b = json.loads(row.seat_b) if row.seat_b else {}
    stored = json.loads(row.seats) if getattr(row, "seats", None) else []
    return {
        "match_id": row.match_id,
        "game_slug": row.game_slug,
        "status": row.status,
        "seed": row.seed,
        "seat_a": seat_a,
        "seat_b": seat_b,
        "seats": stored or ([seat_a, seat_b] if seat_b else [seat_a]),
        "scores": json.loads(row.scores),
        "outcomes": json.loads(row.outcomes),
        "turns": row.turns,
        "rating": json.loads(row.rating) if row.rating else None,
        "error": row.error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }
