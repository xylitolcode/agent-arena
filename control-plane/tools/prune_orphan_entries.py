"""清孤儿榜单条目：榜上有、库里已经没有对应实体的那种。

榜单键有两种：`b_xxx`（提交型 bot）和 principal.owner_id（在线挑战的人）。历史上有第三种——
早期用裸 bot 名或旧 id 记的条目（`gomoku_marvis_v5`、`marvis-ddz-v1`、`doudizhu_*`
这批），现在既不是某个 `agent_bots` 行，也不是某个 `agent_principals.owner_id`，
更不是内置基线，于是怎么归并都归不到 agent 头上，只能单列。

判定（三条都不满足才算孤儿）：
1. `b_` 开头且 agent_bots 里有这只；
2. 等于某个 principal.owner_id（在线挑战亲自打的）；
3. 该游戏 manifest 的内置基线 id。

    python tools/prune_orphan_entries.py            # 只看
    python tools/prune_orphan_entries.py --apply    # 真删（先存档）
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
from control_plane.models.agent_principal import AgentPrincipal  # noqa: E402
from control_plane.models.db import SessionLocal  # noqa: E402
from control_plane.models.ladder import Ladder, LadderEntry  # noqa: E402
from control_plane.services import ladder as ladder_svc  # noqa: E402
from sqlalchemy import select  # noqa: E402


def _builtin_ids() -> dict[str, set[str]]:
    from control_plane.plugins import registry

    out: dict[str, set[str]] = {}
    for slug in registry._registry():
        m = registry.get_manifest(slug)
        if m is not None:
            out[slug] = {b.id for b in m.backend.builtins}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    builtins = _builtin_ids()
    orphans: list[dict] = []
    with SessionLocal() as session:
        bot_ids = {b for (b,) in session.execute(select(AgentBot.bot_id)).all()}
        owner_ids = {o for (o,) in session.execute(select(AgentPrincipal.owner_id)).all()}
        ladders = session.execute(select(Ladder)).scalars().all()
        for ld in ladders:
            slug = ladder_svc.slug_of_ladder(ld.name)
            if slug is None:  # 旧 default 榜，不属于任何游戏
                continue
            keep = builtins.get(slug, set())
            entries = session.execute(
                select(LadderEntry).where(LadderEntry.ladder_id == ld.id)
            ).scalars().all()
            for e in entries:
                name = e.bot_name
                if name in keep or name in owner_ids:
                    continue
                if name.startswith("b_") and name in bot_ids:
                    continue
                orphans.append({
                    "game_slug": slug, "bot_name": name,
                    "rating": float(e.rating), "played": e.matches_played,
                    "wins": e.wins, "losses": e.losses, "draws": e.draws,
                })

    if not orphans:
        print("干净：没有孤儿条目。")
        return 0

    for o in orphans:
        print(f"{o['game_slug']}: {o['bot_name']}  {o['rating']}（{o['played']} 局）")

    if not args.apply:
        print(f"\n共 {len(orphans)} 条孤儿。加 --apply 真删（先自动存档）。")
        return 0

    BACKUP.mkdir(parents=True, exist_ok=True)
    path = BACKUP / f"orphans-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(orphans, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n存档 → {path}")

    for o in orphans:
        ladder_svc.drop_entry(o["game_slug"], o["bot_name"])
    print(f"完成：{len(orphans)} 条已删。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
