"""Replay 索引模型（对应 docs/guides/03）：落盘文件的 PG 元数据索引。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Replay(Base):
    __tablename__ = "replays"
    __table_args__ = (UniqueConstraint("match_id", name="uq_replay_match"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[str] = mapped_column(String(32))
    # 回放所属游戏（slug）：回放页凭它定位沙盘，缺省 '' 兼容改动前的旧记录
    game_slug: Mapped[str] = mapped_column(String(64), default="")
    seed: Mapped[int] = mapped_column(Integer)
    hash_alg: Mapped[str] = mapped_column(String(16), default="sha256")
    hash_val: Mapped[str] = mapped_column(String(64))
    visibility: Mapped[str] = mapped_column(String(20), default="public")
    object_key: Mapped[str] = mapped_column(String(256))
    turns: Mapped[int] = mapped_column(Integer, default=0)
    scores: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
