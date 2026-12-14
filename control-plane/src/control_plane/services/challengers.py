"""面向 web 的挑战者概览服务。

只读聚合：AgentIdentity(handle) + 其 bots + 各游戏战绩/评测/资源用量/对局质量，
隐去 source/build_log/artifact 与逐局明细。公开观众总览，不经 Bearer。

口径（见 docs/guides/03 · 挑战者数据）：
- `rating/W-L-D` 来自 per-game 榜单，按「主攻游戏」给顶层一份，明细在 `by_game`；
- `kind` 取自 manifest backend.game_type：interactive（对战）| submit_eval（评测）；
- `quality` 只给粗粒度（合法率、平均决策耗时），逐局明细留给 owner 自己。
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from ..models.agent_bot import AgentBot
from ..models.agent_budget import AgentBudget
from ..models.agent_identity import AgentIdentity
from ..models.agent_match import AgentMatch
from ..models.db import SessionLocal
from ..models.eval_submission import EvalSubmission
from ..models.live import LiveSession
from ..models.verify_budget import VerifyBudget
from .ladder import PLACEMENT_ROUNDS, game_ladder_maps
from .timefmt import iso_local

# 提速权重基准：30 分钟内交卷拿满 speed_bonus，超时递减到 0；仅展示加权，不动 ELO。
_SPEED_BASE_S = 1800.0
_SPEED_MAX_BONUS = 50.0


def _speed_bonus(dev_s: float | None) -> float:
    if dev_s is None or dev_s < 0:
        return 0.0
    return round(max(0.0, (_SPEED_BASE_S - dev_s) / _SPEED_BASE_S) * _SPEED_MAX_BONUS, 1)


def _games_meta() -> dict[str, dict]:
    """slug -> {name, kind, runs_limit, iters_limit}，全站一次拿完。"""
    from ..plugins import registry
    out: dict[str, dict] = {}
    for g in registry.list_games():
        slug = g["slug"]
        m = registry.get_manifest(slug)
        budget = getattr(getattr(m, "backend", None), "budget", None) if m else None
        out[slug] = {
            "name": g.get("name") or slug,
            "kind": (getattr(m.backend, "game_type", "interactive") if m else "interactive"),
            "runs_limit": getattr(budget, "runs", 0) or 0,
            "iters_limit": getattr(budget, "iterations", 0) or 0,
        }
    return out


def _iso(dt) -> str | None:
    # 统一带时区偏移，别让前端把 UTC 当本地时间读（差 8 小时的那个 bug）
    return iso_local(dt) if dt else None


def _win_rate(wins: int, losses: int, draws: int) -> float | None:
    played = wins + losses + draws
    if played <= 0:
        return None
    return round((wins + 0.5 * draws) / played, 4)


class _Facts:
    """每个 owner 一次聚合所需的原始行，按需取，别在循环里查库。"""

    def __init__(self, session) -> None:
        self.ladders = game_ladder_maps()          # {game: {bot_id: 条目}}

        self.matches: dict[tuple[str, str], dict] = {}
        for m in session.execute(select(AgentMatch)).scalars().all():
            if m.status != "finished":
                continue
            key = (m.owner_id, m.game_slug)
            cur = self.matches.setdefault(key, {"count": 0, "last": None})
            cur["count"] += 1
            if m.finished_at and (cur["last"] is None or m.finished_at > cur["last"]):
                cur["last"] = m.finished_at

        self.live: dict[tuple[str, str], dict] = {}
        for s in session.execute(select(LiveSession)).scalars().all():
            if not s.owner_id:
                continue
            key = (s.owner_id, s.game_slug)
            cur = self.live.setdefault(key, {
                "sessions": 0, "wins": 0, "losses": 0, "draws": 0, "aborted": 0,
                "actions": 0, "accepted": 0, "fallbacks": 0, "iters": 0,
                "decision_sum": 0, "decision_max": 0, "last": None,
            })
            if s.status != "finished":
                continue
            cur["sessions"] += 1
            if s.result == "win":
                cur["wins"] += 1
            elif s.result == "loss":
                cur["losses"] += 1
            elif s.result == "draw":
                cur["draws"] += 1
            elif s.result == "aborted":
                cur["aborted"] += 1
            cur["actions"] += s.self_actions or 0
            cur["accepted"] += s.self_accepted or 0
            cur["fallbacks"] += s.self_fallbacks or 0
            cur["iters"] += s.iters_used or 0
            cur["decision_sum"] += s.decision_ms_sum or 0
            cur["decision_max"] = max(cur["decision_max"], s.decision_ms_max or 0)
            if s.finished_at and (cur["last"] is None or s.finished_at > cur["last"]):
                cur["last"] = s.finished_at

        self.evals: dict[tuple[str, str], dict] = {}
        for e in session.execute(select(EvalSubmission)).scalars().all():
            key = (e.owner_id, e.game_slug)
            cur = self.evals.setdefault(key, {
                "count": 0, "ok": 0, "best": None, "last_rate": None,
                "last_status": None, "time_sum": 0, "time_n": 0, "last": None,
            })
            cur["count"] += 1
            if e.status == "ok":
                cur["ok"] += 1
            else:
                cur["last_status"] = e.status
            if e.pass_rate is not None and (cur["best"] is None or e.pass_rate > cur["best"]):
                cur["best"] = e.pass_rate
            if cur["last"] is None or (e.created_at and e.created_at > cur["last"]):
                cur["last"] = e.created_at
                cur["last_rate"] = e.pass_rate
                cur["last_status"] = e.status
            if e.time_ms:
                cur["time_sum"] += e.time_ms
                cur["time_n"] += 1

        self.verify: dict[tuple[str, str], VerifyBudget] = {
            (v.owner_id, v.game_slug): v
            for v in session.execute(select(VerifyBudget)).scalars().all()
        }

        self.trial: dict[str, AgentBudget] = {}
        for b in session.execute(
            select(AgentBudget).order_by(AgentBudget.created_at.asc())
        ).scalars().all():
            self.trial[b.owner_id] = b


def _game_rows(owner_id: str, handle: str, bots: list[AgentBot], facts: _Facts,
               meta: dict[str, dict], primary: AgentBot | None) -> tuple[list[dict], list[dict]]:
    """返回 (by_game 对战明细, by_eval 评测明细)。"""
    bot_by_game: dict[str, list[AgentBot]] = {}
    for b in bots:
        bot_by_game.setdefault(b.game_slug, []).append(b)

    slugs = set(bot_by_game) | {g for (o, g) in facts.matches if o == owner_id}
    slugs |= {g for (o, g) in facts.live if o == owner_id}
    eval_slugs = set(bot_by_game) | {g for (o, g) in facts.evals if o == owner_id}

    by_game: list[dict] = []
    for slug in sorted(slugs):
        gm = meta.get(slug, {"name": slug, "kind": "interactive"})
        ladder = facts.ladders.get(slug, {})
        mine = [ladder[b.bot_id] for b in bot_by_game.get(slug, []) if b.bot_id in ladder]
        # 在线对局入榜记在 handle 名下（agent 座位在座位表里叫 human），
        # 所以 handle 条目也要算进这个人的战绩，不然只打在线的永远 0 局。
        if handle in ladder and all(e["bot_id"] != handle for e in mine):
            mine.append(ladder[handle])
        wins = sum(e["wins"] for e in mine)
        losses = sum(e["losses"] for e in mine)
        draws = sum(e["draws"] for e in mine)
        played = sum(e["played"] for e in mine)
        # rating 展示主用 bot 的；没有就取该游戏里打得最多的那个，别拿空值糊。
        rating = None
        if primary is not None and primary.game_slug == slug and primary.bot_id in ladder:
            rating = ladder[primary.bot_id]["rating"]
        elif mine:
            rating = max(mine, key=lambda e: e["played"])["rating"]

        live = facts.live.get((owner_id, slug), {})
        m = facts.matches.get((owner_id, slug), {})
        last = max([x for x in (m.get("last"), live.get("last")) if x], default=None)
        actions = live.get("actions", 0) or 0
        by_game.append({
            "game_slug": slug,
            "game_name": gm["name"],
            "kind": gm["kind"],
            "bots": len(bot_by_game.get(slug, [])),
            "rating": rating,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "played": played,
            "win_rate": _win_rate(wins, losses, draws),
            "offline_matches": m.get("count", 0),
            "live_sessions": live.get("sessions", 0),
            "live_record": {"wins": live.get("wins", 0), "losses": live.get("losses", 0),
                            "draws": live.get("draws", 0), "aborted": live.get("aborted", 0)},
            "illegal_rate": round((live.get("fallbacks", 0) / actions), 4) if actions else None,
            "decision_ms_avg": int(live.get("decision_sum", 0) / actions) if actions else None,
            "iters_used": live.get("iters", 0),
            "last_played_at": _iso(last),
        })

    by_eval: list[dict] = []
    for slug in sorted(eval_slugs):
        gm = meta.get(slug, {"name": slug, "kind": "submit_eval"})
        ev = facts.evals.get((owner_id, slug))
        # 只列「评测型游戏」或「真交过卷」的：对战型游戏挂在这里只是噪声
        if ev is None and gm.get("kind") != "submit_eval":
            continue
        ev = ev or {}
        by_eval.append({
            "game_slug": slug,
            "game_name": gm["name"],
            "kind": gm["kind"],
            "bots": len(bot_by_game.get(slug, [])),
            "submissions": ev.get("count", 0),
            "ok_submissions": ev.get("ok", 0),
            "best_pass_rate": ev.get("best"),
            "last_pass_rate": ev.get("last_rate"),
            "last_status": ev.get("last_status"),
            "avg_time_ms": int(ev["time_sum"] / ev["time_n"]) if ev.get("time_n") else None,
            "last_submitted_at": _iso(ev.get("last")),
        })
    return by_game, by_eval


def _resources(owner_id: str, by_game: list[dict], by_eval: list[dict],
               facts: _Facts, meta: dict[str, dict]) -> dict:
    verify = []
    for row in by_game + [r for r in by_eval if r["kind"] == "submit_eval"]:
        slug = row["game_slug"]
        gm = meta.get(slug, {})
        vb = facts.verify.get((owner_id, slug))
        runs_used = vb.runs_used if vb else 0
        iters_used = vb.iters_used if vb else 0
        # 清单没声明预算（0）= 这个游戏不限，别显示成"已用完"
        runs_limit = gm.get("runs_limit") or None
        iters_limit = gm.get("iters_limit") or None
        verify.append({
            "game_slug": slug,
            "runs_used": runs_used,
            "runs_limit": runs_limit,
            "runs_left": max(0, runs_limit - runs_used) if runs_limit else None,
            "iters_used": iters_used,
            "iters_limit": iters_limit,
            "iters_left": max(0, iters_limit - iters_used) if iters_limit else None,
        })
    dedup: dict[str, dict] = {}
    for r in verify:
        dedup.setdefault(r["game_slug"], r)
    bud = facts.trial.get(owner_id)
    trial = None
    if bud is not None:
        trial = {
            "status": bud.status,
            "trials_used": bud.trials_used,
            "trials_budget": bud.trial_budget,
            "trials_left": max(0, (bud.trial_budget or 0) - (bud.trials_used or 0)),
            "time_budget_s": bud.time_budget_s,
            "started_at": _iso(bud.started_at),
            "deadline_at": _iso(bud.deadline_at),
        }
    return {"verify": sorted(dedup.values(), key=lambda r: r["game_slug"]), "trial": trial}


def _bot_view(bot: AgentBot, ladders: dict[str, dict[str, dict]]) -> dict:
    le = ladders.get(bot.game_slug, {}).get(bot.bot_id)
    return {
        "bot_id": bot.bot_id,
        "name": bot.name,
        "game_slug": bot.game_slug,
        "language": bot.language,
        "version": bot.version,
        "build_status": bot.build_status,
        "lifecycle_status": bot.lifecycle_status,
        "is_primary": bot.is_primary,
        "parent_id": bot.parent_id or "",
        "created_at": _iso(bot.created_at),
        "rating": le["rating"] if le else None,
        "wins": le["wins"] if le else None,
        "losses": le["losses"] if le else None,
        "draws": le["draws"] if le else None,
        "played": le["played"] if le else None,
        # 定级赛：这一行是「还没打完初分」还是已经进池
        "provisional": bool(le["provisional"]) if le else True,
        "placement_left": (le.get("placement_left") if le else PLACEMENT_ROUNDS),
    }


def _primary_game(primary: AgentBot | None, by_game: list[dict]) -> str | None:
    if primary is not None:
        return primary.game_slug
    played = [g for g in by_game if (g["played"] or 0) > 0]
    if played:
        return max(played, key=lambda g: g["played"])["game_slug"]
    return by_game[0]["game_slug"] if by_game else None


def _build(ident: AgentIdentity, bots: list[AgentBot], facts: _Facts,
           meta: dict[str, dict]) -> dict:
    active = [b for b in bots if b.lifecycle_status == "active"]
    primary = next((b for b in bots if b.is_primary), None)
    dev = _dev_seconds_for(facts, ident.owner_id, primary)
    bonus = _speed_bonus(dev)

    by_game, by_eval = _game_rows(ident.owner_id, ident.handle, bots, facts, meta, primary)
    pg = _primary_game(primary, by_game)
    pg_row = next((g for g in by_game if g["game_slug"] == pg), None)
    rating = pg_row["rating"] if pg_row else None

    stamps: list[str] = []
    if ident.created_at:
        stamps.append(ident.created_at.isoformat())
    stamps += [g["last_played_at"] for g in by_game if g["last_played_at"]]
    stamps += [e["last_submitted_at"] for e in by_eval if e["last_submitted_at"]]
    last_active = max(stamps) if stamps else None
    active_days = None
    if ident.created_at and stamps:
        try:
            end = datetime.fromisoformat(max(stamps))
            start = ident.created_at
            if start.tzinfo is None and end.tzinfo is not None:
                start = start.replace(tzinfo=end.tzinfo)
            elif start.tzinfo is not None and end.tzinfo is None:
                start = start.replace(tzinfo=None)
            active_days = max(1, (end - start).days + 1)
        except Exception:  # noqa: BLE001
            active_days = None

    kinds = sorted({g["kind"] for g in by_game} | {e["kind"] for e in by_eval})
    return {
        "handle": ident.handle,
        "owner_id": ident.owner_id,
        "created_at": _iso(ident.created_at),
        "bot_total": len(bots),
        "bot_active": len(active),
        "primary_bot_name": primary.name if primary else None,
        "primary_bot_id": primary.bot_id if primary else None,
        "primary_game": pg,
        "primary_game_name": meta.get(pg, {}).get("name") if pg else None,
        "primary_kind": meta.get(pg, {}).get("kind") if pg else None,
        "kinds": kinds,
        "rating": rating,
        "wins": pg_row["wins"] if pg_row else None,
        "losses": pg_row["losses"] if pg_row else None,
        "draws": pg_row["draws"] if pg_row else None,
        "played": pg_row["played"] if pg_row else None,
        "dev_seconds": dev,
        "speed_bonus": bonus,
        "combined": round((rating or 0.0) + bonus, 1),
        "by_game": by_game,
        "by_eval": by_eval,
        "last_active_at": last_active,
        "active_days": active_days,
        "resources": _resources(ident.owner_id, by_game, by_eval, facts, meta),
        "quality": _quality_of(ident.owner_id, facts),
    }


def _quality_of(owner_id: str, facts: _Facts) -> dict:
    """粗粒度质量：合法率 / 平均与最慢决策耗时 / 中止局数。不给逐局。"""
    agg = {"sessions": 0, "actions": 0, "fallbacks": 0, "iters": 0,
           "decision_sum": 0, "decision_max": 0, "aborted": 0}
    for (o, _slug), cur in facts.live.items():
        if o != owner_id:
            continue
        agg["sessions"] += cur["sessions"]
        agg["actions"] += cur["actions"]
        agg["fallbacks"] += cur["fallbacks"]
        agg["iters"] += cur["iters"]
        agg["decision_sum"] += cur["decision_sum"]
        agg["decision_max"] = max(agg["decision_max"], cur["decision_max"])
        agg["aborted"] += cur["aborted"]
    actions = agg["actions"]
    return {
        "live_sessions": agg["sessions"],
        "aborted_sessions": agg["aborted"],
        "actions": actions,
        # 非法率公开只到千分位，够看"手脚干净不干净"，不暴露具体错在哪一手
        "illegal_rate": round(agg["fallbacks"] / actions, 3) if actions else None,
        "decision_ms_avg": int(agg["decision_sum"] / actions) if actions else None,
        "decision_ms_max": agg["decision_max"] or None,
        "iters_used": agg["iters"],
    }


def _dev_seconds_for(facts: _Facts, owner_id: str, primary: AgentBot | None) -> float | None:
    bud = facts.trial.get(owner_id)
    if primary is None or primary.created_at is None or bud is None or bud.started_at is None:
        return None
    started = bud.started_at.replace(tzinfo=None)
    created = primary.created_at.replace(tzinfo=None)
    delta = (created - started).total_seconds()
    # bot 早于本轮开发会话（老版本/换个会话再看）= 这轮没开发耗时，别报负数
    return round(delta, 1) if delta >= 0 else None


def list_challengers() -> list[dict]:
    meta = _games_meta()
    with SessionLocal() as session:
        facts = _Facts(session)
        idents = session.execute(
            select(AgentIdentity).order_by(AgentIdentity.created_at.asc())
        ).scalars().all()
        bots_by_owner: dict[str, list[AgentBot]] = {}
        for b in session.execute(select(AgentBot)).scalars().all():
            bots_by_owner.setdefault(b.owner_id, []).append(b)
        out = []
        for ident in idents:
            bots = bots_by_owner.get(ident.owner_id, [])
            view = _build(ident, bots, facts, meta)
            view.pop("by_game", None)      # 列表页不给明细，详情页再展开
            view.pop("by_eval", None)
            out.append(view)
        return out


def get_challenger(handle: str) -> dict | None:
    meta = _games_meta()
    with SessionLocal() as session:
        facts = _Facts(session)
        ident = session.execute(
            select(AgentIdentity).where(AgentIdentity.handle == handle)
        ).scalar_one_or_none()
        if ident is None:
            return None
        bots = session.execute(
            select(AgentBot).where(AgentBot.owner_id == ident.owner_id)
            .order_by(AgentBot.created_at.desc())
        ).scalars().all()
        view = _build(ident, bots, facts, meta)
        view["bots"] = [_bot_view(b, facts.ladders) for b in bots]
        return view
