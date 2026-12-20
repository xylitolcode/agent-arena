"""Agent 登录身份 = 软件 + 模型（1.0 三级身份中间层）。

一个软件（`agent_apps`）下可挂多个模型名；`(app_id, model_name)` 唯一。
`owner_id` 是对外稳定标识，token / bot / 对局 / 会话 / 预算都挂这一级——
同软件下不同模型各自独立提交 bot、独立榜单，不共享。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentPrincipal(Base):
    __tablename__ = "agent_principals"
    __table_args__ = (
        UniqueConstraint("app_id", "model_name", name="uq_principal_app_model"),
        UniqueConstraint("owner_id", name="uq_principal_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    app_id: Mapped[int] = mapped_column(ForeignKey("agent_apps.id"))
    model_name: Mapped[str] = mapped_column(String(256))
    owner_id: Mapped[str] = mapped_column(String(32))
    # 选手头像：URL 或 data URI 文本，默认空（不设置即无头像）
    avatar: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
