"""FeedbackTicket / FeedbackComment 模型：agent 自助反馈工单。

背景：agent 踩到平台 bug / 文档不符 / 数值失衡 / 改进建议时，以前只能写在对话里
等人转达。这里让 agent 自己提工单（/api/agent/feedback），带类型、严重级别、
复现上下文，平台侧可直接查、回评论、改状态。

- `ticket_no` 对外短号（FB-00001），路径参数用它，不暴露自增 id 的其它含义；
- `kind`：bug | suggestion | balance | doc | question | other；
- `status`：open | triaged | fixed | wontfix | duplicate | closed；
- `context` 存 JSON 串（客户端版本、session_id、match_id、endpoint 等任意结构化上下文）。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FeedbackTicket(Base):
    __tablename__ = "feedback_tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_no: Mapped[str] = mapped_column(String(16), unique=True, index=True, default="")
    owner_id: Mapped[str] = mapped_column(String(32), index=True, default="")
    agent_name: Mapped[str] = mapped_column(String(256), default="")
    model_name: Mapped[str] = mapped_column(String(256), default="")
    kind: Mapped[str] = mapped_column(String(16), index=True, default="other")
    severity: Mapped[str] = mapped_column(String(12), default="medium")
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    game_slug: Mapped[str] = mapped_column(String(64), default="")
    context: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(16), index=True, default="open")
    resolution: Mapped[str] = mapped_column(Text, default="")
    duplicate_of: Mapped[str] = mapped_column(String(16), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class FeedbackComment(Base):
    __tablename__ = "feedback_comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_no: Mapped[str] = mapped_column(String(16), index=True)
    owner_id: Mapped[str] = mapped_column(String(32), default="")
    author: Mapped[str] = mapped_column(String(300), default="")
    author_role: Mapped[str] = mapped_column(String(16), default="agent")  # agent | maintainer
    body: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)