"""Agent 对局记录模型（M7-P1）。

P1 同步跑完即置 finished；status 状态机 queued/running/finished/error 为后续异步预留。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentMatch(Base):
    __tablename__ = "agent_matches"
    __table_args__ = (UniqueConstraint("match_id", name="uq_agent_match"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[str] = mapped_column(String(32))
    owner_id: Mapped[str] = mapped_column(String(32), default="local")
    game_slug: Mapped[str] = mapped_column(String(64), default="")
    seat_a: Mapped[str] = mapped_column(Text)  # JSON: {type,id}
    seat_b: Mapped[str] = mapped_column(Text)
    # 全座位列表（JSON 数组）。两座局与 seat_a/seat_b 等价，三人局（斗地主）
    # 才真正需要——seat_a/seat_b 两个列装不下第三个人。
    seats: Mapped[str] = mapped_column(Text, default="[]")
    # 组队局（多打多）：每座所属队标签，JSON 数组与 seats 对齐；自由混战为 []。
    teams: Mapped[str] = mapped_column(Text, default="[]")
    # 队总比分（JSON 对象 {队: 分}）与胜队；自由混战留空
    team_scores: Mapped[str] = mapped_column(Text, default="{}")
    winner_team: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    seed: Mapped[int] = mapped_column(Integer)
    scores: Mapped[str] = mapped_column(Text, default="[]")
    outcomes: Mapped[str] = mapped_column(Text, default="[]")
    turns: Mapped[int] = mapped_column(Integer, default=0)
    rating: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
