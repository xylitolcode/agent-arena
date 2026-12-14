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
from .ladder import apply_result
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


def _play_one(seat_a: dict, seat_b: dict, seed: int, game_slug: str,
              owner: str, affect_ladder: bool) -> dict:
    """跑一局并落库，返回归一化到 seat_a 视角的结果（含 winner: a|b|draw）。"""
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")

    seats = [_resolve_seat(seat_a, owner, game_slug), _resolve_seat(seat_b, owner, game_slug)]
    game, cfg = load_game(game_slug)
    result = run_match(game, seed, cfg, seats, deadline_ms=50)

    os.makedirs(MATCH_DIR, exist_ok=True)
    match_id = uuid.uuid4().hex[:12]
    replay_key = f"matches/{match_id}.json"
    write_replay(result.replay, os.path.join(MATCH_DIR, f"{match_id}.json"))
    record_replay(match_id, seed, result.replay, replay_key)
    scan_records(match_id, result.replay["turns"])

    s0, s1 = result.result["scores"]
    score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)
    winner = "a" if s0 > s1 else ("b" if s1 > s0 else "draw")

    rating = None
    if affect_ladder:
        rating = apply_result(seats[0].name, seats[1].name, score_a, game_slug=game_slug)

    with SessionLocal() as session:
        row = AgentMatch(
            match_id=match_id,
            owner_id=owner,
            game_slug=game_slug,
            seat_a=json.dumps(seat_a),
            seat_b=json.dumps(seat_b),
            status="finished",
            seed=seed,
            scores=json.dumps(result.result["scores"]),
            outcomes=json.dumps(result.outcomes),
            turns=len(result.replay["turns"]),
            rating=json.dumps(rating) if rating else None,
            finished_at=datetime.now(timezone.utc),
        )
        session.add(row)
        session.commit()

    return {
        "match_id": match_id,
        "seed": seed,
        "scores": result.result["scores"],
        "outcomes": result.outcomes,
        "winner": winner,
        "rating": rating,
    }


def duel(bot_a: str, bot_b: str, rounds: int = 2, game_slug: str = "grid-forage",
         seed: int | None = None, affect_ladder: bool = False,
         owner_id: str = "local") -> dict:
    """两 built bot 互打 N 局，奇数局互换先手，聚合到 bot_a 视角 w/d/l。"""
    if rounds < 1 or rounds > 20:
        raise ValueError("rounds 需在 1..20")
    agent_budget.check_time(owner_id)
    base = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF

    games = []
    w = d = l = 0
    for i in range(rounds):
        sa = {"type": "bot", "id": bot_a}
        sb = {"type": "bot", "id": bot_b}
        swapped = i % 2 == 1
        if swapped:
            sa, sb = sb, sa  # 互换先手
        r = _play_one(sa, sb, base + i, game_slug, owner_id, affect_ladder)
        # 归一到原始 bot_a 视角：互换局 seat_a 实为 bot_b
        norm = {"a": "b", "b": "a", "draw": "draw"}[r["winner"]] if swapped else r["winner"]
        if norm == "a":
            w += 1
        elif norm == "draw":
            d += 1
        else:
            l += 1
        games.append({
            "match_id": r["match_id"],
            "seed": r["seed"],
            "first": "bot_b" if swapped else "bot_a",
            "winner": norm,
            "scores": r["scores"],
        })

    return {
        "bot_a": bot_a,
        "bot_b": bot_b,
        "game_slug": game_slug,
        "rounds": rounds,
        "wins": w,
        "draws": d,
        "losses": l,
        "games": games,
    }


def create_match(seat_a: dict, seat_b: dict, game_slug: str = "grid-forage",
                 seed: int | None = None, affect_ladder: bool = False,
                 owner_id: str = "local") -> dict:
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")

    agent_budget.check_time(owner_id)
    # 对内置基线的试玩占配额；bot-vs-bot 不占
    if seat_a.get("type") == "baseline" or seat_b.get("type") == "baseline":
        agent_budget.consume_trial(owner_id)

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    match_id = uuid.uuid4().hex[:12]

    seats = [_resolve_seat(seat_a, owner_id, game_slug), _resolve_seat(seat_b, owner_id, game_slug)]
    game, cfg = load_game(game_slug)
    result = run_match(game, seed, cfg, seats, deadline_ms=50)

    os.makedirs(MATCH_DIR, exist_ok=True)
    replay_key = f"matches/{match_id}.json"
    write_replay(result.replay, os.path.join(MATCH_DIR, f"{match_id}.json"))
    record_replay(match_id, seed, result.replay, replay_key)
    scan_records(match_id, result.replay["turns"])

    s0, s1 = result.result["scores"]
    score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)

    rating = None
    if affect_ladder:
        rating = apply_result(seats[0].name, seats[1].name, score_a, game_slug=game_slug)

    with SessionLocal() as session:
        row = AgentMatch(
            match_id=match_id,
            owner_id=owner_id,
            game_slug=game_slug,
            seat_a=json.dumps(seat_a),
            seat_b=json.dumps(seat_b),
            status="finished",
            seed=seed,
            scores=json.dumps(result.result["scores"]),
            outcomes=json.dumps(result.outcomes),
            turns=len(result.replay["turns"]),
            rating=json.dumps(rating) if rating else None,
            finished_at=datetime.now(timezone.utc),
        )
        session.add(row)
        session.commit()
        return _dump(row)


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
    return {
        "match_id": row.match_id,
        "game_slug": row.game_slug,
        "status": row.status,
        "seed": row.seed,
        "seat_a": json.loads(row.seat_a),
        "seat_b": json.loads(row.seat_b),
        "scores": json.loads(row.scores),
        "outcomes": json.loads(row.outcomes),
        "turns": row.turns,
        "rating": json.loads(row.rating) if row.rating else None,
        "error": row.error,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }
