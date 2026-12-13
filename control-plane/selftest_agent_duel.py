"""T9-1/2 自检：两 built bot 多局决斗、先手互换聚合、写 ELO、错误码。

`uv run python selftest_agent_duel.py`（在 control-plane/ 下）
"""
from control_plane.models.db import init_db
from control_plane.services import agent_bot, agent_match
from control_plane.services.ladder import leaderboard
from fastapi.testclient import TestClient
from control_plane.main import app

init_db()
client = TestClient(app)

A_SRC = (
    "def handler(obs, rng=None):\n"
    "    return {'action': obs['legal_actions'][0]}\n"
)
B_SRC = (
    "def handler(obs, rng=None):\n"
    "    return {'action': obs['legal_actions'][-1]}\n"
)
BAD_SRC = "def not_a_handler(): pass\n"


def main() -> None:
    a = agent_bot.submit_bot("grid-forage", "duel_a", A_SRC)
    b = agent_bot.submit_bot("grid-forage", "duel_b", B_SRC)
    assert a["build_status"] == "built", a
    assert b["build_status"] == "built", b

    # 多局决斗，先手互换
    d = agent_match.duel(a["bot_id"], b["bot_id"], rounds=4, seed=42,
                         affect_ladder=True)
    assert d["rounds"] == 4 and len(d["games"]) == 4
    assert d["wins"] + d["draws"] + d["losses"] == 4, d
    # 奇数局（索引 1、3）互换先手，first=bot_b
    firsts = [g["first"] for g in d["games"]]
    assert firsts[1] == "bot_b" and firsts[3] == "bot_b", firsts
    assert firsts[0] == "bot_a" and firsts[2] == "bot_a", firsts
    # 各局 winner 归一到 bot_a 视角
    for g in d["games"]:
        assert g["winner"] in ("a", "b", "draw")
        assert len(g["scores"]) == 2

    # affect_ladder 写入，榜单出现两 bot
    entries = {e["bot_name"] for e in leaderboard()}
    assert a["bot_id"] in entries and b["bot_id"] in entries, entries

    # 错误：未构建 -> LookupError(409)，不存在 -> LookupError(404)，非法 rounds -> ValueError
    bad = agent_bot.submit_bot("grid-forage", "duel_bad", BAD_SRC)
    try:
        agent_match.duel(bad["bot_id"], b["bot_id"], rounds=2)
        raise AssertionError("未构建应抛 LookupError")
    except LookupError:
        pass
    try:
        agent_match.duel("b_nonexistent", b["bot_id"], rounds=2)
        raise AssertionError("不存在应抛 LookupError")
    except LookupError:
        pass
    try:
        agent_match.duel(a["bot_id"], b["bot_id"], rounds=0)
        raise AssertionError("rounds=0 应抛 ValueError")
    except ValueError:
        pass

    # HTTP 层：POST /duel 201 聚合，错误码 409/404/400
    r = client.post("/api/agent/duel", json={
        "bot_a": a["bot_id"], "bot_b": b["bot_id"], "rounds": 2,
        "seed": 7, "affect_ladder": False,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["rounds"] == 2 and len(body["games"]) == 2
    assert body["wins"] + body["draws"] + body["losses"] == 2

    assert client.post("/api/agent/duel", json={
        "bot_a": bad["bot_id"], "bot_b": b["bot_id"],
    }).status_code == 409
    assert client.post("/api/agent/duel", json={
        "bot_a": "b_nope", "bot_b": b["bot_id"],
    }).status_code == 404
    assert client.post("/api/agent/duel", json={
        "bot_a": a["bot_id"], "bot_b": b["bot_id"], "rounds": 0,
    }).status_code == 400

    print(f"duel {a['bot_id']} vs {b['bot_id']} -> {d['wins']}W/{d['draws']}D/{d['losses']}L")
    print("OK: 两 bot 多局决斗，先手互换聚合，affect_ladder 写 ELO，错误码正确")


if __name__ == "__main__":
    main()
