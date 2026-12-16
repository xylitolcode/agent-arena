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
# P4：register 取 token 挂默认头
TEST_HANDLE = "test-official"  # 自测统一账号，见根目录 GAME-DEV.md
_tok = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()["token"]
client.headers.update({"Authorization": f"Bearer {_tok}"})

A_SRC = (
    "def handler(obs, rng=None):\n"
    "    return {'action': obs['legal_actions'][0]}\n"
)
B_SRC = (
    "def handler(obs, rng=None):\n"
    "    return {'action': obs['legal_actions'][-1]}\n"
)
BAD_SRC = "def not_a_handler(): pass\n"
OWNER = "test-official"


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    # owner 统一挂在 test-official 名下，退出时由 selftest_clean 连榜单一并收走
    a = agent_bot.submit_bot("grid-forage", "duel_a", A_SRC, owner_id=OWNER, new=True)
    b = agent_bot.submit_bot("grid-forage", "duel_b", B_SRC, owner_id=OWNER, new=True)
    assert a["build_status"] == "built", a
    assert b["build_status"] == "built", b

    # 先各打 3 局基线把定级赛打完：新 bot 上来就 bot-vs-bot 会被定级护栏拦掉，
    # 这一步以前靠库里旧战绩混过去，账号固定后就成了必跑步骤。
    from control_plane.plugins import registry
    base = next(x.id for x in registry.get_manifest("grid-forage").backend.builtins
                if x.is_default)
    for bot_id in (a["bot_id"], b["bot_id"]):
        for _ in range(3):
            agent_match.create_match(
                seat_a={"type": "bot", "id": bot_id},
                seat_b={"type": "baseline", "id": base},
                game_slug="grid-forage", affect_ladder=True, owner_id=OWNER,
            )

    # 多局决斗，先手互换
    d = agent_match.duel(a["bot_id"], b["bot_id"], rounds=4, seed=42,
                         affect_ladder=True, owner_id=OWNER)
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

    # affect_ladder 写入，榜单出现两 bot（榜里照片展示名，按 bot_id 比对）
    entries = {e.get("bot_id") or e["bot_name"] for e in leaderboard()}
    assert a["bot_id"] in entries and b["bot_id"] in entries, entries

    # 错误：未构建 -> LookupError(409)，不存在 -> LookupError(404)，非法 rounds -> ValueError
    bad = agent_bot.submit_bot("grid-forage", "duel_bad", BAD_SRC, owner_id=OWNER, new=True)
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

    # HTTP 层：用 token owner 自提两个 bot，POST /duel 201 聚合，错误码 409/404/400
    ha = client.post("/api/agent/bots", json={"name": "h_a", "source": A_SRC, "new": True}).json()["bot_id"]
    hb = client.post("/api/agent/bots", json={"name": "h_b", "source": B_SRC, "new": True}).json()["bot_id"]
    hf = client.post("/api/agent/bots", json={"name": "h_f", "source": BAD_SRC, "new": True}).json()["bot_id"]
    r = client.post("/api/agent/duel", json={
        "bot_a": ha, "bot_b": hb, "rounds": 2,
        "seed": 7, "affect_ladder": False,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["rounds"] == 2 and len(body["games"]) == 2
    assert body["wins"] + body["draws"] + body["losses"] == 2

    assert client.post("/api/agent/duel", json={
        "bot_a": hf, "bot_b": hb,
    }).status_code == 409
    assert client.post("/api/agent/duel", json={
        "bot_a": "b_nope", "bot_b": hb,
    }).status_code == 404
    assert client.post("/api/agent/duel", json={
        "bot_a": ha, "bot_b": hb, "rounds": 0,
    }).status_code == 400

    print(f"duel {a['bot_id']} vs {b['bot_id']} -> {d['wins']}W/{d['draws']}D/{d['losses']}L")
    print("OK: 两 bot 多局决斗，先手互换聚合，affect_ladder 写 ELO，错误码正确")


if __name__ == "__main__":
    main()
