"""Agent token 模型（1.0 三级身份）。

只存 sha256(token) 哈希，明文仅 register 响应返回一次。一个 principal 可持多 token；
`revoked=1` 校验失败。`owner_id` 对应 `agent_principals.owner_id`；agent_name /
model_name 冗余展示用，鉴权只认 token_hash → owner_id。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentToken(Base):
    __tablename__ = "agent_tokens"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_agent_token_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[str] = mapped_column(String(32))
    # 冗余展示：这条 token 颁发时的软件名 / 模型名，便于概览与排障
    agent_name: Mapped[str] = mapped_column(String(256), default="")
    model_name: Mapped[str] = mapped_column(String(256), default="")
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
