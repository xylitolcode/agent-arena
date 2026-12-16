"""多 bot 通用契约自检：一只 owner 多只 bot、批量提交、N 队 duel、fill 补座。

跑法：control-plane/.venv/Scripts/python.exe selftest_multi_bot.py

覆盖：
1. POST /bots/batch 一次建多只，同一 owner 同游戏合法
2. 批量里任何静态错误整批拒，一只不建
3. 单只 POST /bots 老行为不变
4. 同一 owner 两只 bot 同场（2v2 一座一只）能跑完，回放/队伍字段完整
5. 只给两只 bot + fill：自动补座并均衡编队
6. /duel/teams：teams 二维数组（2 队通用写法）+ 旧 team_a/team_b 兼容
7. 队数/重复 bot 护栏
8. capabilities 下发多 bot 契约
"""
from __future__ import annotations

import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
import selftest_fixture  # noqa: E402  自检夹具（4 座组队）

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

selftest_clean.auto()

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


SRC_ADVANCE = (
    "def handler(obs, rng=None):\n"
    "    return {'action': 'ADVANCE'}\n"
)
SRC_ATTACK = (
    "def handler(obs, rng=None):\n"
    "    return {'action': 'ATTACK'}\n"
)


def main() -> int:
    selftest_fixture.use()
    init_db()
    client = TestClient(app)
    tok = client.post("/api/agent/register", json={"agent": "test-official", "model": "default"}).json()["token"]
    client.headers.update({"Authorization": f"Bearer {tok}"})

    print("[1] 批量提交 4 只 mini-team bot（同一 owner 同一游戏）")
    r = client.post("/api/agent/bots/batch", json={
        "game_slug": "mini-team",
        "bots": [
            {"name": "mb_lane_a1", "source": SRC_ADVANCE},
            {"name": "mb_lane_a2", "source": SRC_ATTACK},
            {"name": "mb_lane_b1", "source": SRC_ADVANCE},
            {"name": "mb_lane_b2", "source": SRC_ATTACK},
        ],
    })
    check("批量提交 201", r.status_code == 201, str(r.status_code))
    batch = r.json() if r.status_code == 201 else {}
    ids = [b["bot_id"] for b in batch.get("items", [])]
    check("建了 4 只", batch.get("count") == 4 and len(ids) == 4, str(batch.get("count")))
    check("4 只 id 互不相同", len(set(ids)) == 4, str(ids))
    check("全部 built", all(b["build_status"] == "built" for b in batch.get("items", [])),
          str([b["build_status"] for b in batch.get("items", [])]))
    owners = {b["owner_id"] for b in batch.get("items", [])}
    check("都挂同一 owner", len(owners) == 1, str(owners))
    listed = client.get("/api/agent/bots?game_slug=mini-team").json()["items"]
    check("列表里 4 只都在", set(ids) <= {b["bot_id"] for b in listed}, str(len(listed)))

    print("[2] 批量静态错误整批拒")
    before = len(client.get("/api/agent/bots?game_slug=mini-team").json()["items"])
    r = client.post("/api/agent/bots/batch", json={
        "game_slug": "mini-team",
        "bots": [{"name": "mb_bad_1", "source": SRC_ADVANCE},
                 {"name": "mb_bad_2", "source": SRC_ADVANCE, "game_slug": "no-such-game"}],
    })
    check("未知游戏 400", r.status_code == 400, str(r.status_code))
    after = len(client.get("/api/agent/bots?game_slug=mini-team").json()["items"])
    check("整批一只都没建", before == after, f"{before}->{after}")
    r = client.post("/api/agent/bots/batch", json={
        "game_slug": "mini-team",
        "bots": [{"name": "mb_bad_3", "source": "   "}],
    })
    check("空源码 400", r.status_code == 400, str(r.status_code))
    r = client.post("/api/agent/bots/batch", json={"game_slug": "mini-team", "bots": []})
    check("空数组 400", r.status_code == 400, str(r.status_code))

    print("[3] 单只提交老接口不变")
    r = client.post("/api/agent/bots", json={
        "game_slug": "mini-team", "name": "mb_single", "source": SRC_ADVANCE,
    })
    check("单只 201 且返回单只", r.status_code == 201 and "bot_id" in r.json(), str(r.status_code))
    single_id = r.json().get("bot_id") if r.status_code == 201 else ""

    print("[4] 同一 owner 两只 bot 同场（2v2）")
    r = client.post("/api/agent/matches", json={
        "game_slug": "mini-team",
        "seats": [
            {"type": "bot", "id": ids[0], "team": 0},
            {"type": "bot", "id": ids[1], "team": 0},
            {"type": "baseline", "id": "mini_attack", "team": 1},
            {"type": "baseline", "id": "mini_advance", "team": 1},
        ],
        "seed": 4242,
        "affect_ladder": False,
    })
    check("对局 201", r.status_code == 201, str(r.status_code) + str(r.json())[:200])
    m = r.json() if r.status_code == 201 else {}
    check("4 座", len(m.get("seats") or []) == 4, str(len(m.get("seats") or [])))
    check("队伍 0,0,1,1", m.get("teams") == ["0", "0", "1", "1"], str(m.get("teams")))
    check("两只自己的 bot 各自占了座",
          [s.get("id") for s in (m.get("seats") or [])[:2]] == [ids[0], ids[1]],
          str([s.get("id") for s in (m.get("seats") or [])[:2]]))
    check("队总分两键", set((m.get("team_scores") or {}).keys()) <= {"0", "1"},
          str(m.get("team_scores")))
    check("有胜队或平局", m.get("winner_team") in {"0", "1", None}, str(m.get("winner_team")))
    one = client.get(f"/api/agent/matches/{m.get('match_id')}").json()
    check("单局可读回", one.get("match_id") == m.get("match_id"))

    print("[5] 两只 bot + fill：自动补座并按队均衡编队")
    r = client.post("/api/agent/matches", json={
        "game_slug": "mini-team",
        "seats": [{"type": "bot", "id": ids[0], "team": 0},
                  {"type": "bot", "id": ids[1], "team": 0}],
        "fill": "mini_advance",
        "seed": 99,
        "affect_ladder": False,
    })
    check("fill 补齐到 4 座 201", r.status_code == 201, str(r.status_code) + str(r.json())[:200])
    f = r.json() if r.status_code == 201 else {}
    check("补了 2 座", len(f.get("seats") or []) == 4, str(len(f.get("seats") or [])))
    check("补座进了第 1 队", (f.get("teams") or []) == ["0", "0", "1", "1"], str(f.get("teams")))
    check("补的是基线", all(s.get("type") == "baseline" for s in (f.get("seats") or [])[2:]))

    print("[6] /duel/teams 通用 teams 写法")
    r = client.post("/api/agent/duel/teams", json={
        "game_slug": "mini-team",
        "teams": [[ids[0], ids[1]], [ids[2], ids[3]]],
        "rounds": 2,
        "seed": 7,
        "affect_ladder": False,
    })
    check("teams 写法 201", r.status_code == 201, str(r.status_code) + str(r.json())[:200])
    d = r.json() if r.status_code == 201 else {}
    check("打了 2 局", len(d.get("games") or []) == 2, str(len(d.get("games") or [])))
    st = d.get("standings") or []
    check("standings 2 队", [x["team"] for x in st] == [x["team"] for x in sorted(st, key=lambda s: -(s["wins"] * 1000 + s["score"]))] and len(st) == 2,
          str(st))
    check("胜负局数配平", sum(x["wins"] + x["draws"] + x["losses"] for x in st) == 2 * 2,
          str([(x["wins"], x["draws"], x["losses"]) for x in st]))
    check("两队 w/d/l 兼容字段在", all(k in d for k in ("wins", "draws", "losses", "team_a", "team_b")),
          str(list(d)[:12]))

    r = client.post("/api/agent/duel/teams", json={
        "game_slug": "mini-team",
        "team_a": [ids[0], ids[1]], "team_b": [ids[2], ids[3]],
        "rounds": 1, "seed": 8, "affect_ladder": False,
    })
    check("旧 team_a/team_b 写法仍可用", r.status_code == 201, str(r.status_code) + str(r.json())[:150])

    r = client.post("/api/agent/duel/teams", json={
        "game_slug": "mini-team", "teams": [[ids[0]], [ids[1]]],
        "rounds": 1, "seed": 11, "affect_ladder": False,
    })
    pad = r.json() if r.status_code == 201 else {}
    check("每队少人自动补基线", r.status_code == 201 and len(pad.get("fill") or []) == 2,
          f"{r.status_code} fill={pad.get('fill')}")
    check("补完是 4 座", len(pad.get("seats") or pad.get("games", [{}])[0].get("seats") or []) == 4,
          str(len((pad.get("games") or [{}])[0].get("seats") or [])))

    print("[7] 护栏：队数不符 / 同一只 bot 重复 / 人数不均")
    r = client.post("/api/agent/duel/teams", json={
        "game_slug": "mini-team", "teams": [[ids[0]], [ids[1]], [ids[2]]],
    })
    check("3 队打 2 队局 400", r.status_code == 400, str(r.status_code))
    r = client.post("/api/agent/duel/teams", json={
        "game_slug": "mini-team", "teams": [[ids[0], ids[1]], [ids[1], ids[2]]],
    })
    check("重复 bot 400", r.status_code == 400, str(r.status_code))
    r = client.post("/api/agent/duel/teams", json={
        "game_slug": "mini-team", "teams": [[ids[0]], [ids[1], ids[2]]],
    })
    check("人数不均 400", r.status_code == 400, str(r.status_code))

    print("[8] capabilities 契约")
    caps = client.get("/api/agent/capabilities").json()
    check("顶层 bots 契约", (caps.get("bots") or {}).get("batch_submit_url") == "/api/agent/bots/batch",
          str(caps.get("bots")))
    check("顶层 matches 契约", "duel_teams" in (caps.get("matches") or {}), str(list(caps.get("matches") or {})))
    lane = next((g for g in caps["games"] if g["slug"] == "mini-team"), {})
    check("游戏里下发 teams 声明", (lane.get("teams") or {}).get("count") == 2 and
          (lane.get("teams") or {}).get("size") == 2, str(lane.get("teams")))

    print()
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
