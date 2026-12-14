"""组队局（多 bot 打多 bot）数据层自检。

跑法：control-plane/.venv/Scripts/python.exe selftest_teams.py

覆盖：
1. manifest teams 声明校验（2v2 合法 / 人数对不上要炸）
2. runner：config["teams"] 下发、队名次落座位、replay 带队伍
3. 自由混战老行为不变
4. apply_ranking 组队口径：同队不算分、跨队按队总分
5. agent_match 组队校验与落库
6. live 建会话 / 驱动器终局带队总分

ELO 用 __t_* 假名字，跑完按快照还原，不污染真实榜。
"""
from __future__ import annotations

import json
import sys
from types import SimpleNamespace

from sqlalchemy import select

from arena_runner import InProcessBotClient, Seat, rank_outcomes, run_match, team_scores
from control_plane.models.agent_bot import AgentBot
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.ladder import Ladder, LadderEntry
from control_plane.plugins import registry
from control_plane.plugins.manifest import (
    BackendDecl, FrontendDecl, GameManifest, Players, TeamsDecl,
)
from control_plane.services import agent_match, live_session
from control_plane.services import ladder as ladder_svc
from control_plane.services.live_driver import SteppedMatch

FAIL = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


# ---- 假的 4 座团队内核：每座每 tick 交 GO 得 1 分 -------------------------
class FourSeatGame:
    def __init__(self) -> None:
        self.seen_teams = None

    def init(self, seed, config, seats):
        self.seen_teams = config.get("teams")
        return SimpleNamespace(scores=[0] * seats, tick=0, max=2, teams=self.seen_teams)

    def observe(self, state, seat):
        return {"legal_actions": ["GO", "STAY"], "visible": {"seat": seat, "turn": state.tick}}

    def step(self, state, actions):
        for i, act in enumerate(actions):
            if isinstance(act, dict) and act.get("action") == "GO":
                state.scores[i] += 1
        state.tick += 1
        return state

    def result(self, state):
        return {"scores": list(state.scores)}

    def is_terminal(self, state):
        return state.tick >= state.max

    def hash(self, state):
        return repr((state.tick, state.scores))


def _seat(name: str, team, action: str) -> Seat:
    return Seat(InProcessBotClient(lambda obs, rng: {"action": action}), name=name, team=team)


def main() -> int:
    registry.reload()
    init_db()

    print("[1] manifest teams 声明")
    ok = GameManifest(
        slug="arena-2v2", name="2v2 测试",
        backend=BackendDecl(
            players=Players(min=4, max=4), teams=TeamsDecl(count=2, size=2),
            difficulty_stars=1, time_limit_s=120, kernel="x:Y",
            challenger_prompt="challenger-prompt.md",
        ),
            frontend=FrontendDecl(board="cells"),
    )
    check("2x2 合法", ok.backend.teams.count == 2)
    try:
        GameManifest(
            slug="bad-2v2", name="坏",
            backend=BackendDecl(
                players=Players(min=3, max=3), teams=TeamsDecl(count=2, size=2),
                difficulty_stars=1, time_limit_s=120, kernel="x:Y",
                challenger_prompt="challenger-prompt.md",
            ),
                frontend=FrontendDecl(board="cells"),
        )
        check("人数对不上要炸", False)
    except Exception as e:  # noqa: BLE001
        check("人数对不上要炸", "不一致" in str(e), str(e)[:60])

    print("[2] runner：组队名次 + config 下发")
    game = FourSeatGame()
    seats = [
        _seat("a1", 0, "GO"), _seat("a2", 0, "GO"),
        _seat("b1", 1, "STAY"), _seat("b2", 1, "STAY"),
    ]
    r = run_match(game, seed=7, config={"game_version": "9.9.9"}, seats=seats)
    check("config.teams 下发给内核", game.seen_teams == ["0", "0", "1", "1"], str(game.seen_teams))
    check("队总分", r.team_scores == {"0": 4.0, "1": 0.0}, json.dumps(r.team_scores))
    check("胜队", r.winner_team == "0", str(r.winner_team))
    check("同队同胜负", r.outcomes == ["win", "win", "loss", "loss"], json.dumps(r.outcomes))
    check("replay 带队伍表", r.replay.get("teams") == ["0", "0", "1", "1"])
    check("replay bots 带 team", r.replay["bots"][3].get("team") == "1")
    check("replay 带队总分", r.replay["results"]["team_scores"] == {"0": 4.0, "1": 0.0})

    print("[3] 自由混战老行为")
    free = [_seat("p0", None, "GO"), _seat("p1", None, "STAY"),
            _seat("p2", None, "STAY"), _seat("p3", None, "STAY")]
    r2 = run_match(FourSeatGame(), seed=7, config={}, seats=free)
    check("没 team 不上报", r2.teams is None and r2.team_scores is None)
    check("按座位排名次", r2.outcomes[0] == "win" and r2.outcomes[1] == "loss", json.dumps(r2.outcomes))
    check("replay 不塞 teams", "teams" not in r2.replay)
    check("legacy rank_outcomes 三座", rank_outcomes({"scores": [5, 2, 1], "winner": 0}, 3)
          == ["win", "loss", "loss"])

    print("[4] 半队半散直接拒")
    try:
        run_match(FourSeatGame(), seed=1, config={},
                  seats=[_seat("x", 0, "GO"), _seat("y", None, "GO")])
        check("半队半散被拒", False)
    except ValueError as e:
        check("半队半散被拒", "整桌" in str(e), str(e))
    try:
        run_match(FourSeatGame(), seed=1, config={},
                  seats=[_seat("x", 0, "GO"), _seat("y", 0, "GO")])
        check("单队被拒", False)
    except ValueError as e:
        check("单队被拒", "两队" in str(e), str(e))

    print("[5] apply_ranking 组队口径")
    names = ["__t_a", "__t_b", "__t_c", "__t_d"]
    snap = _snapshot_ladder("doudizhu")
    try:
        pairs = ladder_svc.apply_ranking(names, [3.0, 1.0, 2.0, 0.0], "doudizhu",
                                         teams=["0", "0", "1", "1"])
        check("跨队 4 对、同队不计", len(pairs) == 4, str(len(pairs)))
        with SessionLocal() as s:
            rows = {e.bot_name: float(e.rating) for e in s.query(LadderEntry)
                    .join(Ladder, LadderEntry.ladder_id == Ladder.id)
                    .filter(Ladder.name == "g:doudizhu").all()}
        check("胜队都涨分", rows["__t_a"] > 1600 and rows["__t_b"] > 1600,
              f"{rows.get('__t_a')}/{rows.get('__t_b')}")
        check("负队都掉分", rows["__t_c"] < 1600 and rows["__t_d"] < 1600,
              f"{rows.get('__t_c')}/{rows.get('__t_d')}")
        # 逐对落库，队友之间会有极小的先后手漂移；口径要求同胜负，不强求小数点后一致
        check("同队涨幅接近", abs(rows["__t_a"] - rows["__t_b"]) < 1.0,
              f"{rows.get('__t_a')}/{rows.get('__t_b')}")
    finally:
        _restore_ladder("doudizhu", snap)
        with SessionLocal() as s:
            for n in names:
                e = s.execute(
                    select(LadderEntry).join(Ladder, LadderEntry.ladder_id == Ladder.id)
                    .where(Ladder.name == "g:doudizhu", LadderEntry.bot_name == n)
                ).scalar_one_or_none()
                if e is not None:
                    s.delete(e)
            s.commit()
        check("榜单已还原", _snapshot_ladder("doudizhu") == snap)

    print("[6] agent_match 组队校验与落库")
    try:
        agent_match.create_match(
            seats=[{"type": "baseline", "id": "ddz_random", "team": 0},
                   {"type": "baseline", "id": "ddz_greedy", "team": 1},
                   {"type": "baseline", "id": "ddz_planner"}],
            game_slug="doudizhu", affect_ladder=False, owner_id="local",
        )
        check("漏填 team 被拒", False)
    except ValueError as e:
        check("漏填 team 被拒", "整桌" in str(e), str(e))

    m = agent_match.create_match(
        seats=[{"type": "baseline", "id": "ddz_random", "team": 0},
               {"type": "baseline", "id": "ddz_greedy", "team": 1},
               {"type": "baseline", "id": "ddz_planner", "team": 1}],
        game_slug="doudizhu", affect_ladder=False, owner_id="local",
    )
    check("跑完带 teams", m["teams"] == ["0", "1", "1"], json.dumps(m["teams"]))
    check("队总分两个键", set(m["team_scores"]) == {"0", "1"}, json.dumps(m["team_scores"]))
    check("胜队在列", m["winner_team"] in {"0", "1", None}, str(m["winner_team"]))
    check("同队胜负一致",
          m["outcomes"][1] == m["outcomes"][2], json.dumps(m["outcomes"]))
    got = agent_match.get_match(m["match_id"], owner_id="local")
    check("落库读得回 teams", got["teams"] == ["0", "1", "1"], json.dumps(got["teams"] if got else None))

    print("[7] duel_teams 参数校验")
    try:
        agent_match.duel_teams(["b_a"], ["b_b", "b_c"], game_slug="doudizhu")
        check("人数不等被拒", False)
    except ValueError as e:
        check("人数不等被拒", "一样" in str(e), str(e))

    print("[8] live：建会话 + 驱动器终局")
    s = live_session.create_session(
        game_slug="doudizhu",
        seats=[{"name": "ddz_random", "team": 0},
               {"name": "ddz_greedy", "team": 1},
               {"name": "ddz_planner", "team": 1}],
    )
    check("会话 seats 带 team", [x["team"] for x in s["seats"]] == [0, 1, 1],
          json.dumps(s["seats"]))
    drv = SteppedMatch(seed=12345, game_slug="doudizhu",
                       seats_spec=[{"name": "ddz_random", "kind": "baseline", "team": 0},
                                   {"name": "ddz_greedy", "kind": "baseline", "team": 1},
                                   {"name": "ddz_planner", "kind": "baseline", "team": 1}])
    check("driver.team_ids", drv.team_ids == ["0", "1", "1"], str(drv.team_ids))
    drv.start()
    guard = 0
    while not drv.finished and guard < 5000:
        drv.step()
        guard += 1
    end = drv.end_frame(0)
    check("终局落成", drv.finished, f"guard={guard}")
    check("end 带队总分", set(end.get("team_scores") or {}) == {"0", "1"}, json.dumps(end.get("team_scores")))
    check("end 胜负按队", end["outcomes"][1] == end["outcomes"][2], json.dumps(end["outcomes"]))
    rep = drv.replay()
    check("replay 带 teams", rep.get("teams") == ["0", "1", "1"])

    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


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
