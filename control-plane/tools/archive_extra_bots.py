"""把历史遗留的多版本 bot 收成一只：留最能打的那只，其余归档退役。

语义从「每挑战一轮就多一只 bot」改成「同一只 bot 持续迭代」之后，历史上按旧
玩法攒下的 v1..v6 还挂着 active。它们不会再被管，就在榜上/列表里当孤儿。

处理：每个 (owner_id, game_slug) 的 active bot 里，留榜上分最高的那只（同分取
最新创建），其余置 retired 并撤掉它们的榜条目。源码留在库里，随时能翻。

    python tools/archive_extra_bots.py            # 只看
    python tools/archive_extra_bots.py --apply    # 真退役（先存档）

存档写 .agent-team/artifacts/bot-dedupe/<时间戳>.json。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKUP = ROOT / ".agent-team" / "artifacts" / "bot-dedupe"

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from control_plane.models.agent_bot import AgentBot  # noqa: E402
from control_plane.models.db import SessionLocal  # noqa: E402
from control_plane.models.ladder import Ladder, LadderEntry  # noqa: E402
from control_plane.services import ladder as ladder_svc  # noqa: E402
from sqlalchemy import select  # noqa: E402


def _ratings(session, game_slug: str) -> dict[str, dict]:
    ld = session.execute(
        select(Ladder).where(Ladder.name == ladder_svc.game_ladder_name(game_slug))
    ).scalar_one_or_none()
    if ld is None:
        return {}
    entries = session.execute(
        select(LadderEntry).where(LadderEntry.ladder_id == ld.id)
    ).scalars().all()
    return {
        e.bot_name: {
            "rating": float(e.rating), "played": e.matches_played,
            "wins": e.wins, "losses": e.losses, "draws": e.draws,
        }
        for e in entries
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    plan: list[dict] = []
    with SessionLocal() as session:
        bots = session.execute(
            select(AgentBot).where(AgentBot.lifecycle_status == "active")
        ).scalars().all()
        groups: dict[tuple[str, str], list[AgentBot]] = defaultdict(list)
        for b in bots:
            groups[(b.owner_id, b.game_slug or "")].append(b)
        for (owner, game), rows in sorted(groups.items()):
            if len(rows) < 2:
                continue
            ratings = _ratings(session, game)
            rows.sort(key=lambda b: (
                -ratings.get(b.bot_id, {}).get("rating", 0.0),
                -(b.created_at.timestamp() if b.created_at else 0),
            ))
            keep, drop = rows[0], rows[1:]
            plan.append({
                "owner": owner, "game_slug": game,
                "keep": {"bot_id": keep.bot_id, "name": keep.name,
                         "rating": ratings.get(keep.bot_id, {}).get("rating")},
                "drop": [{
                    "bot_id": b.bot_id, "name": b.name, "version": b.version,
                    "source": b.source, "created_at": b.created_at.isoformat() if b.created_at else None,
                    "ladder": ratings.get(b.bot_id),
                } for b in drop],
            })

    if not plan:
        print("干净：每个 agent 在每个游戏都只有一只 active bot。")
        return 0

    for p in plan:
        k = p["keep"]
        print(f"{p['owner']} @ {p['game_slug'] or '(默认)'}: 留 {k['bot_id']} {k['name']}"
              f"（{k['rating'] if k['rating'] is not None else '无条目'}）")
        for d in p["drop"]:
            r = d["ladder"]
            print(f"    归档 {d['bot_id']} {d['name']} v{d['version']}"
                  f"（{r['rating'] if r else '无条目'}）")

    if not args.apply:
        print(f"\n共 {sum(len(p['drop']) for p in plan)} 只待归档。加 --apply 真退役（先自动存档）。")
        return 0

    BACKUP.mkdir(parents=True, exist_ok=True)
    path = BACKUP / f"archive-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n存档 → {path}")

    for p in plan:
        for d in p["drop"]:
            with SessionLocal() as session:
                row = session.execute(
                    select(AgentBot).where(AgentBot.bot_id == d["bot_id"])
                ).scalar_one_or_none()
                if row is None:
                    continue
                row.lifecycle_status = "retired"
                row.is_primary = False
                session.commit()
            ladder_svc.drop_entry(p["game_slug"], d["bot_id"])
    print(f"完成：{sum(len(p['drop']) for p in plan)} 只已归档退役。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
