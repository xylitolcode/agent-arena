"""榜单服务：按游戏分榜（per-game ELO），对局后更新双方 rating 与战绩。

口径（2026-12 起）：
- 写：新对局只写「游戏榜」`ladders.name = "g:<game_slug>"`，斗地主的分只和斗地主比；
- 读：`/api/ladder?game_slug=` 拿单游戏榜；不带参数给全站合并视图（按局数加权
  平均 rating，W/L/D 相加，只用于总览，不参与匹配）；
- 历史：老数据全在 `default` 一张榜里，靠 `tools/migrate_per_game_ladder.py`
  按 `agent_matches` 时间序重放迁到各游戏榜，迁移后 `default` 停写、只留作旧快照。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import select
from ..models import elo as elo_mod
from ..models.db import SessionLocal
from ..models.agent_bot import AgentBot
from ..models.agent_app import AgentApp
from ..models.agent_principal import AgentPrincipal
from ..models.ladder import Ladder, LadderEntry

DEFAULT_LADDER = "default"
GAME_LADDER_PREFIX = "g:"

# 定级赛：新 bot 在某个游戏榜上前 N 局只跟内置基线打，算初分。
# 3 局是拿 manifest 的验证预算换来的经验值——斗地主一局约 40~70 手，
# 3 局足够把初分拉开，又不会吃掉 10 次 runs 的一半。
PLACEMENT_ROUNDS = 3


def placement_state(game_slug: str, bot_id: str) -> dict:
    """该 bot 在这个游戏榜上的定级进度（派生算，不落库，老数据自动生效）。"""
    with SessionLocal() as session:
        ladder = session.execute(
            select(Ladder).where(Ladder.name == game_ladder_name(game_slug))
        ).scalar_one_or_none()
        played = 0
        if ladder is not None:
            entry = session.execute(
                select(LadderEntry).where(
                    LadderEntry.ladder_id == ladder.id, LadderEntry.bot_name == bot_id
                )
            ).scalar_one_or_none()
            played = entry.matches_played if entry is not None else 0
    played = min(played, PLACEMENT_ROUNDS)
    return {
        "required": PLACEMENT_ROUNDS,
        "played": played,
        "remaining": max(0, PLACEMENT_ROUNDS - played),
        "provisional": played < PLACEMENT_ROUNDS,
    }


def game_ladder_name(game_slug: str) -> str:
    return f"{GAME_LADDER_PREFIX}{game_slug}"


def reset_entry(game_slug: str, bot_id: str) -> None:
    """替换 bot 后清这张榜上的战绩：回初分、重新定级。

    bot_id 不变，所以榜单行还是同一行，只是从 0 场重来——替换等于把旧的
    成绩作废，别让「换一版源码」变成「换一版源码 + 继承旧分」。
    对局历史在回放里留档，榜上不追。
    """
    with SessionLocal() as session:
        ladder = _get_ladder(session, game_ladder_name(game_slug))
        entry = session.execute(
            select(LadderEntry).where(
                LadderEntry.ladder_id == ladder.id, LadderEntry.bot_name == bot_id
            )
        ).scalar_one_or_none()
        if entry is None:
            return
        entry.rating = elo_mod.START_RATING
        entry.rd = 350.0
        entry.matches_played = 0
        entry.wins = 0
        entry.losses = 0
        entry.draws = 0
        session.commit()


def slug_of_ladder(ladder_name: str) -> str | None:
    """榜名 → game_slug；非游戏榜返回 None。"""
    if ladder_name.startswith(GAME_LADDER_PREFIX):
        return ladder_name[len(GAME_LADDER_PREFIX):]
    return None


def _principal_by_owner(session, owner_id: str) -> dict | None:
    """owner_id → {agent, model}；查不到返回 None。"""
    if not owner_id:
        return None
    p = session.execute(
        select(AgentPrincipal).where(AgentPrincipal.owner_id == owner_id)
    ).scalar_one_or_none()
    if p is None:
        return None
    app = session.get(AgentApp, p.app_id)
    return {"agent": app.name if app else "", "model": p.model_name}


def _principal_label(info: dict | None) -> str:
    if not info:
        return ""
    return f"{info['agent']}/{info['model']}" if info["model"] else info["agent"]


def _identity_map(session, names: list[str]) -> dict[str, dict]:
    """榜上键 → 三级归属：{agent, model, bot_name, kind}。

    榜单有两种键并存：提交型 bot（b_ 前缀）和 live 结算直接记的
    principal.owner_id（p_ 前缀）。早期 bot 的 id 不靠前缀猜，按库里有没有这只判定。
    """
    ids = [n for n in names if n]
    bots: dict[str, AgentBot] = {}
    if ids:
        bots = {
            b.bot_id: b
            for b in session.execute(
                select(AgentBot).where(AgentBot.bot_id.in_(ids))
            ).scalars().all()
        }
    out: dict[str, dict] = {}
    for n in names:
        b = bots.get(n)
        if b is not None:
            out[n] = {
                "agent": b.agent_name or "",
                "model": b.model_name or "",
                "bot_name": b.name or "",
                "kind": "bot",
            }
            continue
        info = _principal_by_owner(session, n) if n.startswith("p_") else None
        if info is not None:
            out[n] = {
                "agent": info["agent"], "model": info["model"], "bot_name": "",
                "kind": "human",
            }
    return out


def display_names(session, names: list[str]) -> dict[str, str]:
    """bot_id -> 「agent/model·bot 名」。榜单内部仍按 bot_id 计分，展示用这个。"""
    ids = [n for n in names if n and n.startswith("b_")]
    if not ids:
        return {}
    bots = session.execute(select(AgentBot).where(AgentBot.bot_id.in_(ids))).scalars().all()
    out = {}
    for b in bots:
        owner = f"{b.agent_name}/{b.model_name}" if b.model_name else (b.agent_name or b.owner_id)
        out[b.bot_id] = f"{owner}/{b.name}" if b.agent_name else b.name
    return out


def _owners_of(session, names: list[str]) -> dict[str, dict]:
    """榜上键 → 所属 agent（owner / 展示名 / 是 bot 还是人 / 是否主用）。

    榜单有两种键并存：提交型 bot 和 live 结算直接记的 principal.owner_id。
    早期 bot 的 id 不是 `b_` 前缀，所以按**库里有没有这只**判定，不靠前缀猜。
    """
    ids = [n for n in names if n]
    bots: dict[str, AgentBot] = {}
    if ids:
        bots = {
            b.bot_id: b
            for b in session.execute(
                select(AgentBot).where(AgentBot.bot_id.in_(ids))
            ).scalars().all()
        }

    out: dict[str, dict] = {}
    for n in names:
        b = bots.get(n)
        if b is not None:
            label = f"{b.agent_name}/{b.model_name}" if b.model_name else (b.agent_name or b.owner_id)
            out[n] = {
                "owner": b.owner_id,
                "handle": label,
                "is_primary": bool(b.is_primary),
                "game_slug": b.game_slug,
                "kind": "bot",
            }
            continue
        # human 条目：在线挑战落的是 principal.owner_id（p_ 前缀）
        info = _principal_by_owner(session, n) if n.startswith("p_") else None
        if info is not None:
            out[n] = {
                "owner": n,
                "handle": _principal_label(info),
                "is_primary": False,
                "game_slug": None,
                "kind": "human",
            }
    return out


def _collapse_by_owner(items: list[dict], owners: dict[str, dict]) -> list[dict]:
    """一个 agent 只留一条代表：取该 agent 在这张榜上分最高的那只。

    内置基线不是 agent，各自成行不参与归并。被折叠的写进 siblings，
    前端要展开就展开，榜单头部永远是一个 agent 一个位置。
    """
    groups: dict[str, list[dict]] = {}
    keep: list[dict] = []
    for it in items:
        info = owners.get(it["bot_id"])
        if it.get("builtin") or info is None:
            keep.append(it)
            continue
        groups.setdefault(info["owner"], []).append(it)

    for owner, rows in groups.items():
        handle = owners[rows[0]["bot_id"]]["handle"]
        # 代表取分最高的那只：榜单反映这个 agent 在本游戏的最高战力，
        # 也堵住「用低分主用把高分藏起来」的路。同分才看主用标记。
        pool = sorted(
            rows,
            key=lambda x: (-x["rating"], -x["played"], not owners[x["bot_id"]]["is_primary"]),
        )
        rep = pool[0]
        rep["owner"] = handle
        rep["primary"] = owners[rep["bot_id"]]["is_primary"]
        rep["siblings"] = [
            {
                "bot_id": it["bot_id"], "bot_name": it["bot_name"], "rating": it["rating"],
                "played": it["played"], "wins": it["wins"],
                "losses": it["losses"], "draws": it["draws"],
            }
            for it in rows if it is not rep
        ]
        keep.append(rep)
    return keep


def drop_entry(game_slug: str, bot_id: str) -> None:
    """退役时把榜条目一并撤掉：一个 agent 一个游戏只留一个代表，
    留着一只退役 bot 的成绩在那，榜单上就又变成两条了。回放里仍可查历史。"""
    with SessionLocal() as session:
        ladder = session.execute(
            select(Ladder).where(Ladder.name == game_ladder_name(game_slug))
        ).scalar_one_or_none()
        if ladder is None:
            return
        entry = session.execute(
            select(LadderEntry).where(
                LadderEntry.ladder_id == ladder.id, LadderEntry.bot_name == bot_id
            )
        ).scalar_one_or_none()
        if entry is not None:
            session.delete(entry)
            session.commit()


def _get_ladder(session, name: str = DEFAULT_LADDER) -> Ladder:
    ladder = session.execute(select(Ladder).where(Ladder.name == name)).scalar_one_or_none()
    if ladder is None:
        ladder = Ladder(name=name, elo_k=elo_mod.K_FACTOR)
        session.add(ladder)
        session.flush()
    return ladder


def _get_entry(session, ladder_id: int, bot_name: str) -> LadderEntry:
    entry = session.execute(
        select(LadderEntry).where(
            LadderEntry.ladder_id == ladder_id, LadderEntry.bot_name == bot_name
        )
    ).scalar_one_or_none()
    if entry is None:
        entry = LadderEntry(ladder_id=ladder_id, bot_name=bot_name, rating=elo_mod.START_RATING)
        session.add(entry)
        session.flush()
    return entry


def apply_result(
    bot_a: str,
    bot_b: str,
    score_a: float,
    game_slug: str | None = None,
    ladder_name: str | None = None,
) -> dict:
    """对局后更新双方 rating 与战绩。score_a: 胜1 / 平0.5 / 负0。

    `game_slug` 给定时写该游戏榜（推荐，所有新调用点都该传）；
    `ladder_name` 只在迁移/补数据时直接指定榜名；两者都空则退回 default。
    """
    if game_slug:
        name = game_ladder_name(game_slug)
    else:
        name = ladder_name or DEFAULT_LADDER
    with SessionLocal() as session:
        ladder = _get_ladder(session, name)
        ea = _get_entry(session, ladder.id, bot_a)
        eb = _get_entry(session, ladder.id, bot_b)

        new_a, new_b = elo_mod.update(float(ea.rating), float(eb.rating), score_a, ladder.elo_k)
        ea.rating, eb.rating = new_a, new_b

        ea.matches_played += 1
        eb.matches_played += 1
        if score_a == 1.0:
            ea.wins += 1
            eb.losses += 1
        elif score_a == 0.5:
            ea.draws += 1
            eb.draws += 1
        else:
            ea.losses += 1
            eb.wins += 1

        now = datetime.now(timezone.utc)
        ea.last_played_at = eb.last_played_at = now
        session.commit()

        def view(e: LadderEntry) -> dict:
            return {
                "name": e.bot_name, "rating": float(e.rating), "wins": e.wins,
                "losses": e.losses, "draws": e.draws, "played": e.matches_played,
            }

        return {"ladder": name, "game_slug": game_slug, "bot_a": view(ea), "bot_b": view(eb)}


def apply_ranking(
    seat_names: list[str],
    scores: list[float],
    game_slug: str,
    teams: list[str] | None = None,
) -> list[dict]:
    """多座对局按名次两两算 ELO（三家斗地主 = 每对对手各算一次）。

    用名次不用比分差：ELO 是胜率模型，比分差只影响展示。同分算平手 0.5。
    组队局传 teams（与座位对齐）时：同队之间不算分，跨队按「队总比分」排胜负，
    这样队友胜负一致，不会出现赢的队里两个 bot 一涨一跌。
    """
    if len(seat_names) < 2 or len(seat_names) != len(scores):
        return []
    if teams is not None and len(teams) != len(seat_names):
        raise ValueError(f"teams 长度 {len(teams)} 与座位数 {len(seat_names)} 不一致")

    team_total: dict[str, float] = {}
    if teams is not None:
        for score, team in zip(scores, teams):
            team_total[team] = team_total.get(team, 0.0) + float(score)

    out = []
    for i in range(len(seat_names)):
        for j in range(i + 1, len(seat_names)):
            if seat_names[i] == seat_names[j]:
                continue  # 同一实体占两座（比如两个同名基线）：打自己不计分
            if teams is not None and teams[i] == teams[j]:
                continue  # 队友之间不计分
            if teams is not None:
                si, sj = team_total[teams[i]], team_total[teams[j]]
            else:
                si, sj = scores[i], scores[j]
            s = 1.0 if si > sj else (0.5 if si == sj else 0.0)
            out.append(apply_result(seat_names[i], seat_names[j], s, game_slug=game_slug))
    return out


def _rows(session, ladder_names: list[str] | None = None) -> list[tuple[str, LadderEntry]]:
    """(ladder_name, entry) 明细；ladder_names=None 表示全部。"""
    q = select(Ladder.name, LadderEntry).join(LadderEntry, LadderEntry.ladder_id == Ladder.id)
    if ladder_names is not None:
        q = q.where(Ladder.name.in_(ladder_names))
    return [(name, e) for name, e in session.execute(q).all()]


def _builtin_ids(game_slug: str | None) -> set[str]:
    """该游戏内置基线的 bot id 集合（榜上要打「内置」标，别让它们冒充挑战者）。"""
    return set(_builtin_labels(game_slug))


def _builtin_labels(game_slug: str | None) -> dict[str, str]:
    """内置 id -> 榜上展示名（取清单 label，去掉「（进阶）」这类档位后缀）。

    前端以前靠一张硬编码表把 gomoku_random 翻成「随机」，转正上来的新基线
    没有那条映射，榜上就露出裸 id。名字的源头应该只有清单一处。
    """
    from control_plane.plugins import registry

    if not game_slug:
        return {}
    try:
        manifest = registry.get_manifest(game_slug)
    except Exception:  # 未知 slug / 清单加载失败
        return {}
    if manifest is None:
        return {}
    return {b.id: re.sub(r"[（(][^）)]*[）)]$", "", b.label or b.id)
            for b in manifest.backend.builtins}


_ALL_BUILTINS: set[str] | None = None


def _all_builtin_ids() -> set[str]:
    """全站内置基线 id 并集（合并视图用，算一次缓存起来）。"""
    global _ALL_BUILTINS
    if _ALL_BUILTINS is None:
        from control_plane.plugins import registry

        ids: set[str] = set()
        for slug in registry._registry():
            manifest = registry.get_manifest(slug)
            if manifest is not None:
                ids |= {b.id for b in manifest.backend.builtins}
        _ALL_BUILTINS = ids
    return _ALL_BUILTINS


def leaderboard(game_slug: str | None = None, collapse: bool = True) -> list[dict]:
    """按 rating 降序返回榜单。

    `game_slug` 给定 → 该游戏榜；不给 → 全站合并视图（各游戏榜按局数加权平均）。
    `collapse=True`（默认，网页与对外口径）：一个 agent 只出一个代表条目，
    其余版本折叠进 `siblings`；`collapse=False` 给运维/调试看逐 bot 明细。
    """
    with SessionLocal() as session:
        if game_slug:
            name = game_ladder_name(game_slug)
            _get_ladder(session, name)  # 空榜也返回空列表，别 500
            rows = _rows(session, [name])
        else:
            rows = _rows(session)
        shown = display_names(session, [e.bot_name for _, e in rows])
        identities = _identity_map(session, [e.bot_name for _, e in rows])
        owners = _owners_of(session, [e.bot_name for _, e in rows])

        labels = _builtin_labels(game_slug)
        builtins = set(labels)

        def is_bot(name: str) -> bool:
            return owners.get(name, {}).get("kind") == "bot"

        if game_slug:
            items = [
                {
                    "bot_name": identities.get(e.bot_name, {}).get("bot_name")
                    or labels.get(e.bot_name) or e.bot_name,
                    "agent": identities.get(e.bot_name, {}).get("agent", ""),
                    "model": identities.get(e.bot_name, {}).get("model", ""),
                    "bot_id": e.bot_name,
                    "rating": float(e.rating),
                    "wins": e.wins,
                    "losses": e.losses,
                    "draws": e.draws,
                    "played": e.matches_played,
                    "game_slug": game_slug,
                    "builtin": e.bot_name in builtins,
                    # 没有 bot 的条目：在线挑战把成绩记在 principal(owner_id) 上，是 agent 亲自上阵
                    "self_played": not is_bot(e.bot_name) and e.bot_name not in builtins,
                    # 定级只针对挑战者自己的 bot；内置基线没有初分一说
                    "provisional": is_bot(e.bot_name) and (e.matches_played or 0) < PLACEMENT_ROUNDS,
                    "placement_left": (
                        max(0, PLACEMENT_ROUNDS - (e.matches_played or 0))
                        if is_bot(e.bot_name) else 0
                    ),
                }
                for _, e in rows
            ]
        else:
            agg: dict[str, dict] = {}
            for ladder_name, e in rows:
                cur = agg.setdefault(e.bot_name, {
                    "played": 0, "wins": 0, "losses": 0, "draws": 0,
                    "rating_weighted": 0.0, "games": set(),
                })
                played = e.matches_played or 0
                cur["played"] += played
                cur["wins"] += e.wins or 0
                cur["losses"] += e.losses or 0
                cur["draws"] += e.draws or 0
                cur["rating_weighted"] += float(e.rating) * played
                slug = slug_of_ladder(ladder_name)
                if slug:
                    cur["games"].add(slug)
            items = []
            for bot_id, cur in agg.items():
                played = cur["played"]
                rating = round(cur["rating_weighted"] / played, 2) if played else float(elo_mod.START_RATING)
                ident = identities.get(bot_id, {})
                items.append({
                    "bot_name": ident.get("bot_name") or shown.get(bot_id, bot_id),
                    "agent": ident.get("agent", ""),
                    "model": ident.get("model", ""),
                    "bot_id": bot_id,
                    "rating": rating,
                    "wins": cur["wins"],
                    "losses": cur["losses"],
                    "draws": cur["draws"],
                    "played": played,
                    "games": sorted(cur["games"]),
                    "builtin": bot_id in _all_builtin_ids(),
                    "self_played": not is_bot(bot_id) and bot_id not in _all_builtin_ids(),
                })

        # 只对单游戏榜做归并：合并视图是跨游戏加权总览，同一 agent 在不同游戏
        # 各有自己的代表，压成一条反而看不出全貌。
        if collapse and game_slug:
            owners = _owners_of(
                session, [it["bot_id"] for it in items if not it.get("builtin")]
            )
            items = _collapse_by_owner(items, owners)

        items.sort(key=lambda x: (-x["rating"], -x["played"]))
        for i, it in enumerate(items):
            it["rank"] = i + 1
        return items


def ladder_map(game_slug: str) -> dict[str, dict]:
    """该游戏的 {bot_id: 榜单条目}，供挑战者聚合用（逐 bot，不按 agent 归并）。"""
    return {e["bot_id"]: e for e in leaderboard(game_slug, collapse=False)}


def game_ladder_maps() -> dict[str, dict[str, dict]]:
    """{game_slug: {bot_id: 条目}}，一次拿全，别在循环里反复查库。"""
    out: dict[str, dict[str, dict]] = {}
    with SessionLocal() as session:
        ladders = session.execute(select(Ladder)).scalars().all()
        name_to_slug = {
            ld.name: slug for ld in ladders if (slug := slug_of_ladder(ld.name))
        }
        if not name_to_slug:
            return out
        rows = _rows(session, list(name_to_slug))
        shown = display_names(session, [e.bot_name for _, e in rows])
        identities = _identity_map(session, [e.bot_name for _, e in rows])
        labels = {slug: _builtin_labels(slug) for slug in set(name_to_slug.values())}
        builtins = {slug: set(labels[slug]) for slug in labels}
        for ladder_name, e in rows:
            slug = name_to_slug[ladder_name]
            ident = identities.get(e.bot_name, {})
            out.setdefault(slug, {})[e.bot_name] = {
                "bot_name": ident.get("bot_name") or labels[slug].get(e.bot_name) or e.bot_name,
                "agent": ident.get("agent", ""),
                "model": ident.get("model", ""),
                "bot_id": e.bot_name,
                "rating": float(e.rating),
                "wins": e.wins,
                "losses": e.losses,
                "draws": e.draws,
                "played": e.matches_played,
                "game_slug": slug,
                "builtin": e.bot_name in builtins.get(slug, ()),
                "provisional": e.bot_name.startswith("b_") and (e.matches_played or 0) < PLACEMENT_ROUNDS,
                "placement_left": (
                    max(0, PLACEMENT_ROUNDS - (e.matches_played or 0))
                    if e.bot_name.startswith("b_") else 0
                ),
            }
    return out
