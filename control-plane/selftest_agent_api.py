"""T7-2 自检：capabilities 自描述，POST/GET bots，404。

`uv run python selftest_agent_api.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)

GOOD = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"

# P4：先 register 取 Bearer token，受保护端点统一带
# 自测统一账号，见根目录 GAME-DEV.md「自测账号」
TEST_HANDLE = "test-official"
_tok = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()["token"]
H = {"Authorization": f"Bearer {_tok}"}


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    cap = client.get("/api/agent/capabilities")
    assert cap.status_code == 200, cap.text
    games = cap.json()["games"]
    gf = next((g for g in games if g["slug"] == "grid-forage"), None)
    assert gf is not None, "capabilities 缺少 grid-forage"
    assert "actions" in gf and "observation_schema" in gf
    assert "action_schema" in gf and "baseline_opponents" in gf

    r = client.post("/api/agent/bots", json={
        "game_slug": "grid-forage", "name": "greedy", "source": GOOD,
    }, headers=H)
    assert r.status_code == 201, r.text
    bid = r.json()["bot_id"]
    assert r.json()["build_status"] == "built"

    lst = client.get("/api/agent/bots", headers=H)
    assert lst.status_code == 200
    assert any(b["bot_id"] == bid for b in lst.json()["items"])

    det = client.get(f"/api/agent/bots/{bid}", headers=H)
    assert det.status_code == 200 and det.json()["name"] == "greedy"

    # 失败构建落 failed（new=true 走新建，才拿到 build_status；
    # 不带 new 会接管已有 bot，构建失败时直接 400 且不动线上那只）
    fb = client.post("/api/agent/bots", json={"name": "x", "source": "print(1)", "new": True}, headers=H)
    assert fb.json()["build_status"] == "failed"
    takeover = client.post("/api/agent/bots", json={"name": "greedy", "source": "print(1)"}, headers=H)
    assert takeover.status_code == 400 and "未替换" in takeover.json()["detail"], takeover.text

    # 未知游戏 400，不存在 404
    assert client.post("/api/agent/bots", json={"name": "x", "source": GOOD, "game_slug": "no"}, headers=H).status_code == 400
    assert client.get("/api/agent/bots/nope0000", headers=H).status_code == 404

    print("bot:", bid, "actions:", gf["actions"]["values"])
    print("OK: capabilities 自描述，bots 提交/列表/详情，400/404")


if __name__ == "__main__":
    main()
