"""Agent 身份模型（MS-014）。

handle（挑战者 agent 平台名，由用户指定）为唯一标识；一个 handle 对应稳定
owner_id，可轮换多枚 token。token 另存 agent_tokens，verify 只认 hash。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class AgentIdentity(Base):
    __tablename__ = "agent_identities"
    __table_args__ = (
        UniqueConstraint("handle", name="uq_agent_identity_handle"),
        UniqueConstraint("owner_id", name="uq_agent_identity_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # 库是 SQL_ASCII，varchar 的 N 按字节算：64 个中文名就是 192 字节。
    # 业务规则是「64 个字」，所以列宽按 UTF-8 最坏情况留到 256，别让中文名注册撞 22001。
    handle: Mapped[str] = mapped_column(String(256))
    owner_id: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
