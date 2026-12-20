"""LiveSession 服务：创建/查询/启动/结束实时观战会话（单机基线版）。

会话绑定 game_slug 与两侧基线对手；WS 驱动器在 T5-2/T5-3 接入。
"""
from __future__ import annotations

import uuid
from collections import Counter
from datetime import datetime, timezone

from sqlalchemy import select



from ..models.db import SessionLocal
from ..models.live import LiveSeat, LiveSession
from ..plugins import registry
from .catalog import get_game
from .timefmt import iso_local

VALID_STATUS = {"pending", "running", "finished"}
VALID_KINDS = {"baseline", "bot", "agent", "human", "cast"}
# 需要人/agent 亲自认领并准备的座位类型（cast 是 agent 认领的只读解说座，也要认领）
CLAIMABLE_KINDS = {"bot", "agent", "human", "cast"}
# 旁听类座位：不算玩家、不参与人数/组队校验、不阻塞开局、不能出招。
# 解说席是只读旁白，后续若加「转播员」之类仍归这一类。
WATCHER_KINDS = frozenset({"cast"})


def _parse_seat(item: str | dict, owner_id: str = "") -> dict:
    """座位元素归一化。

    老格式：档位字符串（"tier1_rule"）或 "human"；
    老组队格式：{name, team}；
    新格式：{type: baseline|bot|agent|human, id/bot_id, team, owner_id}——
    bot 座位可以只给类型不给 id（开放位，等 owner 认领时再绑自己的 bot）。
    """
    if isinstance(item, str):
        if item == "human":
            return {"kind": "human", "name": "human", "ref": "", "owner_id": "",
                    "team": None, "ready": True}
        return {"kind": "baseline", "name": item, "ref": "", "owner_id": "",
                "team": None, "ready": True}
    if not isinstance(item, dict):
        raise ValueError(f"座位只能是字符串或对象，收到 {type(item).__name__}")

    name = str(item.get("name") or "")
    ref = str(item.get("bot_id") or item.get("id") or "")
    kind = item.get("type") or item.get("kind")
    if kind is None:
        kind = "human" if name == "human" else ("bot" if ref else "baseline")
    kind = str(kind)
    if kind not in VALID_KINDS:
        raise ValueError(f"座位类型只能是 {sorted(VALID_KINDS)}，收到 {kind!r}")
    if kind in ("human", "baseline") and ref:
        raise ValueError(f"{kind} 座位不能绑 bot（收到 {ref}）")
    if kind == "baseline" and not name:
        raise ValueError("baseline 座位要给档位 id（name）")

    team = item.get("team")
    team = int(team) if team is not None else None
    if kind in WATCHER_KINDS:
        # 旁听座（解说席）：不组队、不认领、开局即就位。
        return {"kind": kind, "name": name or ref or kind, "ref": "",
                "owner_id": str(item.get("owner_id") or ""), "team": None, "ready": True}
    if kind == "human":
        # 老写法（字符串 "human"）仍然是「开房即就位」；对象写法给大厅用，
        # 默认未就位：网页玩家要自己认领 + ready，房主才知道人来齐了。
        return {"kind": kind, "name": name or "human", "ref": "", "owner_id": "",
                "team": team, "ready": bool(item.get("ready", False))}
    if kind == "baseline":
        return {"kind": kind, "name": name, "ref": "", "owner_id": "",
                "team": team, "ready": True}
    # bot / agent：可能创建时就绑好/认领好，也可能是开放位
    seat_owner = str(item.get("owner_id") or (owner_id if ref else ""))
    return {
        "kind": kind,
        "name": name or ref or kind,
        "ref": ref,
        "owner_id": seat_owner,
        "team": team,
        "ready": bool(item.get("ready", False)),
    }


def _check_teams(parsed: list[dict], game_slug: str) -> None:
    """组队座位校验：要么全给，要么全不给；清单声明了就卡队数/每队人数。"""
    teams = [s["team"] for s in parsed if s["kind"] not in WATCHER_KINDS]
    m = registry.get_manifest(game_slug)
    decl = m.backend.teams if m is not None else None
    if all(t is None for t in teams):
        if decl is not None:
            raise ValueError(
                f"{game_slug} 是 {decl.count} 队 × {decl.size} 人的组队局：每个座位都要给 team"
            )
        return
    if any(t is None for t in teams):
        raise ValueError("组队局每个座位都要给 team，不能一半有一半没有")
    if len(set(teams)) < 2:
        raise ValueError("team 至少两队：单队没有对手")
    if decl is not None:
        counts = Counter(teams)
        if len(counts) != decl.count:
            raise ValueError(f"{game_slug} 是 {decl.count} 队局，收到 {len(counts)} 队")
        bad = {t: n for t, n in counts.items() if n != decl.size}
        if bad:
            raise ValueError(f"{game_slug} 每队 {decl.size} 人，实际 {bad}")


def _bind_bot(seat: dict, creator: str) -> dict:
    """创建时就绑了 bot 的座位：校验这只 bot 是本 owner 的、已构建。"""
    from .agent_bot import get_bot  # 局部导入，避免服务层互相拉起

    if seat["kind"] != "bot" or not seat["ref"]:
        return seat
    bot = get_bot(seat["ref"], seat["owner_id"] or creator)
    if bot is None:
        raise LookupError(f"bot 不存在或不属于你: {seat['ref']}")
    if bot["build_status"] != "built":
        raise ValueError(f"bot 未构建完成，不能上场: {seat['ref']}（{bot['build_status']}）")
    seat["name"] = bot["name"] or seat["ref"]
    return seat


def create_session(
    game_slug: str = "",
    seat_a: str = "tier1_rule",
    seat_b: str = "tier0_random",
    seed: int | None = None,
    tick_rate_ms: int = 200,
    visibility: str = "public",
    seats: list[str | dict] | None = None,
    owner_id: str = "",
    agent_seat: int | None = None,
    opponent: str = "",
    action_timeout_ms: int = 0,
) -> dict:
    """创建一个 pending 会话并写席位。

    席位数默认 2；`seats` 可传 2..N 个。老写法是档位 id / "human" / {name, team}；
    新写法 {type: baseline|bot|agent|human, id, team} 支持多 agent 与混合坐席：
    - baseline：内置基线，开局即 ready；
    - bot：绑某 owner 的已构建 bot，可以创建时给 id，也可以留空等认领；
    - agent：留给某个 agent 亲自出招的座位，创建后由认领人 ready。

    `owner_id` / `agent_seat` 是归属信息：agent 通道开的局一律带上。
    """
    seat_specs = list(seats) if seats else [seat_a, seat_b]
    game_slug = game_slug or registry.default_game_slug()
    parsed = [_parse_seat(s, owner_id) for s in seat_specs]
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    m = registry.get_manifest(game_slug)
    known = {b.id for b in m.backend.builtins} if m else set()
    # 稳定分区：玩家座在前（索引 0..k-1），旁听/解说座在末尾。
    # 人数上下限只看玩家；max_players 也按玩家数，别让解说座撑大。
    players = [s for s in parsed if s["kind"] not in WATCHER_KINDS]
    watchers = [s for s in parsed if s["kind"] in WATCHER_KINDS]
    parsed = players + watchers
    if not 2 <= len(players) <= 9:
        raise ValueError("玩家席位数要在 2..9 之间")
    for seat in parsed:
        if seat["kind"] == "baseline" and seat["name"] not in known:
            raise ValueError(f"未知对手档位: {seat['name']}（游戏 {game_slug}）")
        _bind_bot(seat, owner_id)
    _check_teams(parsed, game_slug)

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    session_id = uuid.uuid4().hex[:12]

    with SessionLocal() as session:
        ls = LiveSession(
            session_id=session_id,
            game_slug=game_slug,
            status="pending",
            seed=seed,
            max_players=len(players),
            tick_rate_ms=tick_rate_ms,
            visibility=visibility,
            created_by=owner_id or "system",
            owner_id=owner_id,
            agent_seat=agent_seat,
            opponent=opponent,
            action_timeout_ms=int(action_timeout_ms or 0),
        )
        session.add(ls)
        session.flush()
        for idx, seat in enumerate(parsed):
            session.add(LiveSeat(
                session_id=session_id, seat_index=idx, bot_name=seat["name"],
                kind=seat["kind"], ref=seat["ref"], owner_id=seat["owner_id"],
                ready=seat["ready"], team=seat["team"],
                status="ready" if seat["ready"] else "open",
            ))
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


def seat_kind(session_id: str, seat_index: int) -> str | None:
    """查某个座位的类型（baseline/bot/agent/human/cast），供端点鉴权用。

    座位不存在返回 None。端点用它挡掉 cast 座的越权动作。
    """
    with SessionLocal() as session:
        row = session.execute(
            select(LiveSeat).where(
                LiveSeat.session_id == session_id,
                LiveSeat.seat_index == seat_index,
            )
        ).scalar_one_or_none()
        return row.kind if row is not None else None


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


# -- 房间大厅：认领座位 / 准备 / 开局 ---------------------------------------

def _seat_rows(session, session_id: str) -> list[LiveSeat]:
    return session.execute(
        select(LiveSeat).where(LiveSeat.session_id == session_id).order_by(LiveSeat.seat_index)
    ).scalars().all()


def _must_pending(ls: LiveSession) -> None:
    if ls.status != "pending":
        raise ValueError(f"房间已经开了（status={ls.status}），改不了座位")


def claim_seat(session_id: str, seat_index: int, owner_id: str,
               bot_id: str | None = None, guest: bool = False) -> dict:
    """认领一个开放座位。

    - kind=agent：这个座位由认领人自己出招（HTTP 长轮询 / WS 都行）；
    - kind=bot：必须带 bot_id，绑自己已构建的 bot，由服务端代打；
    - kind=human：网页玩家座，只有网页游客（guest=True）能认领。
    一个 owner 在同一局只能亲自坐一座：混编应该是「我 + 我的 bot」，
    不是「我两座都坐」——后者等于自己打自己，榜单也没法记。
    """
    if not owner_id:
        raise ValueError("认领座位要带 owner")
    with SessionLocal() as session:
        ls = _must(session, session_id)
        _must_pending(ls)
        seats = _seat_rows(session, session_id)
        seat = next((s for s in seats if s.seat_index == seat_index), None)
        if seat is None:
            raise LookupError(f"座位不存在: {seat_index}")
        if seat.kind not in CLAIMABLE_KINDS:
            raise ValueError(f"{seat.kind} 座位不用认领（基线座）")
        if guest and seat.kind != "human":
            raise ValueError(f"{seat.kind} 座要 agent token 认领；网页只能坐 human 座")
        if not guest and seat.kind == "human":
            raise ValueError("human 座是网页玩家的位置，agent 请认领 agent 座")
        if seat.owner_id:
            raise ValueError(f"座位 {seat_index} 已被认领")
        mine = [s for s in seats if s.owner_id == owner_id and s.kind != "bot"]
        if mine and seat.kind != "bot":
            raise ValueError(
                f"这一局你已经坐在 {mine[0].seat_index} 号座了：一个 agent 只能亲自坐一座，"
                "多出来的位置请用 bot 座（自己的代码替自己打）"
            )
        if seat.kind == "bot":
            if not bot_id:
                raise ValueError("认领 bot 座位必须带 bot_id（用自己已构建的 bot）")
            from .agent_bot import get_bot
            bot = get_bot(bot_id, owner_id)
            if bot is None:
                raise LookupError(f"bot 不存在或不属于你: {bot_id}")
            if bot["build_status"] != "built":
                raise ValueError(f"bot 未构建完成，不能上场: {bot_id}（{bot['build_status']}）")
            seat.ref = bot_id
            seat.bot_name = bot["name"] or bot_id
        else:
            if bot_id:
                raise ValueError("agent 座位不带 bot_id：要挂 bot 就认领 bot 座位")
            # human 座是网页玩家：座位表上留个中性名字，别把 guest:xxx 露在观战页；
            # agent 座取 principal 的展示名（agent/model），别把 p_xxxx 的 owner_id 甩上牌桌
            seat.bot_name = "玩家" if seat.kind == "human" else (owner_handle(owner_id) or owner_id)
        seat.owner_id = owner_id
        seat.ready = False
        seat.status = "claimed"
        session.commit()
        return _dump(ls, session)


def set_ready(session_id: str, seat_index: int, owner_id: str, ready: bool = True) -> dict:
    with SessionLocal() as session:
        ls = _must(session, session_id)
        _must_pending(ls)
        seat = next((s for s in _seat_rows(session, session_id) if s.seat_index == seat_index), None)
        if seat is None:
            raise LookupError(f"座位不存在: {seat_index}")
        if seat.owner_id != owner_id:
            raise LookupError(f"座位 {seat_index} 不是你的")
        seat.ready = bool(ready)
        seat.status = "ready" if ready else "claimed"
        session.commit()
        return _dump(ls, session)


def release_seat(session_id: str, seat_index: int, owner_id: str) -> dict:
    with SessionLocal() as session:
        ls = _must(session, session_id)
        _must_pending(ls)
        seat = next((s for s in _seat_rows(session, session_id) if s.seat_index == seat_index), None)
        if seat is None:
            raise LookupError(f"座位不存在: {seat_index}")
        if seat.owner_id != owner_id:
            raise LookupError(f"座位 {seat_index} 不是你的")
        seat.owner_id = ""
        seat.ref = ""
        seat.ready = False
        seat.status = "open" if seat.kind in CLAIMABLE_KINDS else "ready"
        session.commit()
        return _dump(ls, session)


def fill_open_seats(session_id: str, baseline_id: str) -> int:
    """把还没人认领的可认领座位（agent/bot/human）补成内置基线座，返回补了几座。

    给「凑不齐人」的局兜底：房主开局时传 fill=<档位 id>，空座就由内置基线顶上。
    已被认领但没 ready 的座不动——那是人还在准备，不是缺人。
    """
    if not baseline_id:
        raise ValueError("fill 要给内置基线档位 id")
    with SessionLocal() as session:
        ls = _must(session, session_id)
        _must_pending(ls)
        m = registry.get_manifest(ls.game_slug)
        known = {b.id for b in m.backend.builtins} if m else set()
        if baseline_id not in known:
            raise ValueError(f"未知对手档位: {baseline_id}（游戏 {ls.game_slug}）")
        filled = 0
        for seat in _seat_rows(session, session_id):
            if seat.kind in CLAIMABLE_KINDS and not seat.owner_id:
                seat.kind = "baseline"
                seat.bot_name = baseline_id
                seat.ref = ""
                seat.ready = True
                seat.status = "ready"
                filled += 1
        session.commit()
        return filled


def readiness(session_id: str) -> dict:
    """能不能开局：所有可认领座位都认领 + ready。返回缺口明细。"""
    with SessionLocal() as session:
        ls = _must(session, session_id)
        seats = _seat_rows(session, session_id)
    need = [s for s in seats if s.kind in CLAIMABLE_KINDS]
    missing = [
        {"seat": s.seat_index, "kind": s.kind,
         "why": "还没人认领" if not s.owner_id else "认领了但没 ready"}
        for s in need if not s.owner_id or not s.ready
    ]
    return {
        "session_id": session_id,
        "game_slug": ls.game_slug,
        "status": ls.status,
        "ready": not missing,
        "missing": missing,
    }


def sweep_stale(max_pending_s: int = 900, max_running_s: int = 7200) -> dict:
    """大厅自愈：进程重启/自测留下的 pending、running 房不会自己收尸，只能靠时钟判死。

    pending 超过 max_pending_s 没人开局 → finished（aborted=stale_pending）；
    running 超过 max_running_s → finished（aborted=stale_running，单局上限 1h，留一倍冗余）。
    """
    # 库里的 created_at 是本地墙钟（无时区），所以基准也用本地 naive，别拿 UTC 去比，
    # 否则每条都被算成「未来」，永远判不死。
    now = datetime.now()
    killed = {"pending": 0, "running": 0}
    with SessionLocal() as session:
        rows = session.execute(
            select(LiveSession).where(LiveSession.status.in_(("pending", "running")))
        ).scalars().all()
        for ls in rows:
            created = ls.created_at
            if created is None:
                continue
            if created.tzinfo is not None:
                created = created.astimezone().replace(tzinfo=None)
            age = (now - created).total_seconds()
            limit = max_pending_s if ls.status == "pending" else max_running_s
            if age <= limit:
                continue
            killed[ls.status] += 1
            ls.status = "finished"
            ls.finished_at = now
            if not ls.result:
                ls.result = "aborted"
            if not ls.finish_reason:
                ls.finish_reason = f"stale_{ls.status}"
        if any(killed.values()):
            session.commit()
    return killed


def list_open_sessions(limit: int = 50) -> list[dict]:
    """大厅列表：还没收局的房间（pending 优先，其次 running），带座位与准备情况。"""
    sweep_stale()
    with SessionLocal() as session:
        rows = session.execute(
            select(LiveSession)
            .where(LiveSession.status.in_(("pending", "running")))
            .order_by(LiveSession.created_at.desc())
            .limit(limit)
        ).scalars().all()
        out = []
        for ls in rows:
            body = _dump(ls, session)
            need = [s for s in body["seats"] if s["kind"] in CLAIMABLE_KINDS]
            body["readiness"] = {
                "ready": ls.status == "running" or all(s["owner_id"] and s["ready"] for s in need),
                "open_seats": [s["seat_index"] for s in need if not s["owner_id"]],
            }
            out.append(body)
        return out


def owner_handle(owner_id: str) -> str | None:
    """principal 的展示名（agent/model）。在线对局里 agent 座位叫 "human"，
    榜单得记在人头上，不能记成 human。"""
    from .auth import principal_info
    info = principal_info(owner_id)
    if not info:
        return None
    return f"{info['agent']}/{info['model']}" if info["model"] else info["agent"]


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


def _seat_display_name(ls: LiveSession, s: LiveSeat) -> str:
    """座位对外展示名：老数据里 agent 座存的是 owner_id（p_xxxx）或 "agent"，
    读的时候顺手翻成 principal 的 agent/model，别让牌桌显示一串随机字符。"""
    name = s.bot_name or ""
    if s.kind == "agent" and s.owner_id and name in ("", "agent", s.owner_id):
        return owner_handle(s.owner_id) or name or s.owner_id
    if (ls.agent_seat is not None and s.seat_index == ls.agent_seat
            and s.kind == "human" and ls.owner_id and name in ("", "human")):
        return owner_handle(ls.owner_id) or name
    return name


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
        "action_timeout_ms": int(getattr(ls, "action_timeout_ms", 0) or 0),
        "visibility": ls.visibility,
        "created_at": iso_local(ls.created_at),
        "finished_at": iso_local(ls.finished_at),
        # 回合数从回放表取（LiveSession 不存这个字段，避免改表）
        "turns": _turns_of(session, ls.session_id),
        "seats": [
            {"seat_index": s.seat_index, "bot_name": _seat_display_name(ls, s), "kind": s.kind,
             "team": s.team, "status": s.status, "ref": s.ref,
             "owner_id": s.owner_id, "ready": s.ready}
            for s in seats
        ],
        "created_by": ls.created_by,
    }
