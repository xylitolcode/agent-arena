"""三人局（斗地主）多座入口自检。

跑法：control-plane/.venv/Scripts/python.exe selftest_three_seats.py

不往真实榜单写假战绩：
- 对局一律 affect_ladder=False，N 座入榜分支用 monkeypatch 拦下来验参数；
- ELO 只拿 __t_* 假名字验一回合，完了按快照删干净。
"""
from __future__ import annotations

import json
import sys

from sqlalchemy import select

from control_plane.models.db import SessionLocal, init_db
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.plugins import registry
from control_plane.services import agent_match, challenge
from control_plane.services import ladder as ladder_svc

FAIL = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def main() -> int:
    registry.reload()
    init_db()

    print("[1] manifest 座位范围")
    check("doudizhu 是 3..3", agent_match._required_players("doudizhu") == (3, 3))
    check("gomoku 是 2..2", agent_match._required_players("gomoku") == (2, 2))

    print("[2] 两座打三人局：自动补到三座（fill 缺省取该游戏首个内置基线）")
    fillr = agent_match.create_match(
        seats=[{"type": "baseline", "id": "ddz_random"},
               {"type": "baseline", "id": "ddz_greedy"}],
        game_slug="doudizhu", affect_ladder=False, owner_id="local",
    )
    check("自动补齐到三座", len(fillr["seats"]) == 3, json.dumps([s.get("id") for s in fillr["seats"]]))
    check("补的是内置基线", fillr["seats"][2]["type"] == "baseline", json.dumps(fillr["seats"][2]))

    print("[3] 三座真跑一局（写库、写回放，不写榜）")
    r = agent_match.create_match(
        seats=[{"type": "baseline", "id": "ddz_random"},
               {"type": "baseline", "id": "ddz_greedy"},
               {"type": "baseline", "id": "ddz_planner"}],
        game_slug="doudizhu", affect_ladder=False, owner_id="local",
    )
    check("三个比分", len(r["scores"]) == 3, json.dumps(r["scores"]))
    check("winner_seat 有值", isinstance(r["winner_seat"], int), str(r["winner_seat"]))
    check("seats 回显三座", len(r["seats"]) == 3)
    check("没写 rating", r["rating"] is None)

    print("[4] 落库的 seats 列读得回来")
    got = agent_match.get_match(r["match_id"], owner_id="local")
    check("dump.seats 三座", got is not None and len(got["seats"]) == 3,
          json.dumps(got["seats"]) if got else "None")
    check("seat_a/seat_b 仍在", got is not None and got["seat_a"]["id"] == "ddz_random")

    print("[5] N 座入榜走 apply_ranking，不是 apply_result")
    captured: dict = {}

    def fake_ranking(names, scores, game_slug, teams=None):
        captured["names"], captured["scores"], captured["slug"] = names, scores, game_slug
        captured["teams"] = teams
        return [{"ladder": "g:" + game_slug, "game_slug": game_slug}]

    real = agent_match.apply_ranking
    agent_match.apply_ranking = fake_ranking
    try:
        r2 = agent_match.create_match(
            seats=[{"type": "baseline", "id": "ddz_random"},
                   {"type": "baseline", "id": "ddz_greedy"},
                   {"type": "baseline", "id": "ddz_planner"}],
            game_slug="doudizhu", affect_ladder=True, owner_id="local",
        )
    finally:
        agent_match.apply_ranking = real
    check("apply_ranking 被调用", len(captured.get("names", [])) == 3, json.dumps(captured.get("names")))
    check("传的是 doudizhu", captured.get("slug") == "doudizhu")
    check("rating 落进返回体", r2["rating"] is not None)

    print("[6] duel 在三人局自动补第三座并轮转")
    # duel 按 owner 取 bot，测试里两个 bot 不同 owner：临时放宽成按 id 取
    # 旧写法把两个历史 bot 的 id 写死，库一清红一片；现在先探活，不在就跳过这一段
    DUEL_A, DUEL_B = "b_2b60a2c8", "b_71005960"
    have = all(_get_bot_any_owner(b, "u_7ec1c226") for b in (DUEL_A, DUEL_B))
    if not have:
        print("  skip 两个历史 doudizhu bot 已不在库里（清理过），跳过 duel 轮转段；"
              "[7] 的 challenge 补座仍覆盖自动补齐")
        d = None
    else:
        real_get_bot = agent_match.get_bot
        agent_match.get_bot = _get_bot_any_owner
        try:
            d = agent_match.duel(
                bot_a=DUEL_A, bot_b=DUEL_B, rounds=3, game_slug="doudizhu",
                affect_ladder=False, owner_id="u_7ec1c226",
            )
        finally:
            agent_match.get_bot = real_get_bot
    if d is not None:
        check("fill 补了一人", len(d["fill"]) == 1, json.dumps(d["fill"]))
        check("w+d+l=3", d["wins"] + d["draws"] + d["losses"] == 3)
        check("座位轮转过", len({g["bot_a_seat"] for g in d["games"]}) > 1,
              json.dumps([g["bot_a_seat"] for g in d["games"]]))
        check("每局都三座", all(len(g["scores"]) == 3 for g in d["games"]))

    print("[7] challenge 三人局自动补齐")
    ch = challenge.challenge("ddz_random", "ddz_greedy", affect_ladder=False, game_slug="doudizhu")
    check("三个人", len(ch["seats"]) == 3, json.dumps(ch["seats"]))
    check("三个比分", len(ch["scores"]) == 3)
    ch2 = challenge.challenge("ddz_random", "ddz_greedy", affect_ladder=False, game_slug="doudizhu",
                              seats=["ddz_planner", "ddz_random"])
    check("显式 seats 生效", ch2["seats"] == ["ddz_random", "ddz_planner", "ddz_random"],
          json.dumps(ch2["seats"]))

    print("[8] 两座游戏没有被改坏")
    g = challenge.challenge("gomoku_random", "gomoku_random", affect_ladder=False, game_slug="gomoku")
    check("gomoku 仍是两座", len(g["scores"]) == 2 and len(g["seats"]) == 2)

    print("[9] apply_ranking：同名座位不计自战；一局 3 人 3 对")
    names = ["__t_a", "__t_b", "__t_c"]
    snap = _snapshot_ladder("doudizhu")
    try:
        pairs = ladder_svc.apply_ranking(names, [3.0, 1.0, 0.0], "doudizhu")
        check("三对", len(pairs) == 3, str(len(pairs)))
        with SessionLocal() as s:
            rows = {e.bot_name: float(e.rating) for e in s.query(LadderEntry)
                    .join(Ladder, LadderEntry.ladder_id == Ladder.id)
                    .filter(Ladder.name == "g:doudizhu").all()}
        check("第一名涨分", rows["__t_a"] > 1600, str(rows.get("__t_a")))
        check("垫底掉分", rows["__t_c"] < 1600, str(rows.get("__t_c")))
        dup = ladder_svc.apply_ranking(["__t_a", "__t_a", "__t_b"], [3.0, 1.0, 0.0], "doudizhu")
        check("同名座位跳过自战", len(dup) == 2, str(len(dup)))
    finally:
        _restore_ladder("doudizhu", snap)
        with SessionLocal() as s:
            for n in names:
                e = s.execute(
                    select(LadderEntry).join(
                        Ladder, LadderEntry.ladder_id == Ladder.id
                    ).where(Ladder.name == "g:doudizhu", LadderEntry.bot_name == n)
                ).scalar_one_or_none()
                if e is not None:
                    s.delete(e)
            s.commit()
        after = _snapshot_ladder("doudizhu")
        check("榜单已还原", after == snap, f"{len(snap)} -> {len(after)}")

    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


def _get_bot_any_owner(bot_id: str, owner_id: str = "local") -> dict | None:
    from control_plane.models.agent_bot import AgentBot

    with SessionLocal() as s:
        b = s.execute(select(AgentBot).where(AgentBot.bot_id == bot_id)).scalar_one_or_none()
        if b is None:
            return None
        return {
            "bot_id": b.bot_id, "name": b.name, "game_slug": b.game_slug,
            "build_status": b.build_status, "lifecycle_status": b.lifecycle_status,
        }


def _snapshot_ladder(slug: str) -> dict:
    with SessionLocal() as s:
        rows = s.query(LadderEntry).join(Ladder, LadderEntry.ladder_id == Ladder.id)\
            .filter(Ladder.name == ladder_svc.game_ladder_name(slug)).all()
        return {e.bot_name: (float(e.rating), e.wins, e.losses, e.draws, e.matches_played)
                for e in rows}


def _restore_ladder(slug: str, snap: dict) -> None:
    with SessionLocal() as s:
        lad = s.query(Ladder).filter(Ladder.name == ladder_svc.game_ladder_name(slug)).first()
        if lad is None:
            return
        rows = s.query(LadderEntry).filter(LadderEntry.ladder_id == lad.id).all()
        for e in rows:
            if e.bot_name in snap:
                rating, w, l, d, played = snap[e.bot_name]
                e.rating, e.wins, e.losses, e.draws, e.matches_played = rating, w, l, d, played
            else:
                s.delete(e)
        s.commit()


if __name__ == "__main__":
    sys.exit(main())
