"""T7-2 自检：capabilities 自描述，POST/GET bots，404。

`uv run python selftest_agent_api.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)

GOOD = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"


def main() -> None:
    cap = client.get("/api/agent/capabilities")
    assert cap.status_code == 200, cap.text
    games = cap.json()["games"]
    assert games and games[0]["slug"] == "grid-forage"
    assert "actions" in games[0] and "observation_schema" in games[0]
    assert "action_schema" in games[0] and "baseline_opponents" in games[0]

    r = client.post("/api/agent/bots", json={
        "game_slug": "grid-forage", "name": "greedy", "source": GOOD,
    })
    assert r.status_code == 201, r.text
    bid = r.json()["bot_id"]
    assert r.json()["build_status"] == "built"

    lst = client.get("/api/agent/bots")
    assert lst.status_code == 200
    assert any(b["bot_id"] == bid for b in lst.json()["items"])

    det = client.get(f"/api/agent/bots/{bid}")
    assert det.status_code == 200 and det.json()["name"] == "greedy"

    # 失败构建落 failed
    fb = client.post("/api/agent/bots", json={"name": "x", "source": "print(1)"})
    assert fb.json()["build_status"] == "failed"

    # 未知游戏 400，不存在 404
    assert client.post("/api/agent/bots", json={"name": "x", "source": GOOD, "game_slug": "no"}).status_code == 400
    assert client.get("/api/agent/bots/nope0000").status_code == 404

    print("bot:", bid, "actions:", games[0]["actions"]["values"])
    print("OK: capabilities 自描述，bots 提交/列表/详情，400/404")


if __name__ == "__main__":
    main()
