"""榜单服务：建默认榜，对局后按 ELO 更新双方 rating 与战绩。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from ..models import elo as elo_mod
from ..models.db import SessionLocal
from ..models.ladder import Ladder, LadderEntry

DEFAULT_LADDER = "default"


def _get_ladder(session, name: str = DEFAULT_LADDER) -> Ladder:
    ladder = session.execute(select(Ladder).where(Ladder.name == name)).scalar_one_or_none()
    if ladder is None:
        ladder = Ladder(name=name, elo_k=elo_mod.K_FACTOR)
        session.add(ladder)
        session.flush()
    return ladder


def _get_entry(session, ladder_id: int, bot_name: str) -> LadderEntry:
    entry = session.execute(
        select(LadderEntry).where(
            LadderEntry.ladder_id == ladder_id, LadderEntry.bot_name == bot_name
        )
    ).scalar_one_or_none()
    if entry is None:
        entry = LadderEntry(ladder_id=ladder_id, bot_name=bot_name, rating=elo_mod.START_RATING)
        session.add(entry)
        session.flush()
    return entry


def apply_result(bot_a: str, bot_b: str, score_a: float, ladder_name: str = DEFAULT_LADDER) -> dict:
    """对局后更新双方 rating 与战绩。score_a: 胜1 / 平0.5 / 负0。"""
    with SessionLocal() as session:
        ladder = _get_ladder(session, ladder_name)
        ea = _get_entry(session, ladder.id, bot_a)
        eb = _get_entry(session, ladder.id, bot_b)

        new_a, new_b = elo_mod.update(float(ea.rating), float(eb.rating), score_a, ladder.elo_k)
        ea.rating, eb.rating = new_a, new_b

        ea.matches_played += 1
        eb.matches_played += 1
        if score_a == 1.0:
            ea.wins += 1
            eb.losses += 1
        elif score_a == 0.5:
            ea.draws += 1
            eb.draws += 1
        else:
            ea.losses += 1
            eb.wins += 1

        now = datetime.now(timezone.utc)
        ea.last_played_at = eb.last_played_at = now
        session.commit()

        return {
            "bot_a": {"name": bot_a, "rating": float(ea.rating), "wins": ea.wins, "losses": ea.losses, "draws": ea.draws, "played": ea.matches_played},
            "bot_b": {"name": bot_b, "rating": float(eb.rating), "wins": eb.wins, "losses": eb.losses, "draws": eb.draws, "played": eb.matches_played},
        }


def leaderboard(ladder_name: str = DEFAULT_LADDER) -> list[dict]:
    """按 rating 降序返回榜单。"""
    with SessionLocal() as session:
        ladder = _get_ladder(session, ladder_name)
        entries = session.execute(
            select(LadderEntry).where(LadderEntry.ladder_id == ladder.id).order_by(LadderEntry.rating.desc())
        ).scalars().all()
        return [
            {
                "rank": i + 1,
                "bot_name": e.bot_name,
                "rating": float(e.rating),
                "wins": e.wins,
                "losses": e.losses,
                "draws": e.draws,
                "played": e.matches_played,
            }
            for i, e in enumerate(entries)
        ]
