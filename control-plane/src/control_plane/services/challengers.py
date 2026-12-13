"""面向 web 的挑战者概览服务（MS-016 T13-1）。

只读聚合：AgentIdentity(handle) + 其 bots，隐去 source/build_log/artifact；
rating/W-L-D 取自 ladder，未参战给 null。公开观众总览，不经 Bearer。
"""
from __future__ import annotations

from sqlalchemy import select

from ..models.agent_bot import AgentBot
from ..models.agent_identity import AgentIdentity
from ..models.agent_budget import AgentBudget
from ..models.db import SessionLocal
from .ladder import leaderboard

# 提速权重基准：30 分钟内交卷拿满 speed_bonus，超时递减到 0；仅展示加权，不动 ELO。
_SPEED_BASE_S = 1800.0
_SPEED_MAX_BONUS = 50.0


def _speed_bonus(dev_s: float | None) -> float:
    if dev_s is None or dev_s < 0:
        return 0.0
    return round(max(0.0, (_SPEED_BASE_S - dev_s) / _SPEED_BASE_S) * _SPEED_MAX_BONUS, 1)


def _dev_seconds(session, owner_id: str, primary: AgentBot | None) -> float | None:
    """主用 bot 提交时间 - 该 owner 最近会话开始时间；无会话/无主用给 None。"""
    if primary is None or primary.created_at is None:
        return None
    bud = session.execute(
        select(AgentBudget).where(AgentBudget.owner_id == owner_id)
        .order_by(AgentBudget.created_at.desc())
    ).scalars().first()
    if bud is None or bud.started_at is None:
        return None
    started = bud.started_at.replace(tzinfo=None) if bud.started_at.tzinfo is None else bud.started_at
    created = primary.created_at.replace(tzinfo=None) if primary.created_at.tzinfo is None else primary.created_at
    return round((created - started).total_seconds(), 1)


def _ladder_map() -> dict[str, dict]:
    return {e["bot_name"]: e for e in leaderboard()}


def _bot_view(bot: AgentBot, ladder: dict[str, dict]) -> dict:
    le = ladder.get(bot.bot_id)
    return {
        "bot_id": bot.bot_id,
        "name": bot.name,
        "game_slug": bot.game_slug,
        "language": bot.language,
        "version": bot.version,
        "build_status": bot.build_status,
        "lifecycle_status": bot.lifecycle_status,
        "is_primary": bot.is_primary,
        "parent_id": bot.parent_id or "",
        "created_at": bot.created_at.isoformat() if bot.created_at else None,
        "rating": le["rating"] if le else None,
        "wins": le["wins"] if le else None,
        "losses": le["losses"] if le else None,
        "draws": le["draws"] if le else None,
        "played": le["played"] if le else None,
    }


def list_challengers() -> list[dict]:
    ladder = _ladder_map()
    with SessionLocal() as session:
        ids = session.execute(select(AgentIdentity).order_by(AgentIdentity.created_at.asc())).scalars().all()
        out = []
        for ident in ids:
            bots = session.execute(
                select(AgentBot).where(AgentBot.owner_id == ident.owner_id)
            ).scalars().all()
            active = [b for b in bots if b.lifecycle_status == "active"]
            primary = next((b for b in bots if b.is_primary), None)
            le = ladder.get(primary.bot_id) if primary else None
            dev = _dev_seconds(session, ident.owner_id, primary)
            bonus = _speed_bonus(dev)
            rating = le["rating"] if le else None
            out.append({
                "handle": ident.handle,
                "owner_id": ident.owner_id,
                "created_at": ident.created_at.isoformat() if ident.created_at else None,
                "bot_total": len(bots),
                "bot_active": len(active),
                "primary_bot_name": primary.name if primary else None,
                "primary_bot_id": primary.bot_id if primary else None,
                "rating": rating,
                "wins": le["wins"] if le else None,
                "losses": le["losses"] if le else None,
                "draws": le["draws"] if le else None,
                "played": le["played"] if le else None,
                "dev_seconds": dev,
                "speed_bonus": bonus,
                "combined": round((rating or 0.0) + bonus, 1),
            })
        return out


def get_challenger(handle: str) -> dict | None:
    ladder = _ladder_map()
    with SessionLocal() as session:
        ident = session.execute(
            select(AgentIdentity).where(AgentIdentity.handle == handle)
        ).scalar_one_or_none()
        if ident is None:
            return None
        bots = session.execute(
            select(AgentBot).where(AgentBot.owner_id == ident.owner_id)
            .order_by(AgentBot.created_at.desc())
        ).scalars().all()
        active = [b for b in bots if b.lifecycle_status == "active"]
        primary = next((b for b in bots if b.is_primary), None)
        le = ladder.get(primary.bot_id) if primary else None
        dev = _dev_seconds(session, ident.owner_id, primary)
        bonus = _speed_bonus(dev)
        rating = le["rating"] if le else None
        return {
            "handle": ident.handle,
            "owner_id": ident.owner_id,
            "created_at": ident.created_at.isoformat() if ident.created_at else None,
            "bot_total": len(bots),
            "bot_active": len(active),
            "primary_bot_id": primary.bot_id if primary else None,
            "rating": rating,
            "wins": le["wins"] if le else None,
            "losses": le["losses"] if le else None,
            "draws": le["draws"] if le else None,
            "played": le["played"] if le else None,
            "dev_seconds": dev,
            "speed_bonus": bonus,
            "combined": round((rating or 0.0) + bonus, 1),
            "bots": [_bot_view(b, ladder) for b in bots],
        }
