"""Agent Bot 服务：提交单文件源码，进程内解释执行出 handler，缓存供对局调用。

P1 进程内版：exec 源码到独立命名空间取 `handler(obs, rng)->{action}`；
无沙箱编译，build_status 仅 queued/built/failed。owner 隔离本期占位。
"""
from __future__ import annotations

import uuid

from sqlalchemy import select

from ..models.agent_bot import AgentBot
from ..models.db import SessionLocal
from .catalog import get_game

# 进程内 handler 注册表：bot_id -> callable(obs, rng) -> dict
_handlers: dict[str, callable] = {}


def _compile(source: str) -> tuple[callable | None, str]:
    """exec 源码，返回 handler 与错误日志。成功 handler 非 None。"""
    ns: dict = {}
    try:
        exec(compile(source, "<agent_bot>", "exec"), ns)
    except Exception as e:  # noqa: BLE001
        return None, f"compile error: {type(e).__name__}: {e}"
    handler = ns.get("handler")
    if not callable(handler):
        return None, "源码未定义可调用 handler(obs, rng)"
    return handler, ""


def submit_bot(game_slug: str, name: str, source: str,
               language: str = "python", entrypoint: str = "bot.py",
               owner_id: str = "local") -> dict:
    """提交并构建。game 非法抛 ValueError；构建失败落 failed 不抛。"""
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    if not source.strip():
        raise ValueError("源码为空")

    handler, log = _compile(source)
    bot_id = "b_" + uuid.uuid4().hex[:8]
    build_status = "built" if handler is not None else "failed"

    with SessionLocal() as session:
        bot = AgentBot(
            bot_id=bot_id,
            owner_id=owner_id,
            game_slug=game_slug,
            name=name,
            language=language,
            entrypoint=entrypoint,
            source=source,
            build_status=build_status,
            build_log=log,
        )
        session.add(bot)
        session.commit()
        session.refresh(bot)
        if handler is not None:
            _handlers[bot_id] = handler
        return _dump(bot)


def list_bots(owner_id: str = "local", game_slug: str | None = None) -> list[dict]:
    with SessionLocal() as session:
        stmt = select(AgentBot).where(AgentBot.owner_id == owner_id).order_by(AgentBot.created_at.desc())
        if game_slug:
            stmt = stmt.where(AgentBot.game_slug == game_slug)
        rows = session.execute(stmt).scalars().all()
        return [_dump(b) for b in rows]


def get_bot(bot_id: str, owner_id: str = "local") -> dict | None:
    with SessionLocal() as session:
        bot = session.execute(
            select(AgentBot).where(AgentBot.bot_id == bot_id, AgentBot.owner_id == owner_id)
        ).scalar_one_or_none()
        return _dump(bot) if bot else None


def get_handler(bot_id: str) -> callable | None:
    return _handlers.get(bot_id)


def _dump(bot: AgentBot) -> dict:
    return {
        "bot_id": bot.bot_id,
        "owner_id": bot.owner_id,
        "game_slug": bot.game_slug,
        "name": bot.name,
        "language": bot.language,
        "entrypoint": bot.entrypoint,
        "version": bot.version,
        "build_status": bot.build_status,
        "build_log": bot.build_log,
        "created_at": bot.created_at.isoformat() if bot.created_at else None,
    }
