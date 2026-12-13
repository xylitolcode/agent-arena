"""Ladder / LadderEntry 模型（对应 docs/guides/03）。

M4 用 bot_name（基线档位名）作为条目标识，完整 BotVersion 表后置。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Ladder(Base):
    __tablename__ = "ladders"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    season_id: Mapped[str] = mapped_column(String(64), default="s1")
    elo_k: Mapped[int] = mapped_column(Integer, default=16)
    ranking_algo: Mapped[str] = mapped_column(String(32), default="elo")


class LadderEntry(Base):
    __tablename__ = "ladder_entries"
    __table_args__ = (UniqueConstraint("ladder_id", "bot_name", name="uq_ladder_bot"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ladder_id: Mapped[int] = mapped_column(ForeignKey("ladders.id"))
    bot_name: Mapped[str] = mapped_column(String(64))
    rating: Mapped[float] = mapped_column(Numeric(8, 2), default=1600.0)
    rd: Mapped[float] = mapped_column(Numeric(8, 2), default=350.0)
    matches_played: Mapped[int] = mapped_column(Integer, default=0)
    wins: Mapped[int] = mapped_column(Integer, default=0)
    losses: Mapped[int] = mapped_column(Integer, default=0)
    draws: Mapped[int] = mapped_column(Integer, default=0)
    last_played_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
