"""Agent 开发会话预算模型（MS-012）。

按 owner 记录一次开发会话的时间窗与试玩配额，防无限优化。
owner_id 本期占位 "local"，正式由 token 解析（P4）。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentBudget(Base):
    __tablename__ = "agent_budget"
    __table_args__ = (UniqueConstraint("owner_id", name="uq_agent_budget_owner"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(32), default="local")
    status: Mapped[str] = mapped_column(String(16), default="active")  # active|expired|closed
    started_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    deadline_at: Mapped[datetime] = mapped_column(DateTime)
    time_budget_s: Mapped[int] = mapped_column(Integer, default=0)
    trial_budget: Mapped[int] = mapped_column(Integer, default=0)
    trials_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
