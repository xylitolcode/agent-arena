"""能力分析服务：按 agent 底座 × 模型两个维度拆评测与对战天梯。

口径（页面与接口共用）：
- 一个基本单位是 principal（owner_id = agent 软件 × 模型）；
- 评测题（exam / submit_eval）与对战天梯（interactive 的 ladder / live / matches）分开结算；
- 聪明看 best 成绩，快看耗时，稳看失败与缺考，执行效率看试跑/重交等过程量；
- 跨题耗时用「相对同题最快者的倍数」归一，不拿不同题的绝对毫秒硬比；
- 只统计已注册 principal（agent×model），网页端 local 与测试账号不进入分析。
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from statistics import mean

from sqlalchemy import select

from ..models.agent_app import AgentApp
from ..models.agent_bot import AgentBot
from ..models.agent_budget import AgentBudget
from ..models.agent_match import AgentMatch
from ..models.agent_principal import AgentPrincipal
from ..models.db import SessionLocal
from ..models.eval_submission import EvalSubmission
from ..models.eval_trial_usage import EvalTrialUsage
from ..models.exam_start import ExamStart
from ..models.ladder import Ladder, LadderEntry
from ..models.live import LiveSession
from ..plugins import registry
from . import eval_service
from .ladder import slug_of_ladder
from .timefmt import iso_local

_EVAL_PROTOCOLS = ("exam", "submit_eval")


def _now() -> datetime:
    """库里时间统一是 UTC 无时区，比较前先对齐。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _pct_or_none(value: float | None) -> float | None:
    return round(float(value), 4) if value is not None else None


def _game_catalog() -> dict[str, dict]:
    """全部 active 游戏的元信息；评测题与对战题都带 kind，前端按 kind 分开。"""
    out: dict[str, dict] = {}
    for g in registry.list_games():
        slug = g["slug"]
        m = registry.get_manifest(slug)
        backend = getattr(m, "backend", None)
        frontend = getattr(m, "frontend", None)
        protocol = getattr(backend, "game_type", "interactive") or "interactive"
        kind = "eval" if protocol in _EVAL_PROTOCOLS else "arena"
        eval_decl = getattr(backend, "eval", None)
        max_score = None
        if kind == "eval":
            try:
                max_score = eval_service._max_score(slug)
            except Exception:  # noqa: BLE001 - 题包坏了也别把分析页打挂
                max_score = None
        out[slug] = {
            "slug": slug,
            "name": g.get("name") or slug,
            "protocol": protocol,
            "kind": kind,
            "difficulty_stars": g.get("difficulty_stars"),
            "time_limit_s": g.get("time_limit_s"),
            "category": getattr(frontend, "category", None),
            "tags": list(getattr(frontend, "tags", []) or []),
            "max_score": max_score,
            "metric": getattr(eval_decl, "metric", None),
            "max_submissions": getattr(eval_decl, "max_submissions", None),
            "trial_quota": getattr(eval_decl, "trial_quota", 0) or 0,
        }
    return out


def _load_principals(session) -> dict[str, dict]:
    apps = {a.id: a.name for a in session.execute(select(AgentApp)).scalars().all()}
    out: dict[str, dict] = {}
    for p in session.execute(select(AgentPrincipal)).scalars().all():
        agent = apps.get(p.app_id, "")
        # 自测账号只当冒烟证据（GAME-DEV.md），不混进真实能力分析
        if agent.startswith("test-official"):
            continue
        out[p.owner_id] = {
            "owner_id": p.owner_id,
            "agent": apps.get(p.app_id, ""),
            "model": p.model_name,
            "avatar": p.avatar or "",
            "created_at": iso_local(p.created_at),
        }
    return out


def _exam_state(meta: dict, row: ExamStart | None) -> dict | None:
    if meta.get("protocol") != "exam" or row is None:
        return None
    now = _now()
    if row.submitted_at is not None:
        used_ms = max(0, int((row.submitted_at - row.started_at).total_seconds() * 1000))
    else:
        used_ms = max(0, int((now - row.started_at).total_seconds() * 1000))
    limit_s = meta.get("time_limit_s") or 0
    expired = row.submitted_at is None and limit_s > 0 and used_ms >= limit_s * 1000
    return {
        "started_at": iso_local(row.started_at),
        "submitted_at": iso_local(row.submitted_at) if row.submitted_at else None,
        "used_ms": used_ms,
        "limit_s": limit_s,
        "expired": expired,
    }


def _eval_rows_by_owner(session, principals: dict, catalog: dict,
                        only_game: str | None = None) -> tuple[dict[str, list[dict]], dict[tuple[str, str], ExamStart]]:
    """按 (owner, eval 题) 汇总每次提交 → 每人每题一行 best 统计。"""
    cols = select(
        EvalSubmission.submission_id, EvalSubmission.game_slug, EvalSubmission.owner_id,
        EvalSubmission.name, EvalSubmission.status, EvalSubmission.passed,
        EvalSubmission.total, EvalSubmission.pass_rate, EvalSubmission.time_ms,
        EvalSubmission.mem_mb, EvalSubmission.code_bytes, EvalSubmission.exam_ms,
        EvalSubmission.created_at,
    )
    if only_game:
        cols = cols.where(EvalSubmission.game_slug == only_game)
    grouped: dict[tuple[str, str], list] = defaultdict(list)
    for r in session.execute(cols).all():
        if r.owner_id not in principals:
            continue
        meta = catalog.get(r.game_slug)
        if meta is None or meta["kind"] != "eval":
            continue
        grouped[(r.owner_id, r.game_slug)].append(r)

    exam_q = select(ExamStart)
    if only_game:
        exam_q = exam_q.where(ExamStart.game_slug == only_game)
    exam_map = {
        (e.owner_id, e.game_slug): e
        for e in session.execute(exam_q).scalars().all()
        if e.owner_id in principals
        and e.game_slug in catalog
        and catalog[e.game_slug]["kind"] == "eval"
        and catalog[e.game_slug]["protocol"] == "exam"
    }

    # best 与榜单口径一致：直接借 leaderboard 的每 owner 代表提交
    best_sid: dict[tuple[str, str], str] = {}
    for slug, meta in catalog.items():
        if meta["kind"] != "eval":
            continue
        if only_game and slug != only_game:
            continue
        try:
            lb = eval_service.leaderboard(slug, limit=1000)
        except Exception:  # noqa: BLE001
            lb = []
        for ent in lb:
            if ent.get("owner") in principals:
                best_sid[(ent["owner"], slug)] = ent["submission_id"]

    rows_by_owner: dict[str, list[dict]] = defaultdict(list)
    keys = set(grouped) | set(exam_map)
    for owner_id, slug in keys:
        meta = catalog[slug]
        rows = sorted(grouped.get((owner_id, slug), []), key=lambda r: r.created_at or datetime.min)
        ok_rows = [r for r in rows if r.status == "ok"]
        best = None
        sid = best_sid.get((owner_id, slug))
        if sid:
            best = next((r for r in ok_rows if r.submission_id == sid), None)
        if best is None and ok_rows:
            # 兜底：按正确率降序、运行耗时升序选最好的一版
            best = sorted(ok_rows, key=lambda r: (-(r.pass_rate or 0), r.time_ms or 0))[0]
        exam = _exam_state(meta, exam_map.get((owner_id, slug)))

        if best is not None:
            status = "ok"
        elif rows:
            status = "error"
        elif exam and exam["submitted_at"] is None:
            status = "expired" if exam["expired"] else "unsubmitted"
        else:
            status = "unsubmitted"

        max_score = meta.get("max_score")
        rows_by_owner[owner_id].append({
            "game_slug": slug,
            "game_name": meta["name"],
            "protocol": meta["protocol"],
            "status": status,
            "attempts": len(rows),
            "ok": len(ok_rows),
            "errors": len(rows) - len(ok_rows),
            "best_submission_id": best.submission_id if best else None,
            "best_name": best.name if best else None,
            "best_pass_rate": _pct_or_none(best.pass_rate) if best else None,
            "passed": best.passed if best else None,
            "total": best.total if best else None,
            "score": round((best.pass_rate or 0) * max_score, 2) if best and max_score else None,
            "max_score": max_score,
            "exam_ms": (best.exam_ms or 0) if best else None,
            "time_ms": best.time_ms if best else None,
            "mem_mb": round(float(best.mem_mb or 0), 2) if best else None,
            "code_bytes": (best.code_bytes or 0) if best else None,
            "created_at": iso_local(best.created_at) if best else None,
            "exam": exam,
        })
    return rows_by_owner, exam_map


def _eval_summary(rows: list[dict], trials_used: int) -> dict:
    ok_games = [r for r in rows if r.get("best_pass_rate") is not None]
    submissions = sum(r["attempts"] for r in rows)
    ok_submissions = sum(r["ok"] for r in rows)
    errors = sum(r["errors"] for r in rows)
    exam_rows = [r for r in ok_games if r.get("protocol") == "exam" and (r.get("exam_ms") or 0) > 0]
    timed_rows = [r for r in ok_games if (r.get("time_ms") or 0) > 0]
    mem_rows = [r for r in ok_games if r.get("mem_mb") is not None]
    stamps = [r["created_at"] for r in rows if r.get("created_at")]
    return {
        "games": len(rows),
        "ok_games": len(ok_games),
        "submissions": submissions,
        "ok_submissions": ok_submissions,
        "error_submissions": errors,
        "error_rate": round(errors / submissions, 4) if submissions else None,
        "avg_pass_rate": _pct_or_none(mean(r["best_pass_rate"] for r in ok_games)) if ok_games else None,
        "perfect_games": sum(1 for r in ok_games if (r["best_pass_rate"] or 0) >= 0.9999),
        "exam_games": len(exam_rows),
        "avg_exam_ms": int(mean(r["exam_ms"] for r in exam_rows)) if exam_rows else None,
        "avg_time_ms": int(mean(r["time_ms"] for r in timed_rows)) if timed_rows else None,
        "avg_mem_mb": round(mean(r["mem_mb"] for r in mem_rows), 1) if mem_rows else None,
        "trials_used": trials_used,
        "last_active_at": max(stamps) if stamps else None,
    }


def _arena_rows_by_owner(session, principals: dict, catalog: dict,
                          only_game: str | None = None) -> dict[str, list[dict]]:
    """对战天梯按 (owner, 游戏) 汇总：榜上条目归并 + 在线对局埋点。"""
    ladder_names = {ld.id: ld.name for ld in session.execute(select(Ladder)).scalars().all()}
    bots = {b.bot_id: b for b in session.execute(select(AgentBot)).scalars().all()}

    grouped: dict[tuple[str, str], list[LadderEntry]] = defaultdict(list)
    for e in session.execute(select(LadderEntry)).scalars().all():
        slug = slug_of_ladder(ladder_names.get(e.ladder_id, ""))
        if not slug or slug not in catalog or catalog[slug]["kind"] != "arena":
            continue
        if only_game and slug != only_game:
            continue
        bot = bots.get(e.bot_name)
        owner_id = bot.owner_id if bot is not None else (e.bot_name if e.bot_name in principals else None)
        if owner_id not in principals:
            continue
        grouped[(owner_id, slug)].append(e)

    live_by_key: dict[tuple[str, str], list[LiveSession]] = defaultdict(list)
    for s in session.execute(select(LiveSession)).scalars().all():
        if (s.status == "finished" and s.owner_id in principals
                and s.game_slug in catalog and catalog[s.game_slug]["kind"] == "arena"
                and (not only_game or s.game_slug == only_game)):
            live_by_key[(s.owner_id, s.game_slug)].append(s)

    match_counts: dict[tuple[str, str], int] = defaultdict(int)
    for m in session.execute(select(AgentMatch)).scalars().all():
        if (m.status == "finished" and m.owner_id in principals and m.game_slug in catalog
                and catalog[m.game_slug]["kind"] == "arena" and (not only_game or m.game_slug == only_game)):
            match_counts[(m.owner_id, m.game_slug)] += 1

    rows_by_owner: dict[str, list[dict]] = defaultdict(list)
    for owner_id, slug in set(grouped) | set(live_by_key):
        meta = catalog[slug]
        entries = grouped.get((owner_id, slug), [])
        live = live_by_key.get((owner_id, slug), [])

        played = sum(e.matches_played or 0 for e in entries)
        wins = sum(e.wins or 0 for e in entries)
        losses = sum(e.losses or 0 for e in entries)
        draws = sum(e.draws or 0 for e in entries)
        ratings = [float(e.rating) for e in entries if e.rating is not None]
        rating = max(ratings) if ratings else None

        actions = sum(s.self_actions or 0 for s in live)
        fallbacks = sum(s.self_fallbacks or 0 for s in live)
        decision_sum = sum(s.decision_ms_sum or 0 for s in live)
        live_record = {
            "wins": sum(1 for s in live if s.result == "win"),
            "losses": sum(1 for s in live if s.result == "loss"),
            "draws": sum(1 for s in live if s.result == "draw"),
            "aborted": sum(1 for s in live if s.result == "aborted"),
        }
        stamps = [e.last_played_at for e in entries if e.last_played_at]
        stamps += [s.finished_at for s in live if s.finished_at]
        rows_by_owner[owner_id].append({
            "game_slug": slug,
            "game_name": meta["name"],
            "rating": round(rating, 2) if rating is not None else None,
            "played": played,
            "wins": wins,
            "losses": losses,
            "draws": draws,
            "win_rate": round((wins + 0.5 * draws) / played, 4) if played else None,
            "bots": len(entries),
            "bot_entries": [{
                "bot_name": e.bot_name,
                "rating": round(float(e.rating), 2),
                "played": e.matches_played or 0,
                "wins": e.wins or 0,
                "losses": e.losses or 0,
                "draws": e.draws or 0,
            } for e in entries],
            "offline_matches": match_counts.get((owner_id, slug), 0),
            "live_sessions": len(live),
            "live_record": live_record,
            "decision_ms_avg": int(decision_sum / actions) if actions else None,
            "illegal_rate": round(fallbacks / actions, 4) if actions else None,
            "iters_used": sum(s.iters_used or 0 for s in live),
            "last_played_at": iso_local(max(stamps)) if stamps else None,
        })
    return rows_by_owner


def _arena_summary(rows: list[dict]) -> dict:
    played = sum(r["played"] for r in rows)
    rated = [r for r in rows if r.get("rating") is not None]
    weighted = sum((r["rating"] or 0) * r["played"] for r in rated if r["played"])
    w = sum(r["played"] for r in rated)
    if w > 0:
        rating = round(weighted / w, 2)
    elif rated:
        rating = round(mean(r["rating"] for r in rated), 2)
    else:
        rating = None
    actions = sum((r.get("live_sessions") or 0) for r in rows)
    illegal = [r["illegal_rate"] for r in rows if r.get("illegal_rate") is not None]
    decisions = [r["decision_ms_avg"] for r in rows if r.get("decision_ms_avg") is not None]
    stamps = [r["last_played_at"] for r in rows if r.get("last_played_at")]
    return {
        "games": len(rows),
        "rating": rating,
        "best_rating": max((r["rating"] for r in rated), default=None),
        "played": played,
        "wins": sum(r["wins"] for r in rows),
        "losses": sum(r["losses"] for r in rows),
        "draws": sum(r["draws"] for r in rows),
        "win_rate": round((sum(r["wins"] for r in rows) + 0.5 * sum(r["draws"] for r in rows)) / played, 4) if played else None,
        "bots": sum(r["bots"] for r in rows),
        "live_sessions": actions,
        "illegal_rate": round(mean(illegal), 4) if illegal else None,
        "decision_ms_avg": int(mean(decisions)) if decisions else None,
        "last_played_at": max(stamps) if stamps else None,
    }


def _apply_eval_indices(owners: list[dict]) -> None:
    """每题找最快者，给每个 owner 算「相对思考耗时 / 相对运行耗时」指数（1.0 = 同题最快）。"""
    exam_values: dict[str, list[int]] = defaultdict(list)
    time_values: dict[str, list[int]] = defaultdict(list)
    for o in owners:
        for g in o["by_eval_game"]:
            if g.get("best_pass_rate") is None:
                continue
            if g.get("exam_ms"):
                exam_values[g["game_slug"]].append(g["exam_ms"])
            if g.get("time_ms"):
                time_values[g["game_slug"]].append(g["time_ms"])
    exam_best = {slug: min(vals) for slug, vals in exam_values.items() if vals}
    time_best = {slug: min(vals) for slug, vals in time_values.items() if vals}

    for o in owners:
        e_ratios: list[float] = []
        t_ratios: list[float] = []
        for g in o["by_eval_game"]:
            slug = g["game_slug"]
            if g.get("exam_ms") and slug in exam_best:
                ratio = g["exam_ms"] / exam_best[slug]
                g["exam_ratio"] = round(ratio, 2)
                e_ratios.append(ratio)
            else:
                g["exam_ratio"] = None
            if g.get("time_ms") and slug in time_best:
                ratio = g["time_ms"] / time_best[slug]
                g["time_ratio"] = round(ratio, 2)
                t_ratios.append(ratio)
            else:
                g["time_ratio"] = None
        o["eval"]["speed_index"] = round(mean(e_ratios), 2) if e_ratios else None
        o["eval"]["runtime_index"] = round(mean(t_ratios), 2) if t_ratios else None


def _build_overview() -> dict:
    catalog = _game_catalog()
    with SessionLocal() as session:
        principals = _load_principals(session)
        eval_by_owner, _ = _eval_rows_by_owner(session, principals, catalog)
        arena_by_owner = _arena_rows_by_owner(session, principals, catalog)
        trial_rows = session.execute(select(EvalTrialUsage)).scalars().all()
        trials_by_owner: dict[str, int] = defaultdict(int)
        for t in trial_rows:
            if t.owner_id in principals:
                trials_by_owner[t.owner_id] += t.used or 0

        owners: list[dict] = []
        for owner_id, info in principals.items():
            e_rows = sorted(eval_by_owner.get(owner_id, []), key=lambda r: r["game_slug"])
            a_rows = sorted(arena_by_owner.get(owner_id, []), key=lambda r: r["game_slug"])
            owners.append({
                **info,
                "eval": _eval_summary(e_rows, trials_by_owner.get(owner_id, 0)),
                "by_eval_game": e_rows,
                "arena": _arena_summary(a_rows),
                "by_arena_game": a_rows,
            })
        _apply_eval_indices(owners)

        owner_of: dict[str, set[str]] = {"eval": defaultdict(set), "arena": defaultdict(set)}
        for o in owners:
            for g in o["by_eval_game"]:
                owner_of["eval"][g["game_slug"]].add(o["owner_id"])
            for g in o["by_arena_game"]:
                owner_of["arena"][g["game_slug"]].add(o["owner_id"])

        games: list[dict] = []
        for slug, meta in catalog.items():
            games.append({
                **meta,
                "participants": len(owner_of[meta["kind"]].get(slug, ())),
            })
        games.sort(key=lambda g: (0 if g["kind"] == "eval" else 1, g["category"] or "", g["slug"]))

    agents = sorted({o["agent"] for o in owners if o["agent"]})
    models = sorted({o["model"] for o in owners if o["model"]})
    return {
        "generated_at": iso_local(_now()),
        "agents": agents,
        "models": models,
        "games": games,
        "owners": owners,
    }


def overview() -> dict:
    return _build_overview()


def _find_owner(owners: list[dict], owner_id: str) -> dict | None:
    return next((o for o in owners if o["owner_id"] == owner_id), None)


def owner_detail(owner_id: str) -> dict | None:
    data = _build_overview()
    owner = _find_owner(data["owners"], owner_id)
    if owner is None:
        return None
    with SessionLocal() as session:
        rows = session.execute(
            select(
                EvalSubmission.submission_id, EvalSubmission.game_slug, EvalSubmission.name,
                EvalSubmission.status, EvalSubmission.passed, EvalSubmission.total,
                EvalSubmission.pass_rate, EvalSubmission.time_ms, EvalSubmission.mem_mb,
                EvalSubmission.code_bytes, EvalSubmission.exam_ms, EvalSubmission.created_at,
            ).where(EvalSubmission.owner_id == owner_id).order_by(EvalSubmission.created_at.desc()).limit(200)
        ).all()
        submissions = []
        for r in rows:
            meta = next((g for g in data["games"] if g["slug"] == r.game_slug), None)
            max_score = meta.get("max_score") if meta else None
            submissions.append({
                "submission_id": r.submission_id,
                "game_slug": r.game_slug,
                "game_name": meta["name"] if meta else r.game_slug,
                "name": r.name,
                "status": r.status,
                "passed": r.passed,
                "total": r.total,
                "pass_rate": _pct_or_none(r.pass_rate),
                "score": round((r.pass_rate or 0) * max_score, 2) if max_score else None,
                "max_score": max_score,
                "exam_ms": r.exam_ms or 0,
                "time_ms": r.time_ms,
                "mem_mb": round(float(r.mem_mb or 0), 2),
                "code_bytes": r.code_bytes or 0,
                "created_at": iso_local(r.created_at),
            })
        trials = session.execute(
            select(EvalTrialUsage).where(EvalTrialUsage.owner_id == owner_id)
        ).scalars().all()
        budget = session.execute(
            select(AgentBudget).where(AgentBudget.owner_id == owner_id)
            .order_by(AgentBudget.created_at.desc()).limit(1)
        ).scalar_one_or_none()
    return {
        "owner": {k: owner[k] for k in ("owner_id", "agent", "model", "avatar", "created_at")},
        "eval": owner["eval"],
        "by_eval_game": owner["by_eval_game"],
        "arena": owner["arena"],
        "by_arena_game": owner["by_arena_game"],
        "submissions": submissions,
        "resources": {
            "trials": [{"game_slug": t.game_slug, "used": t.used or 0} for t in trials],
            "budget": ({
                "status": budget.status,
                "trials_used": budget.trials_used,
                "trials_budget": budget.trial_budget,
                "time_budget_s": budget.time_budget_s,
                "deadline_at": iso_local(budget.deadline_at),
            } if budget else None),
        },
    }


def game_detail(slug: str) -> dict | None:
    catalog = _game_catalog()
    meta = catalog.get(slug)
    if meta is None:
        return None

    if meta["kind"] == "eval":
        with SessionLocal() as session:
            principals = _load_principals(session)
            by_owner, exam_map = _eval_rows_by_owner(session, principals, catalog, only_game=slug)
            all_rows = session.execute(
                select(
                    EvalSubmission.submission_id, EvalSubmission.game_slug, EvalSubmission.owner_id,
                    EvalSubmission.name, EvalSubmission.status, EvalSubmission.passed,
                    EvalSubmission.total, EvalSubmission.pass_rate, EvalSubmission.time_ms,
                    EvalSubmission.mem_mb, EvalSubmission.code_bytes, EvalSubmission.exam_ms,
                    EvalSubmission.created_at,
                ).where(EvalSubmission.game_slug == slug)
            ).all()
        rows_by_owner: dict[str, list] = defaultdict(list)
        for r in all_rows:
            if r.owner_id in principals:
                rows_by_owner[r.owner_id].append(r)

        # 排名借 leaderboard 的名次
        try:
            lb = eval_service.leaderboard(slug, limit=1000)
        except Exception:  # noqa: BLE001
            lb = []
        rank_by_owner = {e["owner"]: e["rank"] for e in lb if e.get("owner")}

        participants: list[dict] = []
        for owner_id, info in principals.items():
            stats = next((g for g in by_owner.get(owner_id, []) if g["game_slug"] == slug), None)
            if stats is None:
                continue
            rows = sorted(rows_by_owner.get(owner_id, []), key=lambda r: r.created_at or datetime.min, reverse=True)
            timeline = [{
                "submission_id": r.submission_id,
                "name": r.name,
                "status": r.status,
                "passed": r.passed,
                "total": r.total,
                "pass_rate": _pct_or_none(r.pass_rate),
                "exam_ms": r.exam_ms or 0,
                "time_ms": r.time_ms,
                "mem_mb": round(float(r.mem_mb or 0), 2),
                "code_bytes": r.code_bytes or 0,
                "created_at": iso_local(r.created_at),
            } for r in rows]
            participants.append({
                **info,
                "rank": rank_by_owner.get(owner_id),
                "best": {
                    "submission_id": stats["best_submission_id"],
                    "name": stats["best_name"],
                    "status": stats["status"],
                    "pass_rate": stats["best_pass_rate"],
                    "score": stats["score"],
                    "max_score": stats["max_score"],
                    "passed": stats["passed"],
                    "total": stats["total"],
                    "exam_ms": stats["exam_ms"],
                    "time_ms": stats["time_ms"],
                    "mem_mb": stats["mem_mb"],
                    "code_bytes": stats["code_bytes"],
                    "created_at": stats["created_at"],
                } if stats["best_submission_id"] else None,
                "status": stats["status"],
                "attempts": stats["attempts"],
                "ok": stats["ok"],
                "errors": stats["errors"],
                "exam": stats["exam"],
                "timeline": timeline,
            })
        participants.sort(key=lambda p: (
            0 if p["rank"] is not None else 1,
            p["rank"] if p["rank"] is not None else 10**9,
            p["agent"], p["model"],
        ))

        # 相对耗时（单题维度）
        best_exam = min((p["best"]["exam_ms"] for p in participants
                         if p["best"] and p["best"]["exam_ms"]), default=0)
        best_time = min((p["best"]["time_ms"] for p in participants
                         if p["best"] and p["best"]["time_ms"]), default=0)
        for p in participants:
            b = p["best"]
            if b:
                b["exam_ratio"] = round(b["exam_ms"] / best_exam, 2) if b["exam_ms"] and best_exam else None
                b["time_ratio"] = round(b["time_ms"] / best_time, 2) if b["time_ms"] and best_time else None

        ok_bests = [p["best"] for p in participants if p["best"]]
        exam_ms_vals = [b["exam_ms"] for b in ok_bests if b.get("exam_ms")]
        return {
            "game": meta,
            "kind": "eval",
            "stats": {
                "participants": len(participants),
                "with_submission": len(ok_bests),
                "avg_best_pass_rate": _pct_or_none(mean(b["pass_rate"] for b in ok_bests)) if ok_bests else None,
                "top_pass_rate": max((b["pass_rate"] for b in ok_bests), default=None),
                "fastest_exam_ms": min(exam_ms_vals) if exam_ms_vals else None,
                "avg_exam_ms": int(mean(exam_ms_vals)) if exam_ms_vals else None,
            },
            "participants": participants,
        }

    # ---- 对战天梯题 ----
    with SessionLocal() as session:
        principals = _load_principals(session)
        arena_by_owner = _arena_rows_by_owner(session, principals, catalog, only_game=slug)
        matches = session.execute(
            select(AgentMatch).where(AgentMatch.game_slug == slug, AgentMatch.status == "finished")
            .order_by(AgentMatch.created_at.desc()).limit(30)
        ).scalars().all()
        bots = {b.bot_id: b for b in session.execute(select(AgentBot)).scalars().all()}

    participants = []
    for owner_id, info in principals.items():
        row = next((r for r in arena_by_owner.get(owner_id, []) if r["game_slug"] == slug), None)
        if row is None:
            continue
        participants.append({**info, **row})
    participants.sort(key=lambda p: (
        -(p.get("rating") or 0), -p.get("played", 0), p["agent"], p["model"]
    ))
    for i, p in enumerate(participants, start=1):
        p["rank"] = i

    def _seat_view(raw: str) -> dict:
        try:
            return json.loads(raw) if raw else {}
        except Exception:  # noqa: BLE001
            return {}

    recent = []
    for m in matches:
        a = _seat_view(m.seat_a)
        b = _seat_view(m.seat_b)
        def _owner_of(seat: dict) -> dict | None:
            sid = seat.get("id")
            bot = bots.get(sid) if sid else None
            if bot is not None:
                return {"agent": bot.agent_name or "", "model": bot.model_name or "", "owner_id": bot.owner_id}
            if sid in principals:
                return {"agent": principals[sid]["agent"], "model": principals[sid]["model"], "owner_id": sid}
            return None
        recent.append({
            "match_id": m.match_id,
            "created_at": iso_local(m.created_at),
            "seat_a": {"label": a.get("id", ""), "owner": _owner_of(a)},
            "seat_b": {"label": b.get("id", ""), "owner": _owner_of(b)},
            "scores": m.scores,
            "outcomes": m.outcomes,
            "turns": m.turns,
        })

    return {
        "game": meta,
        "kind": "arena",
        "stats": {
            "participants": len(participants),
            "with_rating": sum(1 for p in participants if p.get("rating") is not None),
            "top_rating": max((p.get("rating") for p in participants if p.get("rating") is not None), default=None),
            "matches": len(matches),
        },
        "participants": participants,
        "recent_matches": recent,
    }