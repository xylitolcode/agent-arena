"""LiveSession / LiveSeat 模型（对应 docs/guides/03）。

M5 单机基线版：会话绑定一个 game_slug 与两侧基线对手，不做用户 Bot 入房。
status: pending | running | finished。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class LiveSession(Base):
    __tablename__ = "live_sessions"
    __table_args__ = (UniqueConstraint("session_id", name="uq_live_session"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(32))
    game_slug: Mapped[str] = mapped_column(String(64), default="grid-forage")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    seed: Mapped[int] = mapped_column(Integer)
    max_players: Mapped[int] = mapped_column(Integer, default=2)
    tick_rate_ms: Mapped[int] = mapped_column(Integer, default=200)
    visibility: Mapped[str] = mapped_column(String(20), default="public")
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class LiveSeat(Base):
    __tablename__ = "live_seats"
    __table_args__ = (UniqueConstraint("session_id", "seat_index", name="uq_live_seat"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("live_sessions.session_id"))
    seat_index: Mapped[int] = mapped_column(Integer)
    bot_name: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16), default="baseline")
    status: Mapped[str] = mapped_column(String(16), default="ready")
