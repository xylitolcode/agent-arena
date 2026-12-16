"""T10-1/2 自检：会话时间窗、试玩配额、duel 豁免、409 映射。

`uv run python selftest_agent_budget.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import agent_budget, agent_bot, agent_match
from control_plane.services.agent_budget import BudgetExhausted

init_db()
client = TestClient(app)
# P4：register 取 token 挂默认头
TEST_HANDLE = "test-official"  # 自测统一账号，见根目录 GAME-DEV.md
_tok = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()["token"]
client.headers.update({"Authorization": f"Bearer {_tok}"})

OWNER = "selftest_budget"
A_SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"
B_SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][-1]}\n"


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    # 开会话：时间充裕，试玩预算 1
    s = agent_budget.start_session(OWNER, time_budget_s=3600, trial_budget=1)
    assert s["status"] == "active" and s["trials_left"] == 1, s

    # 时间未到可提交 bot
    a = agent_bot.submit_bot("grid-forage", "ba", A_SRC, owner_id=OWNER)
    assert a["build_status"] == "built"
    b = agent_bot.submit_bot("grid-forage", "bb", B_SRC, owner_id=OWNER)
    assert b["build_status"] == "built"

    # 第一次 vs baseline 试玩占配额成功
    m = agent_match.create_match(
        seat_a={"type": "bot", "id": a["bot_id"]},
        seat_b={"type": "baseline", "id": "tier1_rule"},
        owner_id=OWNER,
    )
    assert m["status"] == "finished"
    assert agent_budget.get_session(OWNER)["trials_used"] == 1

    # 第二次试玩超支 -> 409 级
    try:
        agent_match.create_match(
            seat_a={"type": "bot", "id": a["bot_id"]},
            seat_b={"type": "baseline", "id": "tier1_rule"},
            owner_id=OWNER,
        )
        raise AssertionError("试玩超支应抛 BudgetExhausted")
    except BudgetExhausted:
        pass

    # duel 不计试玩：配额用尽仍可跑 bot-vs-bot
    d = agent_match.duel(a["bot_id"], b["bot_id"], rounds=2, owner_id=OWNER)
    assert d["rounds"] == 2
    assert agent_budget.get_session(OWNER)["trials_used"] == 1, "duel 不应占试玩"

    # 时间到点：开 0 秒会话，提交被拒
    agent_budget.start_session(OWNER, time_budget_s=0, trial_budget=5)
    try:
        agent_bot.submit_bot("grid-forage", "late", A_SRC, owner_id=OWNER)
        raise AssertionError("超时应抛 BudgetExhausted")
    except BudgetExhausted:
        pass

    # HTTP 层：POST /session 201，GET /session 余量；无记录 legacy 开放
    r = client.post("/api/agent/session", json={"time_budget_s": 3600, "trial_budget": 2})
    assert r.status_code == 201, r.text
    assert r.json()["trials_left"] == 2
    assert client.get("/api/agent/session").status_code == 200
    assert client.post("/api/agent/session", json={"time_budget_s": -1}).status_code == 400

    # 恢复 local 为充裕开放，避免影响其它自检
    agent_budget.start_session("local", time_budget_s=9_999_999, trial_budget=999)

    print("OK: 时间窗到点拒绝，试玩超支 409，duel 豁免，session REST 余量正确")


if __name__ == "__main__":
    main()
