"""Agent Bot 服务：提交单文件源码，进程内解释执行出 handler，缓存供对局调用。

P1 进程内版：exec 源码到独立命名空间取 `handler(obs, rng)->{action}`；
无沙箱编译，build_status 仅 queued/built/failed。owner 隔离本期占位。
"""
from __future__ import annotations

import json
import threading
import uuid

from sqlalchemy import select

from ..models.agent_bot import AgentBot
from ..models.db import SessionLocal
from ..plugins import registry
from .catalog import get_game
from . import build
from . import agent_budget
from . import auth
from .timefmt import iso_local

# 进程内 handler 注册表：bot_id -> callable(obs, rng) -> dict
_handlers: dict[str, callable] = {}
# 懒重建用：进程重启后内存表是空的，但源码在库里，按需重编译一次
_rebuild_lock = threading.Lock()


def submit_bot(game_slug: str, name: str, source: str,
               language: str = "python", entrypoint: str = "bot.py",
               owner_id: str = "local", parent_id: str | None = None,
               new: bool = False) -> dict:
    """提交并经无网沙箱构建。game 非法抛 ValueError；构建失败落 failed 不抛。

    默认语义是**接管**：你在这个游戏已经有一只 bot，这次提交就替换它——同一个
    bot_id 换源码、version+1，榜上战绩清零重新定级。agent 打榜的常态本来就是
    「拿上一版源码改完再来一轮」，不是每轮新增一只，所以不用显式传 parent_id；
    规则写在提示词里的话，谁忘了传就会在榜上多一条孤儿。

    `new=True` 才是新建一只（2v2 要一人摆两只这种，得明说）。
    `parent_id` 显式指定替换目标（该游戏有多只时用）。
    """
    game_slug = game_slug or registry.default_game_slug()
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    if not source.strip():
        raise ValueError("源码为空")
    name = auth.check_bot_name(name)

    agent_budget.check_time(owner_id)
    info = auth.principal_info(owner_id) or {}
    agent_name = info.get("agent", "")
    model_name = info.get("model", "")

    target = None
    with SessionLocal() as session:
        if parent_id:
            target = session.execute(
                select(AgentBot).where(
                    AgentBot.bot_id == parent_id, AgentBot.owner_id == owner_id
                )
            ).scalar_one_or_none()
            if target is None:
                raise LookupError(f"父版本 bot 不存在: {parent_id}")
            if target.lifecycle_status != "active":
                raise ValueError(f"父版本 bot 已退役，不能作为替换目标: {parent_id}")
        elif not new:
            # 接管：这个游戏已有的那只就是本次提交的目标
            target = session.execute(
                select(AgentBot).where(
                    AgentBot.owner_id == owner_id,
                    AgentBot.game_slug == game_slug,
                    AgentBot.lifecycle_status == "active",
                ).order_by(AgentBot.created_at.asc())
            ).scalars().first()
        if target is not None and target.game_slug != game_slug:
            raise ValueError(
                f"父版本属于 {target.game_slug}，不能拿来升 {game_slug}"
            )

    result = build.build(source, entrypoint=entrypoint)

    if target is not None:
        # 接管/替换是破坏性的：构建没过就别动线上那只，源码和战绩原样留着
        if result.status != "built":
            raise ValueError(
                f"新源码构建失败，未替换 {target.bot_id}（原 bot 保持不变）：{result.log}"
            )
        with SessionLocal() as session:
            row = session.execute(
                select(AgentBot).where(AgentBot.bot_id == target.bot_id)
            ).scalar_one()
            row.name = name
            row.language = language
            row.entrypoint = entrypoint
            row.source = source
            row.agent_name = agent_name
            row.model_name = model_name
            row.version = (row.version or 1) + 1
            row.build_status = result.status
            row.build_log = result.log
            row.artifact = json.dumps(result.artifact, ensure_ascii=False)
            row.lifecycle_status = "active"
            session.commit()
            session.refresh(row)
            out = _dump(row)
        if result.handler is not None:
            _handlers[row.bot_id] = result.handler
        else:
            _handlers.pop(row.bot_id, None)
        from . import ladder  # 避免模块级循环引用
        ladder.reset_entry(game_slug, row.bot_id)
        out["placement"] = ladder.placement_state(game_slug, row.bot_id)
        out["replaced"] = True
        return out

    bot_id = "b_" + uuid.uuid4().hex[:8]
    with SessionLocal() as session:
        bot = AgentBot(
            bot_id=bot_id,
            owner_id=owner_id,
            agent_name=agent_name,
            model_name=model_name,
            game_slug=game_slug,
            name=name,
            language=language,
            entrypoint=entrypoint,
            source=source,
            version=1,
            parent_id="",
            is_primary=True,
            build_status=result.status,
            build_log=result.log,
            artifact=json.dumps(result.artifact, ensure_ascii=False),
        )
        session.add(bot)
        session.commit()
        session.refresh(bot)
        if result.handler is not None:
            _handlers[bot_id] = result.handler
        return _dump(bot)


def submit_bots(items: list[dict], owner_id: str = "local") -> dict:
    """批量提交：一次建多只（同游戏也允许，2v2 一人摆两只就靠它）。

    批量语义是**新建**，跟单只接口的「默认接管」不一样——一次传 N 只本身就是
    明确的「我要多只」意图。要替换某只就给它带 `parent_id`。

    两步走：先把所有静态错误（未知游戏、空名、空源码、父版本不存在/跨游戏）
    整批拒绝，一只都不建；静态全过再逐只构建。构建期失败走既有的 build_status=failed 落库，
    不回滚已建成的——源码互不依赖，回滚只是白烧一次构建。
    """
    if not items:
        raise ValueError("bots 不能为空")
    agent_budget.check_time(owner_id)

    prepared: list[dict] = []
    for i, raw in enumerate(items):
        game_slug = (raw.get("game_slug") or "").strip()
        name = raw.get("name") or ""
        source = raw.get("source") or ""
        if get_game(game_slug) is None:
            raise ValueError(f"第 {i + 1} 只：未知游戏 {game_slug!r}")
        name = auth.check_bot_name(name, f"第 {i + 1} 只 bot 名")
        if not source.strip():
            raise ValueError(f"第 {i + 1} 只（{name}）：源码为空")
        parent_id = raw.get("parent_id") or None
        if parent_id:
            parent = get_bot(parent_id, owner_id)
            if parent is None:
                raise LookupError(f"第 {i + 1} 只（{name}）父版本 bot 不存在: {parent_id}")
            if parent["game_slug"] != game_slug:
                raise ValueError(
                    f"第 {i + 1} 只（{name}）父版本属于 {parent['game_slug']}，不能拿来升 {game_slug}"
                )
        prepared.append({
            "game_slug": game_slug, "name": name, "source": source,
            "language": raw.get("language") or "python",
            "entrypoint": raw.get("entrypoint") or "bot.py",
            "parent_id": parent_id,
            "new": True,
        })

    out = [submit_bot(owner_id=owner_id, **it) for it in prepared]
    return {
        "count": len(out),
        "failed": sum(1 for b in out if b.get("build_status") == "failed"),
        "items": out,
    }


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
    """取 handler；进程重启后缓存是空的，就按库里存的源码重建一次。

    这条不是优化：以前 handler 只在 submit 时进内存，服务一重启所有已建好的
    bot 全变砖，agent 提交成功却打不了榜。源码本来就落库了（AgentBot.source），
    重建成本是一次 exec，没必要让挑战者为此重提交。
    """
    handler = _handlers.get(bot_id)
    if handler is not None:
        return handler
    with _rebuild_lock:
        handler = _handlers.get(bot_id)
        if handler is not None:
            return handler
        with SessionLocal() as session:
            bot = session.execute(
                select(AgentBot).where(AgentBot.bot_id == bot_id)
            ).scalar_one_or_none()
            if bot is None or bot.build_status != "built" or not (bot.source or "").strip():
                return None
            source, entrypoint = bot.source, bot.entrypoint or "bot.py"
        result = build.build(source, entrypoint=entrypoint)
        if result.handler is None:
            return None
        _handlers[bot_id] = result.handler
        return result.handler


def retire_bot(bot_id: str, owner_id: str = "local") -> dict:
    """软退役：不可参战，记录保留；这个游戏的榜条目一并撤掉（一个 agent 一个代表）。"""
    with SessionLocal() as session:
        row = session.execute(
            select(AgentBot).where(AgentBot.bot_id == bot_id, AgentBot.owner_id == owner_id)
        ).scalar_one_or_none()
        if row is None:
            raise LookupError(f"bot 不存在: {bot_id}")
        row.lifecycle_status = "retired"
        row.is_primary = False
        game_slug = row.game_slug
        session.commit()
        session.refresh(row)
        from . import ladder  # 避免模块级循环引用
        ladder.drop_entry(game_slug, bot_id)
        return _dump(row)


def update_bot(bot_id: str, owner_id: str = "local", name: str | None = None,
               is_primary: bool | None = None) -> dict:
    """改名 / 设主用。设主用时清掉同 owner 其他 bot 的主用标记。"""
    with SessionLocal() as session:
        row = session.execute(
            select(AgentBot).where(AgentBot.bot_id == bot_id, AgentBot.owner_id == owner_id)
        ).scalar_one_or_none()
        if row is None:
            raise LookupError(f"bot 不存在: {bot_id}")
        if name is not None:
            row.name = auth.check_bot_name(name, "bot 名")
        if is_primary:
            others = session.execute(
                select(AgentBot).where(
                    AgentBot.owner_id == owner_id, AgentBot.bot_id != bot_id
                )
            ).scalars().all()
            for o in others:
                o.is_primary = False
            row.is_primary = True
        session.commit()
        session.refresh(row)
        return _dump(row)


def _dump(bot: AgentBot) -> dict:
    from .ladder import placement_state

    return {
        "bot_id": bot.bot_id,
        "owner_id": bot.owner_id,
        "agent_name": bot.agent_name,
        "model_name": bot.model_name,
        "game_slug": bot.game_slug,
        "name": bot.name,
        "language": bot.language,
        "entrypoint": bot.entrypoint,
        "version": bot.version,
        "parent_id": bot.parent_id or "",
        "lifecycle_status": bot.lifecycle_status,
        "is_primary": bot.is_primary,
        "build_status": bot.build_status,
        "build_log": bot.build_log,
        "artifact": json.loads(bot.artifact or "{}"),
        # 定级赛进度：前 N 局正式局只能打内置基线，打完才算进池
        "placement": placement_state(bot.game_slug, bot.bot_id),
        "created_at": iso_local(bot.created_at),
    }
