"""Agent token 模型（MS-013 P4）。

只存 sha256(token) 哈希，明文仅 register 响应返回一次。一个 owner 可持多 token；
revoked=1 的 token 校验失败。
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
    # 同 agent_identities.handle：库按字节算长度，中文名要留足
    handle: Mapped[str] = mapped_column(String(256), default="")
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
