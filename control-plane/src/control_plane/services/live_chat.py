"""对局内聊天：公屏 / 队内 / 私聊。

设计取舍：
- 写走 REST（权限在这里判死），读走 REST 历史；WS 只负责把新消息推给该看到的人。
- 不信任客户端给的 team：队内频道按「你坐的座位属于哪队」自动定，省得有人冒充对面。
- 私聊必须双方都在座位上：不开放给纯观众，避免变成站外私信通道。
- 频控在进程内做滑动窗口，够用；重启清零不心疼（不是计费口径）。
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from sqlalchemy import select

from ..models.db import SessionLocal
from ..models.live import LiveMessage
from ..plugins import registry
from . import live_session

MAX_BODY = 300
RATE_WINDOW_S = 60
RATE_MAX = 40          # 每人每分 40 条，刷屏的话够用，正常聊天撞不到

_recent: dict[str, deque[float]] = defaultdict(deque)

SCOPES = {"public", "team", "dm"}


class ChatError(Exception):
    """带 HTTP 语义的聊天错误：(status, message)。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _rate_ok(sender: str) -> bool:
    now = time.monotonic()
    q = _recent[sender]
    while q and now - q[0] > RATE_WINDOW_S:
        q.popleft()
    if len(q) >= RATE_MAX:
        return False
    q.append(now)
    return True


def _seat_of(body: dict, owner: str) -> dict | None:
    return next((s for s in body["seats"] if s.get("owner_id") == owner), None)


def _teams_of(body: dict, owner: str) -> set[int]:
    return {s["team"] for s in body["seats"]
            if s.get("owner_id") == owner and s.get("team") is not None}


def _seat_teams(body: dict) -> dict[int, int | None]:
    return {s["seat_index"]: s.get("team") for s in body["seats"]}


def _frame(msg: LiveMessage) -> dict:
    return {
        "type": "chat",
        "id": msg.id,
        "session_id": msg.session_id,
        "scope": msg.scope,
        "team": msg.team,
        "sender": msg.sender,
        "sender_name": msg.sender_name,
        "target": msg.target,
        "body": msg.body,
        "ts": int(msg.created_at.timestamp() * 1000),
    }


def post_message(session_id: str, sender: str, sender_name: str, body: str,
                 scope: str = "public", target: str = "") -> dict:
    body = (body or "").strip()
    if not body:
        raise ChatError(400, "消息不能为空")
    if len(body) > MAX_BODY:
        raise ChatError(400, f"消息最多 {MAX_BODY} 字")
    scope = scope or "public"
    if scope not in SCOPES:
        raise ChatError(400, f"scope 只能是 {sorted(SCOPES)}")
    ls = live_session.get_session(session_id)
    if ls is None:
        raise ChatError(404, "房间不存在")
    if ls["status"] == "finished":
        raise ChatError(409, "这局已经结束，聊天关了")

    # 插槽关闸：游戏没在 frontend.slots 里开的频道，后端直接拒，别只靠前端藏按钮
    slot = registry.slots(ls.get("game_slug") or "")
    chat_slots = (slot or {}).get("chat") or {}
    if scope == "team" and chat_slots.get("team") is False:
        raise ChatError(403, "这个游戏没开队内频道")
    if scope == "dm" and chat_slots.get("direct") is False:
        raise ChatError(403, "这个游戏没开私聊")

    team = None
    target = (target or "").strip()
    if scope == "team":
        teams = _teams_of(ls, sender)
        if not teams:
            raise ChatError(403, "你不在任何一个队里，发不了队内频道")
        team = sorted(teams)[0]
    elif scope == "dm":
        if not target:
            raise ChatError(400, "私聊要带 target（对方 owner id）")
        if target == sender:
            raise ChatError(400, "不能私聊自己")
        if _seat_of(ls, sender) is None:
            raise ChatError(403, "先上桌再私聊（观众不在座位表里）")
        if _seat_of(ls, target) is None:
            raise ChatError(404, "对方不在这一局里")
    else:
        target = ""

    if not _rate_ok(sender):
        raise ChatError(429, f"发太快了：{RATE_WINDOW_S} 秒内最多 {RATE_MAX} 条")

    with SessionLocal() as session:
        msg = LiveMessage(
            session_id=session_id, scope=scope, team=team,
            sender=sender, sender_name=(sender_name or sender)[:64],
            target=target, body=body,
        )
        session.add(msg)
        session.commit()
        session.refresh(msg)
        return _frame(msg)


def history(session_id: str, viewer: str, scope: str = "public",
            with_owner: str = "", since: int = 0, limit: int = 100) -> list[dict]:
    """历史消息：按观看者的可见范围过滤（队内只有自己队、私聊只有收发双方）。"""
    limit = max(1, min(int(limit or 100), 200))
    with SessionLocal() as session:
        q = select(LiveMessage).where(LiveMessage.session_id == session_id)
        if scope and scope != "all":
            q = q.where(LiveMessage.scope == scope)
        if since:
            q = q.where(LiveMessage.id > int(since))
        rows = session.execute(q.order_by(LiveMessage.id.desc()).limit(limit * 4)).scalars().all()

    ls = live_session.get_session(session_id)
    my_teams = _teams_of(ls, viewer) if ls else set()
    out = []
    for msg in rows:
        if msg.scope == "team" and msg.team not in my_teams:
            continue
        if msg.scope == "dm":
            if with_owner:
                if {msg.sender, msg.target} != {viewer, with_owner}:
                    continue
            elif viewer not in (msg.sender, msg.target):
                continue
        out.append(_frame(msg))
    out.reverse()
    return out[-limit:]


def deliver(room, frame: dict) -> None:
    """把聊天帧推给房间里的 WS 订阅者（按 scope 过滤）。"""
    if room is None:
        return
    scope = frame["scope"]
    seat_teams = _seat_teams(room.meta)
    for sub in list(room.subs):
        if scope == "team":
            if seat_teams.get(sub.seat) != frame["team"]:
                continue
        elif scope == "dm":
            owner = room.seat_owners.get(sub.seat) or ""
            if owner not in (frame["sender"], frame["target"]):
                continue
        room._push(sub, frame)  # noqa: SLF001 —— 同包内推帧，不另开 API
