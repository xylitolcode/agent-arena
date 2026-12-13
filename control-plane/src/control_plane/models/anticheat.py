"""AnticheatFlag 模型（对应 docs/guides/05 反作弊兜底）。

检测钩子自动标 suspect 进 pending，人工复核后 confirmed / cleared。
单机基线版：动作合法性 / 非法率检测；系统调用、流量类检测后置。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AnticheatFlag(Base):
    __tablename__ = "anticheat_flags"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[str] = mapped_column(String(32), index=True)
    seat: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(64))  # illegal_action | illegal_rate | ...
    detail: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str] = mapped_column(Text, default="{}")  # JSON 串：计数/非法动作清单
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|confirmed|cleared
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
