"""把历史 rating 从统一 default 榜重放到各游戏榜（per-game ELO）。

做法：不猜、不换算——按 `agent_matches` 的时间序把每一局重新走一遍 ELO，
写入 `ladders.name = "g:<game_slug>"`。重放是幂等的（--reset 先清空游戏榜）。

    uv run python migrate_per_game_elo.py --reset          # 真正执行前先 --dry-run 看一眼
    uv run python migrate_per_game_elo.py --dry-run

跑完 `default` 榜停写、只留作旧快照；`/api/ladder?game_slug=` 走新榜，
不带参数走全站合并视图。
"""
from __future__ import annotations

import argparse
import json

from sqlalchemy import delete, select

from control_plane.models.agent_match import AgentMatch
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.services.ladder import GAME_LADDER_PREFIX, apply_result, slug_of_ladder


def _seat_name(raw: str | None) -> str | None:
    try:
        obj = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict):
        return obj.get("name") or obj.get("id")
    return None


def _reset_game_ladders(session) -> int:
    ladders = session.execute(select(Ladder)).scalars().all()
    doomed = [ld for ld in ladders if slug_of_ladder(ld.name)]
    if not doomed:
        return 0
    ids = [ld.id for ld in doomed]
    session.execute(delete(LadderEntry).where(LadderEntry.ladder_id.in_(ids)))
    session.execute(delete(Ladder).where(Ladder.id.in_(ids)))
    session.commit()
    return len(ids)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="先清空所有 g:<slug> 游戏榜")
    ap.add_argument("--dry-run", action="store_true", help="只统计不写库")
    args = ap.parse_args()

    init_db()
    with SessionLocal() as session:
        rows = session.execute(
            select(AgentMatch)
            .where(AgentMatch.status == "finished")
            .order_by(AgentMatch.finished_at.asc(), AgentMatch.id.asc())
        ).scalars().all()
        # 材质化，别让会话在 apply_result 自己开新连接时挂着连接
        jobs = []
        skipped = 0
        for m in rows:
            a, b = _seat_name(m.seat_a), _seat_name(m.seat_b)
            try:
                scores = json.loads(m.scores or "[]")
            except json.JSONDecodeError:
                scores = []
            if not a or not b or len(scores) < 2:
                skipped += 1
                continue
            s0, s1 = float(scores[0]), float(scores[1])
            score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)
            jobs.append((m.game_slug, a, b, score_a))

    print(f"可重放 {len(jobs)} 局，跳过 {skipped} 局（座位/比分缺失）")
    by_game: dict[str, int] = {}
    for slug, *_ in jobs:
        by_game[slug] = by_game.get(slug, 0) + 1
    for slug, n in sorted(by_game.items()):
        print(f"  {slug}: {n}")

    if args.dry_run:
        print("dry-run：不写库")
        return

    with SessionLocal() as session:
        if args.reset:
            n = _reset_game_ladders(session)
            print(f"已清空 {n} 张游戏榜")

    for slug, a, b, score_a in jobs:
        apply_result(a, b, score_a, game_slug=slug)

    with SessionLocal() as session:
        ladders = [ld.name for ld in session.execute(select(Ladder)).scalars().all()
                   if ld.name.startswith(GAME_LADDER_PREFIX)]
        entries = session.execute(select(LadderEntry)).scalars().all()
        print(f"重放完成：{len(ladders)} 张游戏榜，{len(entries)} 条榜单条目")
        for name in sorted(ladders):
            print(f"  {name}")


if __name__ == "__main__":
    main()
