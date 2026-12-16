"""T7-3 自检：bot vs 基线开战，轮询终局，replay/ladder 可取，错误码正确。

`uv run python selftest_agent_match.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)
# P4：register 取 token 后挂默认头，全部受保护调用自动带
TEST_HANDLE = "test-official"  # 自测统一账号，见根目录 GAME-DEV.md
_tok = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()["token"]
client.headers.update({"Authorization": f"Bearer {_tok}"})

GREEDY = (
    "def handler(obs, rng=None):\n"
    "    legal = obs['legal_actions']\n"
    "    return {'action': legal[0]}\n"
)


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    # 提交一个 built bot
    rb = client.post("/api/agent/bots", json={"name": "greedy", "source": GREEDY})
    assert rb.status_code == 201, rb.text
    bid = rb.json()["bot_id"]
    assert rb.json()["build_status"] == "built"

    # 提交一个 failed bot（用于 409）；new 独立新建，别被 greedy 接管拦截
    rf = client.post("/api/agent/bots", json={"name": "broken", "source": "print(1)", "new": True})
    fbid = rf.json()["bot_id"]

    # bot vs 基线开战
    r = client.post("/api/agent/matches", json={
        "seat_a": {"type": "bot", "id": bid},
        "seat_b": {"type": "baseline", "id": "tier1_rule"},
        "affect_ladder": False,
    })
    assert r.status_code == 201, r.text
    m = r.json()
    mid = m["match_id"]
    assert m["status"] == "finished"
    assert "scores" in m and "outcomes" in m and m["turns"] >= 1

    # 开了会话的对局要回预算快照：remaining_s / trials_left
    b = client.post("/api/agent/session", json={"time_budget_s": 1800, "trial_budget": 10}).json()
    assert b["remaining_s"] > 1700
    r2 = client.post("/api/agent/matches", json={
        "seat_a": {"type": "bot", "id": bid},
        "seat_b": {"type": "baseline", "id": "tier1_rule"},
    })
    assert r2.status_code == 201, r2.text
    bud = r2.json()["budget"]
    assert 1700 < bud["remaining_s"] <= 1800 and bud["trials_left"] >= 0
    assert bud["expired"] is False

    # 轮询详情
    g = client.get(f"/api/agent/matches/{mid}")
    assert g.status_code == 200 and g.json()["match_id"] == mid

    # replay 本体
    rp = client.get(f"/api/agent/matches/{mid}/replay")
    assert rp.status_code == 200, rp.text
    assert "turns" in rp.json() and "results" in rp.json()

    # ladder
    ld = client.get("/api/agent/ladder")
    assert ld.status_code == 200 and "entries" in ld.json()

    # 未构建 bot 开战 409
    bad = client.post("/api/agent/matches", json={
        "seat_a": {"type": "bot", "id": fbid},
        "seat_b": {"type": "baseline", "id": "tier1_rule"},
    })
    assert bad.status_code == 409, bad.status_code

    # 不存在 bot 404，非法类型 400，不存在 match 404
    assert client.post("/api/agent/matches", json={
        "seat_a": {"type": "bot", "id": "b_nope1234"},
        "seat_b": {"type": "baseline", "id": "tier1_rule"},
    }).status_code == 404
    assert client.post("/api/agent/matches", json={
        "seat_a": {"type": "magic", "id": "x"},
        "seat_b": {"type": "baseline", "id": "tier1_rule"},
    }).status_code == 400
    assert client.get("/api/agent/matches/m nope000000".replace(" ", "")).status_code == 404

    print("match:", mid, "scores:", m["scores"], "outcomes:", m["outcomes"], "turns:", m["turns"])
    print("OK: bot vs 基线开战终局，replay/ladder 可取，409/404/400 正确")


if __name__ == "__main__":
    main()
