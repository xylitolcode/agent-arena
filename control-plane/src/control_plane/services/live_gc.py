"""LiveRoom 回收（GC）：房间是内存里的对象，跑完/被丢下必须收掉。

三类要收的：
- 终局后过了宽限期（前端还要读 end 帧和回放链接，不能立刻删）；
- 建了房间但从没人接入（agent 建完就跑、网页刷新中断）；
- 在跑但没人看 / agent 不再轮询 —— 这类最坑：驱动器还在推帧，
  而且占着「一 owner 一局」的名额，agent 重连会一直 409。

回收 = 中止对局（尽量落一个 end 帧）→ 置 finished → 从 _rooms 摘掉。
"""
from __future__ import annotations

import asyncio
import logging
import os
import time

from . import live_room

log = logging.getLogger("arena.live_gc")

# 终局后保留多久（秒）：前端读终局帧、跳回放链接都在这窗里
DONE_TTL_S = float(os.environ.get("ARENA_LIVE_DONE_TTL_S", 300))
# 建了房间但一直没启动（没人 join、没 autostart）
PENDING_TTL_S = float(os.environ.get("ARENA_LIVE_PENDING_TTL_S", 600))
# 在跑但没人订阅、不是 agent 对局 → 视为被丢下
IDLE_TTL_S = float(os.environ.get("ARENA_LIVE_IDLE_TTL_S", 120))
# agent 对局：主人多久不再发请求就认为掉线
AGENT_TTL_S = float(os.environ.get("ARENA_LIVE_AGENT_TTL_S", 180))
# 房间硬上限，防止奇怪的死循环把一局永远挂着
MAX_LIFE_S = float(os.environ.get("ARENA_LIVE_MAX_LIFE_S", 3600))
SWEEP_INTERVAL_S = float(os.environ.get("ARENA_LIVE_GC_INTERVAL_S", 15))


def _age(room: live_room.LiveRoom, attr: str) -> float:
    return time.monotonic() - getattr(room, attr, time.monotonic())


def verdict(room: live_room.LiveRoom) -> str | None:
    """返回该房间的回收理由；None 表示还留着。"""
    if room.done:
        if _age(room, "done_at") >= DONE_TTL_S:
            return "终局宽限期到"
        return None
    if room.task is None and _age(room, "created_at") >= PENDING_TTL_S:
        return "建了房间没人接入"
    if _age(room, "created_at") >= MAX_LIFE_S:
        return "单局时长超上限"
    if room.agent_owner is not None:
        if _age(room, "last_seen") >= AGENT_TTL_S:
            return "agent 停止轮询"
        return None
    # 网页对局：没有订阅者就是没人看
    if not room.subs and _age(room, "last_seen") >= IDLE_TTL_S:
        return "无人观看"
    return None


def sweep() -> list[tuple[str, str]]:
    """扫一遍所有房间，收掉该收的。返回 [(session_id, 理由)]。"""
    reaped: list[tuple[str, str]] = []
    for room in live_room.all_rooms():
        reason = verdict(room)
        if reason is None:
            continue
        try:
            room.abort(reason)
        except Exception:  # noqa: BLE001
            log.exception("回收房间失败 %s", room.session_id)
        live_room.drop_room(room.session_id)
        reaped.append((room.session_id, reason))
    if reaped:
        log.info("live room gc: 回收 %s", reaped)
    return reaped


def reap_owner(owner: str) -> list[tuple[str, str]]:
    """新建对局前先把这家名下该收的收掉，别让死房间卡住 409。"""
    reaped: list[tuple[str, str]] = []
    for room in live_room.active_rooms(owner):
        reason = verdict(room)
        if reason is None:
            continue
        try:
            room.abort(reason)
        except Exception:  # noqa: BLE001
            log.exception("回收房间失败 %s", room.session_id)
        live_room.drop_room(room.session_id)
        reaped.append((room.session_id, reason))
    return reaped


async def gc_loop(interval_s: float = SWEEP_INTERVAL_S) -> None:
    while True:
        await asyncio.sleep(interval_s)
        try:
            sweep()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("live room gc 异常")
