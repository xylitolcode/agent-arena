"""lane-clash 平台接入自检：4 座组队局、回放队伍字段、编成护栏、观战席位。

    uv run python selftest_lane_clash.py   （在 control-plane/ 下）
"""
from __future__ import annotations

import json
import os

import selftest_clean
from control_plane.models.db import init_db
from control_plane.plugins import registry
from control_plane.services import agent_match, challenge, live_session

selftest_clean.auto()

init_db()
OWNER = "test-official"
GAME = "lane-clash"
SEATS = [
    {"type": "baseline", "id": "lane_pusher", "team": 0},
    {"type": "baseline", "id": "lane_captain", "team": 0},
    {"type": "baseline", "id": "lane_pusher", "team": 1},
    {"type": "baseline", "id": "lane_random", "team": 1},
]


def test_manifest() -> None:
    m = registry.get_manifest(GAME)
    assert m is not None, f"{GAME} 没被扫描到（看启动日志是否跳过）"
    assert (m.backend.players.min, m.backend.players.max) == (4, 4)
    assert m.backend.teams is not None
    assert (m.backend.teams.count, m.backend.teams.size) == (2, 2)
    assert [b.id for b in m.backend.builtins] == ["lane_random", "lane_pusher", "lane_captain"]
    assert [b.level for b in m.backend.builtins] == ["easy", "medium", "hard"]
    view = registry._game_view(m)
    assert view["teams"]["count"] == 2 and view["teams"]["size"] == 2
    assert view["frontend"]["board"] == "lane"
    print("  manifest: 4 座、2×2 teams 声明、board=lane 下发正常")


def test_match() -> None:
    r = agent_match.create_match(seats=SEATS, game_slug=GAME, seed=42,
                                 affect_ladder=False, owner_id=OWNER)
    assert r["teams"] == ["0", "0", "1", "1"], r["teams"]
    assert set(r["team_scores"]) == {"0", "1"}, r["team_scores"]
    assert r["winner_team"] in (None, "0", "1"), r["winner_team"]
    assert len(r["scores"]) == 4 and all(s >= 0 for s in r["scores"]), r["scores"]
    print(f"  match: {r['match_id']} tick={r['turns']} team_scores={r['team_scores']} "
          f"winner_team={r['winner_team']}")

    path = os.path.join(agent_match.MATCH_DIR, f"{r['match_id']}.json")
    with open(path, encoding="utf-8") as fh:
        replay = json.load(fh)
    assert replay["teams"] == ["0", "0", "1", "1"], replay.get("teams")
    assert [b["team"] for b in replay["bots"]] == ["0", "0", "1", "1"], replay["bots"]
    assert replay["results"]["team_scores"] == r["team_scores"]
    assert replay["results"]["winner_team"] == r["winner_team"]
    assert replay["turns"] and len(replay["turns"][0]["obs"]) == 4
    print(f"  replay: bots[].team / results.team_scores 都在，turns={len(replay['turns'])}")


def test_missing_team() -> None:
    bare = [{"type": "baseline", "id": "lane_pusher"} for _ in range(4)]
    try:
        agent_match.create_match(seats=bare, game_slug=GAME, affect_ladder=False, owner_id=OWNER)
    except ValueError as exc:
        assert "team" in str(exc), exc
        print(f"  guard: 不带 team 被拒：{exc}")
        return
    raise AssertionError("4 座组队局没带 team 竟然建局成功")


def test_wrong_teams() -> None:
    bad = [dict(s) for s in SEATS]
    bad[3]["team"] = 0
    try:
        agent_match.create_match(seats=bad, game_slug=GAME, affect_ladder=False, owner_id=OWNER)
    except ValueError as exc:
        assert "每队 2 人" in str(exc) or "队" in str(exc), exc
        print(f"  guard: 3:1 编成被拒：{exc}")
        return
    raise AssertionError("人数不均的编成竟然建局成功")


def test_challenge_blocked() -> None:
    try:
        challenge.challenge("lane_captain", game_slug=GAME)
    except ValueError as exc:
        assert "组队" in str(exc), exc
        print(f"  guard: 网页单人挑战被拒：{exc}")
        return
    raise AssertionError("组队游戏竟然允许网页单人挑战")


def test_live_seats() -> None:
    s = live_session.create_session(
        game_slug=GAME,
        seats=[
            {"name": "lane_captain", "team": 0},
            {"name": "lane_pusher", "team": 0},
            {"name": "lane_captain", "team": 1},
            {"name": "lane_pusher", "team": 1},
        ],
        owner_id=OWNER,
    )
    assert [seat["team"] for seat in s["seats"]] == [0, 0, 1, 1], s["seats"]
    print("  live: 观战席位带 team 落库正常")
    live_session.finish_session(s["session_id"])


def main() -> None:
    print("lane-clash 平台接入自检")
    test_manifest()
    test_match()
    test_missing_team()
    test_wrong_teams()
    test_challenge_blocked()
    test_live_seats()
    print("ALL GREEN")


if __name__ == "__main__":
    main()
