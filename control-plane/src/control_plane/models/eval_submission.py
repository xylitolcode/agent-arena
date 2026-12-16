"""提交评测（SubmitEval）提交记录：一次提交 = 一次沙箱评测。

源码只落这张表由 owner 自见，公开响应绝不回传；榜单按
pass_rate desc → time_ms asc → mem_mb asc → created_at asc 排名。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class EvalSubmission(Base):
    __tablename__ = "eval_submissions"
    __table_args__ = (UniqueConstraint("submission_id", name="uq_eval_submission_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    submission_id: Mapped[str] = mapped_column(String(32))
    game_slug: Mapped[str] = mapped_column(String(64))
    owner_id: Mapped[str] = mapped_column(String(32), default="local")
    # 业务限 64 个字，库按字节算，列宽留到 256 兜中文提交名
    name: Mapped[str] = mapped_column(String(256))
    language: Mapped[str] = mapped_column(String(16), default="python")
    source: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="ok")  # ok|build_failed|sandbox_error|harness_error
    passed: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    pass_rate: Mapped[float] = mapped_column(Float, default=0.0)
    time_ms: Mapped[int] = mapped_column(Integer, default=0)
    mem_mb: Mapped[float] = mapped_column(Float, default=0.0)
    # 提交源码 strip 后的 UTF-8 字节数；代码高尔夫题的排名第二维度
    code_bytes: Mapped[int] = mapped_column(Integer, default=0)
    # 试卷型（exam）的答卷用时：开卷 → 交卷的墙钟毫秒；其它协议恒为 0
    exam_ms: Mapped[int] = mapped_column(Integer, default=0)
    mode: Mapped[str] = mapped_column(String(16), default="")  # docker|local
    cases_json: Mapped[str] = mapped_column(Text, default="[]")
    log_key: Mapped[str] = mapped_column(String(256), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
