"""LiveSession 服务：创建/查询/启动/结束实时观战会话（单机基线版）。

会话绑定 game_slug 与两侧基线对手；WS 驱动器在 T5-2/T5-3 接入。
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from baseline_bots import BOTS

from ..models.db import SessionLocal
from ..models.live import LiveSeat, LiveSession
from ..plugins import registry
from .catalog import get_game

VALID_STATUS = {"pending", "running", "finished"}


def create_session(
    game_slug: str = "grid-forage",
    seat_a: str = "tier1_rule",
    seat_b: str = "tier0_random",
    seed: int | None = None,
    tick_rate_ms: int = 200,
    visibility: str = "public",
    seats: list[str] | None = None,
    owner_id: str = "",
    agent_seat: int | None = None,
    opponent: str = "",
) -> dict:
    """创建一个 pending 会话并写席位。

    席位数默认 2；`seats` 可传 2..N 个，元素是 builtin 档位 id 或 "human"
    （人类/agent 通过 WS 自己出招）。非法游戏/档位抛 ValueError。

    `owner_id` / `agent_seat` 是归属信息：agent 通道开的局一律带上，
    否则这一局在库里没人认领，事后没法算到挑战者头上。
    """
    seat_specs = list(seats) if seats else [seat_a, seat_b]
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    m = registry.get_manifest(game_slug)
    known = {b.id for b in m.backend.builtins} if m else set()
    if game_slug == "grid-forage":
        known |= set(BOTS)
    if not 2 <= len(seat_specs) <= 9:
        raise ValueError("席位数要在 2..9 之间")
    for name in seat_specs:
        if name == "human":
            continue
        if name not in known:
            raise ValueError(f"未知对手档位: {name}（游戏 {game_slug}）")

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    session_id = uuid.uuid4().hex[:12]

    with SessionLocal() as session:
        ls = LiveSession(
            session_id=session_id,
            game_slug=game_slug,
            status="pending",
            seed=seed,
            max_players=len(seat_specs),
            tick_rate_ms=tick_rate_ms,
            visibility=visibility,
            created_by=owner_id or "system",
            owner_id=owner_id,
            agent_seat=agent_seat,
            opponent=opponent,
        )
        session.add(ls)
        session.flush()
        for idx, name in enumerate(seat_specs):
            kind = "human" if name == "human" else "baseline"
            session.add(LiveSeat(session_id=session_id, seat_index=idx, bot_name=name, kind=kind))
        session.commit()
        return _dump(ls, session)


def get_session(session_id: str) -> dict | None:
    with SessionLocal() as session:
        ls = session.execute(
            select(LiveSession).where(LiveSession.session_id == session_id)
        ).scalar_one_or_none()
        if ls is None:
            return None
        return _dump(ls, session)


def start_session(session_id: str) -> dict:
    """置为 running（驱动器接入后由 T5-3 调用）。"""
    return _set_status(session_id, "running")


def finish_session(session_id: str) -> dict:
    """置为 finished 并写结束时间。"""
    with SessionLocal() as session:
        ls = _must(session, session_id)
        ls.status = "finished"
        ls.finished_at = datetime.now(timezone.utc)
        session.commit()
        return _dump(ls, session)


def _set_status(session_id: str, status: str) -> dict:
    with SessionLocal() as session:
        ls = _must(session, session_id)
        ls.status = status
        session.commit()
        return _dump(ls, session)


def owner_handle(owner_id: str) -> str | None:
    """owner 的展示名（handle）。在线对局里 agent 座位叫 "human"，
    榜单得记在人头上，不能记成 human。"""
    from ..models.agent_identity import AgentIdentity
    try:
        with SessionLocal() as session:
            row = session.execute(
                select(AgentIdentity).where(AgentIdentity.owner_id == owner_id)
            ).scalar_one_or_none()
            return row.handle if row else None
    except Exception:  # noqa: BLE001
        return None


def record_run(session_id: str, **stats) -> None:
    """终局写单局埋点（一局一行，写失败不能把收尾带崩）。

    可写字段：self_actions / self_accepted / self_fallbacks / iters_used /
    decision_ms_sum / decision_ms_max / score / rank / result / finish_reason。
    """
    allowed = {
        "self_actions", "self_accepted", "self_fallbacks", "iters_used",
        "decision_ms_sum", "decision_ms_max", "score", "rank", "result",
        "finish_reason",
    }
    try:
        with SessionLocal() as session:
            ls = _must(session, session_id)
            for k, v in stats.items():
                if k in allowed and v is not None:
                    setattr(ls, k, v)
            session.commit()
    except Exception:  # noqa: BLE001
        pass


def _turns_of(session, session_id: str) -> int | None:
    from ..models.replay import Replay  # 局部导入，避免循环
    r = session.execute(select(Replay).where(Replay.match_id == session_id)).scalar_one_or_none()
    return r.turns if r is not None else None


def _must(session, session_id: str) -> LiveSession:
    ls = session.execute(
        select(LiveSession).where(LiveSession.session_id == session_id)
    ).scalar_one_or_none()
    if ls is None:
        raise LookupError(f"会话不存在: {session_id}")
    return ls


def _dump(ls: LiveSession, session) -> dict:
    seats = session.execute(
        select(LiveSeat).where(LiveSeat.session_id == ls.session_id).order_by(LiveSeat.seat_index)
    ).scalars().all()
    return {
        "session_id": ls.session_id,
        "game_slug": ls.game_slug,
        "status": ls.status,
        "seed": ls.seed,
        "max_players": ls.max_players,
        "tick_rate_ms": ls.tick_rate_ms,
        "visibility": ls.visibility,
        "created_at": ls.created_at.isoformat() if ls.created_at else None,
        "finished_at": ls.finished_at.isoformat() if ls.finished_at else None,
        # 回合数从回放表取（LiveSession 不存这个字段，避免改表）
        "turns": _turns_of(session, ls.session_id),
        "seats": [
            {"seat_index": s.seat_index, "bot_name": s.bot_name, "kind": s.kind, "status": s.status}
            for s in seats
        ],
    }
