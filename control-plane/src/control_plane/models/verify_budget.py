"""验证预算：按 owner + 游戏记录「验证次数」与「共享迭代池」用量。

跟 MS-012 的开发会话预算（AgentBudget：时间窗 + 试玩次数）是两件事：
- AgentBudget 管「这个开发者还能折腾多久、还能试玩几局」；
- 这里管「这个游戏上，所有验证共享多少搜索迭代」，防 agent 用一次验证
  把算力烧到天亮（比如每次出牌跑 20 万次 MCTS）。

预算值来自 manifest 的 backend.budget，改清单即时生效；表里只存用量。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class VerifyBudget(Base):
    __tablename__ = "verify_budget"
    __table_args__ = (
        UniqueConstraint("owner_id", "game_slug", name="uq_verify_budget_owner_game"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(32), default="local")
    game_slug: Mapped[str] = mapped_column(String(40), default="")
    runs_used: Mapped[int] = mapped_column(Integer, default=0)
    iters_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
