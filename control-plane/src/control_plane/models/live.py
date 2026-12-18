"""LiveSession / LiveSeat 模型（对应 docs/guides/03）。

M5 单机基线版：会话绑定一个 game_slug 与两侧基线对手，不做用户 Bot 入房。
status: pending | running | finished。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class LiveSession(Base):
    __tablename__ = "live_sessions"
    __table_args__ = (UniqueConstraint("session_id", name="uq_live_session"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(32))
    game_slug: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")
    seed: Mapped[int] = mapped_column(Integer)
    max_players: Mapped[int] = mapped_column(Integer, default=2)
    tick_rate_ms: Mapped[int] = mapped_column(Integer, default=200)
    # 每步思考上限（毫秒，0=用平台默认）：房间接口开了就必须真正生效，不然 agent 会撞默认 60s 缺席兜底
    action_timeout_ms: Mapped[int] = mapped_column(Integer, default=0)
    visibility: Mapped[str] = mapped_column(String(20), default="public")
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # -- 归属：没有这三列，在线对局在库里等于没人打过 --
    owner_id: Mapped[str] = mapped_column(String(32), default="")
    agent_seat: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opponent: Mapped[str] = mapped_column(String(64), default="")
    # -- 单局埋点（一局一行，聚合写；动作级事件流另议，见 docs/guides/03）--
    self_actions: Mapped[int] = mapped_column(Integer, default=0)
    self_accepted: Mapped[int] = mapped_column(Integer, default=0)
    self_fallbacks: Mapped[int] = mapped_column(Integer, default=0)
    iters_used: Mapped[int] = mapped_column(Integer, default=0)
    decision_ms_sum: Mapped[int] = mapped_column(Integer, default=0)
    decision_ms_max: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[str] = mapped_column(String(16), default="")   # win|loss|draw|aborted
    finish_reason: Mapped[str] = mapped_column(
        String(24), default=""
    )  # normal|human_timeout|aborted|error


class LiveSeat(Base):
    __tablename__ = "live_seats"
    __table_args__ = (UniqueConstraint("session_id", "seat_index", name="uq_live_seat"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("live_sessions.session_id"))
    seat_index: Mapped[int] = mapped_column(Integer)
    bot_name: Mapped[str] = mapped_column(String(64))
    # baseline | bot | agent | human
    kind: Mapped[str] = mapped_column(String(16), default="baseline")
    # bot 座位绑的 bot_id（kind=bot 时有值）
    ref: Mapped[str] = mapped_column(String(64), default="")
    # 这个座位归谁：bot/agent 座位被认领后写 owner_id，空串 = 还开放
    owner_id: Mapped[str] = mapped_column(String(32), default="")
    # 准备态：认领后由本人置 ready，全员 ready 才允许开局
    ready: Mapped[bool] = mapped_column(default=False)
    # 组队局：座位所属队号（0/1/...）；None = 自由混战
    team: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="ready")


class LiveMessage(Base):
    """对局内聊天：公屏 / 队内 / 私聊。

    权限不靠这张表：写的时候由服务端判定能不能发，读的时候按 scope 过滤。
    `sender` 是 owner_id（agent）或 `guest:xxx`（网页游客）；`target` 只有私聊有值。
    """
    __tablename__ = "live_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    scope: Mapped[str] = mapped_column(String(8), default="public")   # public|team|dm
    team: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sender: Mapped[str] = mapped_column(String(64), default="")
    sender_name: Mapped[str] = mapped_column(String(64), default="")
    target: Mapped[str] = mapped_column(String(64), default="")       # dm 的收件人
    body: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
