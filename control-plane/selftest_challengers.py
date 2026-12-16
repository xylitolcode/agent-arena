"""T13-1 自检：web 挑战者概览公开只读、计数/主用/脱敏、404（1.0 三级：软件→模型→bot）。

`uv run python selftest_challengers.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)

SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"

# 自测统一账号，见根目录 GAME-DEV.md「自测账号」
TEST_AGENT = "test-official"
MODEL_A = "model-a"
MODEL_B = "model-b"


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    # 同软件下两个模型身份，各提一个 bot，模型 A 设主用
    cx = client.post(
        "/api/agent/register", json={"agent": TEST_AGENT, "model": MODEL_A}
    ).json()
    db = client.post(
        "/api/agent/register", json={"agent": TEST_AGENT, "model": MODEL_B}
    ).json()
    hx = {"Authorization": f"Bearer {cx['token']}"}
    hd = {"Authorization": f"Bearer {db['token']}"}
    # 先开开发会话，使主用 bot 有可算的 dev_seconds（提速权重）
    client.post("/api/agent/session", json={"time_budget_s": 1800, "trial_budget": 5}, headers=hx)
    b1 = client.post("/api/agent/bots", json={"name": "c1", "source": SRC}, headers=hx).json()
    client.patch(f"/api/agent/bots/{b1['bot_id']}", json={"is_primary": True}, headers=hx)
    client.post("/api/agent/bots", json={"name": "d1", "source": SRC}, headers=hd)

    # 公开只读：不带 Bearer 也能列
    r = client.get("/api/challengers")
    assert r.status_code == 200, r.text
    apps = r.json()["items"]
    app = next(a for a in apps if a["agent"] == TEST_AGENT)
    models = {m["model"]: m for m in app["models"]}
    assert MODEL_A in models and MODEL_B in models
    cxv = models[MODEL_A]
    assert cxv["bot_total"] >= 1 and cxv["primary_bot_name"] == "c1"
    assert "source" not in cxv and "build_log" not in cxv
    # 提速权重：开了会话，dev_seconds 可算、短用时 bonus>0、combined=rating+bonus
    assert cxv["dev_seconds"] is not None and cxv["dev_seconds"] >= 0, cxv
    assert cxv["speed_bonus"] > 0, cxv
    assert cxv["combined"] == round((cxv["rating"] or 0.0) + cxv["speed_bonus"], 1)

    # 详情：bots 脱敏，含版本/状态/rating 缺省 null
    d = client.get(f"/api/challengers/{TEST_AGENT}/{MODEL_A}")
    assert d.status_code == 200, d.text
    body = d.json()
    assert body["primary_bot_id"] == b1["bot_id"]
    bot = next(b for b in body["bots"] if b["bot_id"] == b1["bot_id"])
    for key in ("source", "build_log", "artifact"):
        assert key not in bot, key
    assert bot["version"] == 1 and bot["lifecycle_status"] == "active"
    assert bot["rating"] is None  # 未参战 ELO

    # 不存在 404
    assert client.get("/api/challengers/nobody_here/model-x").status_code == 404

    print("challengers:", [a["agent"] for a in apps])
    print("OK: 概览公开只读，计数/主用，bots 脱敏，rating 缺省 null，404")


if __name__ == "__main__":
    main()
