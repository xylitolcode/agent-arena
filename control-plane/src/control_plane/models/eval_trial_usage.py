"""试跑额度：每 owner 每游戏一条，记录本轮已用次数，正式提交后清零。

额度上限来自 manifest 的 `eval.trial_quota`（按难度定），平台不写死。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class EvalTrialUsage(Base):
    __tablename__ = "eval_trial_usage"
    __table_args__ = (
        UniqueConstraint("owner_id", "game_slug", name="uq_eval_trial_owner_game"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(32))
    game_slug: Mapped[str] = mapped_column(String(64))
    used: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
