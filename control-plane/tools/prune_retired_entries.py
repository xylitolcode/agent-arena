"""清理榜单上的退役残留：已退役 bot 的成绩不该再挂着。

退役接口从这一版起会自己撤榜条目，但更早退役的那批（claude-code 的两条 stud
之类）条目还在。这个脚本只做一件事：退役 bot → 撤掉它在榜上的那一行。

**不动 active 的 bot**：组队局（2v2）一个 agent 要摆两只 bot，持有数量本来就不设
上限；榜单上「一个 agent 一个代表」是读取时归并出来的（services/ladder.py），
不需要把多余的 bot 退役掉。

    python tools/prune_retired_entries.py            # 只看，不改
    python tools/prune_retired_entries.py --apply    # 真撤（先存档）

存档写 .agent-team/artifacts/bot-dedupe/<时间戳>.json。
"""
from __future__ import annotations

import argparse
import json
import sys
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


def _ladder_rows(session, game_slug: str) -> dict[str, dict]:
    ladder = session.execute(
        select(Ladder).where(Ladder.name == ladder_svc.game_ladder_name(game_slug))
    ).scalar_one_or_none()
    if ladder is None:
        return {}
    entries = session.execute(
        select(LadderEntry).where(LadderEntry.ladder_id == ladder.id)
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
    ap.add_argument("--apply", action="store_true", help="真撤；不给就只打印")
    args = ap.parse_args()

    stale: list[dict] = []
    with SessionLocal() as session:
        retired = session.execute(
            select(AgentBot).where(AgentBot.lifecycle_status != "active")
        ).scalars().all()
        cache: dict[str, dict[str, dict]] = {}
        for b in retired:
            slug = b.game_slug or ""
            if slug not in cache:
                cache[slug] = _ladder_rows(session, slug)
            entry = cache[slug].get(b.bot_id)
            if entry is None:
                continue
            stale.append({
                "owner": b.owner_id, "game_slug": slug, "bot_id": b.bot_id,
                "name": b.name, "ladder": entry,
            })

    if not stale:
        print("干净：榜上没有退役 bot 的残留条目。")
        return 0

    for s in stale:
        print(f"{s['owner']} @ {s['game_slug'] or '(默认)'}: 撤 {s['bot_id']} {s['name']}"
              f"（{s['ladder']['rating']}，{s['ladder']['played']} 局）")

    if not args.apply:
        print("\n只看不改。加 --apply 真撤（先自动存档）。")
        return 0

    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = BACKUP / f"prune-{stamp}.json"
    path.write_text(json.dumps(stale, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n存档 → {path}")

    for s in stale:
        ladder_svc.drop_entry(s["game_slug"], s["bot_id"])
    print(f"完成：{len(stale)} 条已撤。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
