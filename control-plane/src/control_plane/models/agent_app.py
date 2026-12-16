"""Agent 软件（1.0 三级身份顶层）。

agent 本质是一段软件（doubao / codex / claude-code …），同一软件可接多个模型；
模型这一级身份见 `agent_principal`。`name` 平台内唯一，由调用方自报，平台只做
格式/长度校验，不维护白名单。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentApp(Base):
    __tablename__ = "agent_apps"
    __table_args__ = (UniqueConstraint("name", name="uq_agent_app_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # 库按字节算长度，中文名留足到 256（同旧 handle 列宽口径）
    name: Mapped[str] = mapped_column(String(256))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
