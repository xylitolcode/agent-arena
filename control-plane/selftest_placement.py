"""定级赛（placement）自检。

跑法：control-plane/.venv/Scripts/python.exe selftest_placement.py

用 gomoku 榜做实验场，结束按 bot_id 清理条目与对局，不动别人的分。
"""
from __future__ import annotations

import sys

from sqlalchemy import delete, select

from control_plane.models.agent_bot import AgentBot
from control_plane.models.agent_match import AgentMatch
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.plugins import registry
from control_plane.services import agent_bot, agent_budget, agent_match
from control_plane.services import ladder as L

OWNER = "u_selftest_placement"
SLUG = "gomoku"
SRC = "def handler(obs, rng):\n    return {\"action\": obs[\"legal_actions\"][0]}\n"

FAIL = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def main() -> int:
    registry.reload()
    init_db()
    clean()
    agent_budget.start_session(OWNER, time_budget_s=3600, trial_budget=100)

    print("[1] 没上过榜的 bot 处于定级期")
    st = L.placement_state(SLUG, "b_notexist")
    check("provisional", st["provisional"] is True)
    check("required=3", st["required"] == 3)
    check("remaining=3", st["remaining"] == 3)

    a = agent_bot.submit_bot(SLUG, "pl_a", SRC, owner_id=OWNER)
    b = agent_bot.submit_bot(SLUG, "pl_b", SRC, owner_id=OWNER, new=True)
    check("两个测试 bot 都 built", a["build_status"] == b["build_status"] == "built")
    check("bot 详情带 placement", a["placement"]["remaining"] == 3, str(a.get("placement")))

    print("[2] 定级期：能打基线，不能打别的 bot")
    r = agent_match.create_match(
        seats=[{"type": "bot", "id": a["bot_id"]}, {"type": "baseline", "id": "gomoku_random"}],
        game_slug=SLUG, affect_ladder=True, owner_id=OWNER,
    )
    check("对基线正式局成功", r["rating"] is not None)
    st = L.placement_state(SLUG, a["bot_id"])
    check("进度变 1/3", (st["played"], st["remaining"]) == (1, 2), str(st))

    try:
        agent_match.create_match(
            seats=[{"type": "bot", "id": a["bot_id"]}, {"type": "bot", "id": b["bot_id"]}],
            game_slug=SLUG, affect_ladder=True, owner_id=OWNER,
        )
        check("对 bot 被拒", False)
    except ValueError as e:
        msg = str(e)
        check("对 bot 被拒", "定级" in msg, msg)
        check("提示还剩几局", "还剩 2 局" in msg, msg)

    print("[3] 定级期 duel 不计正式分，练习照打")
    try:
        agent_match.duel(a["bot_id"], b["bot_id"], rounds=1, game_slug=SLUG,
                         affect_ladder=True, owner_id=OWNER)
        check("duel 正式分被拒", False)
    except ValueError as e:
        check("duel 正式分被拒", "定级" in str(e), str(e))
    d = agent_match.duel(a["bot_id"], b["bot_id"], rounds=1, game_slug=SLUG,
                         affect_ladder=False, owner_id=OWNER)
    check("练习局照打", d["wins"] + d["draws"] + d["losses"] == 1)

    print("[4] 打满 3 局进池，之后 bot-vs-bot 能计分")
    for who in (a["bot_id"], b["bot_id"]):
        need = L.placement_state(SLUG, who)["remaining"]
        for i in range(need):
            agent_match.create_match(
                seats=[{"type": "bot", "id": who},
                       {"type": "baseline", "id": "gomoku_greedy" if i % 2 else "gomoku_random"}],
                game_slug=SLUG, affect_ladder=True, owner_id=OWNER,
            )
    st = L.placement_state(SLUG, a["bot_id"])
    check("已出定级", st["provisional"] is False, str(st))
    check("另一个也出定级", L.placement_state(SLUG, b["bot_id"])["provisional"] is False)
    r = agent_match.create_match(
        seats=[{"type": "bot", "id": a["bot_id"]}, {"type": "bot", "id": b["bot_id"]}],
        game_slug=SLUG, affect_ladder=True, owner_id=OWNER,
    )
    check("进池后能打 bot 计分", r["rating"] is not None)

    print("[5] 榜单标记只给挑战者 bot，不给内置基线")
    # 再造一个刚打一局的 bot，验「定级中」标记还挂在它头上
    c = agent_bot.submit_bot(SLUG, "pl_c", SRC, owner_id=OWNER, new=True)
    agent_match.create_match(
        seats=[{"type": "bot", "id": c["bot_id"]}, {"type": "baseline", "id": "gomoku_random"}],
        game_slug=SLUG, affect_ladder=True, owner_id=OWNER,
    )
    rows = {x["bot_id"]: x for x in L.leaderboard(SLUG, collapse=False)}
    check("bot 已非定级", rows[a["bot_id"]]["provisional"] is False)
    check("刚打一局的仍在定级", rows[c["bot_id"]]["provisional"] is True,
          str(rows[c["bot_id"]].get("placement_left")))
    check("placement_left 算对", rows[c["bot_id"]]["placement_left"] == 2,
          str(rows[c["bot_id"]].get("placement_left")))
    base = [x for x in rows.values() if not x["bot_id"].startswith("b_")]
    check("基线不标定级", all(not x["provisional"] for x in base), str(len(base)))

    clean()
    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


def clean() -> None:
    """删掉本自检造的 bot / 对局 / 榜条目。"""
    with SessionLocal() as s:
        ids = [b.bot_id for b in s.execute(
            select(AgentBot).where(AgentBot.owner_id == OWNER)
        ).scalars().all()]
        lad = s.execute(select(Ladder).where(Ladder.name == L.game_ladder_name(SLUG))).scalar_one_or_none()
        if lad is not None and ids:
            s.execute(delete(LadderEntry).where(
                LadderEntry.ladder_id == lad.id, LadderEntry.bot_name.in_(ids)
            ))
        s.execute(delete(AgentMatch).where(AgentMatch.owner_id == OWNER))
        s.execute(delete(AgentBot).where(AgentBot.owner_id == OWNER))
        s.commit()


if __name__ == "__main__":
    sys.exit(main())
