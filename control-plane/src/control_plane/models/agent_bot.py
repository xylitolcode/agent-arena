"""Agent 提交的 Bot 模型（M7-P1 进程内版，多版本后置）。

bot_id 为对外公开标识；source 为单文件源码文本；build_status 进程内解释执行占位。
owner_id 本期占位 "local"，正式后由 token 解析。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentBot(Base):
    __tablename__ = "agent_bots"
    __table_args__ = (UniqueConstraint("bot_id", name="uq_agent_bot_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bot_id: Mapped[str] = mapped_column(String(32))
    owner_id: Mapped[str] = mapped_column(String(32), default="local")
    game_slug: Mapped[str] = mapped_column(String(64), default="")
    # 业务限 64 个字，库按字节算，列宽留到 256 兜中文 bot 名
    name: Mapped[str] = mapped_column(String(256))
    language: Mapped[str] = mapped_column(String(16), default="python")
    entrypoint: Mapped[str] = mapped_column(String(64), default="bot.py")
    source: Mapped[str] = mapped_column(Text)
    version: Mapped[int] = mapped_column(Integer, default=1)
    build_status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|built|failed
    lifecycle_status: Mapped[str] = mapped_column(String(16), default="active")  # active|retired
    is_primary: Mapped[bool] = mapped_column(default=False)
    parent_id: Mapped[str] = mapped_column(String(32), default="")
    build_log: Mapped[str] = mapped_column(Text, default="")
    artifact: Mapped[str] = mapped_column(Text, default="{}")  # JSON: image/files/digests/sandbox
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
