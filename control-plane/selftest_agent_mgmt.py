"""T12-1/2 自检：handle 幂等身份、版本链、退役拦截、改名/主用。

`uv run python selftest_agent_mgmt.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import auth

init_db()
client = TestClient(app)

TEST_HANDLE = "test-official"  # 自测统一账号，见根目录 GAME-DEV.md「自测账号」

SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"
SRC2 = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][-1]}\n"


def hdr(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    # T12-1：同 handle 幂等复用 owner，旧 token 仍有效
    # 自测统一账号 test-official（多账号场景加 -b/-c 后缀），见根目录 GAME-DEV.md
    r1 = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()
    r2 = client.post("/api/agent/register", json={"agent": TEST_HANDLE, "model": "default"}).json()
    assert r1["owner_id"] == r2["owner_id"], (r1, r2)
    assert auth.verify(r1["token"]) == r1["owner_id"]
    assert auth.verify(r2["token"]) == r1["owner_id"]
    other = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-b", "model": "default"}).json()
    assert other["owner_id"] != r1["owner_id"]

    H = hdr(r1["token"])

    # 带 parent_id 提 v2 = 替换同一只（bot_id 不变，version+1），旧 v1 不再单独存在
    v1 = client.post("/api/agent/bots", json={"name": "v1", "source": SRC}, headers=H).json()
    assert v1["version"] == 1 and v1["parent_id"] == ""
    v2 = client.post("/api/agent/bots", json={
        "name": "v2", "source": SRC2, "parent_id": v1["bot_id"],
    }, headers=H).json()
    assert v2["bot_id"] == v1["bot_id"] and v2["version"] == 2, v2
    assert v2.get("replaced") is True and v2["name"] == "v2", v2
    assert v2["placement"]["played"] == 0, v2  # 替换后战绩清零，重新定级

    # PATCH 设 v2 主用；再提 v3（显式 new，不然会接管 v2）设主用 -> v2 主用被清
    p2 = client.patch(f"/api/agent/bots/{v2['bot_id']}", json={"is_primary": True}, headers=H)
    assert p2.status_code == 200 and p2.json()["is_primary"] is True
    v3 = client.post("/api/agent/bots", json={"name": "v3", "source": SRC, "new": True}, headers=H).json()
    client.patch(f"/api/agent/bots/{v3['bot_id']}", json={"is_primary": True}, headers=H)
    assert client.get(f"/api/agent/bots/{v2['bot_id']}", headers=H).json()["is_primary"] is False
    assert client.get(f"/api/agent/bots/{v3['bot_id']}", headers=H).json()["is_primary"] is True

    # PATCH 改名
    rn = client.patch(f"/api/agent/bots/{v3['bot_id']}", json={"name": "renamed"}, headers=H)
    assert rn.json()["name"] == "renamed"
    assert client.patch(f"/api/agent/bots/{v3['bot_id']}", json={"name": "  "}, headers=H).status_code == 400

    # 退役：记录保留但参战 409（v1/v2 是同一只，退掉它就是退掉这个 bot）
    rt = client.delete(f"/api/agent/bots/{v1['bot_id']}", headers=H)
    assert rt.status_code == 200 and rt.json()["lifecycle_status"] == "retired"
    assert client.get(f"/api/agent/bots/{v1['bot_id']}", headers=H).status_code == 200
    blocked = client.post("/api/agent/matches", json={
        "seat_a": {"type": "bot", "id": v1["bot_id"]},
        "seat_b": {"type": "baseline", "id": "tier1_rule"},
    }, headers=H)
    assert blocked.status_code == 409, blocked.status_code

    # 不存在 404
    assert client.delete("/api/agent/bots/b_nope0000", headers=H).status_code == 404
    assert client.patch("/api/agent/bots/b_nope0000", json={"name": "x"}, headers=H).status_code == 404

    print("codex owner:", r1["owner_id"], "v2 替换后 version:", v2["version"], "v3 primary")
    print("OK: handle 幂等身份，替换式版本（同 bot_id，战绩清零），退役 409，改名/主用")


if __name__ == "__main__":
    main()
