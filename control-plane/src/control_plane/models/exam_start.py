"""试卷型（exam）的开卷记录：一次考试一行，开卷时刻是答卷用时的起点。

只对 `game_type=exam` 的包有意义：
  - 开卷后 deadline = started_at + manifest.backend.time_limit_s
  - 交卷时写 submitted_at，exam_ms = submitted_at - started_at
  - 交过卷就不能再开卷（一次交卷的口径落在提交表上，这里只负责计时）
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class ExamStart(Base):
    __tablename__ = "exam_starts"
    __table_args__ = (UniqueConstraint("owner_id", "game_slug", name="uq_exam_start_owner_game"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[str] = mapped_column(String(32))
    game_slug: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
