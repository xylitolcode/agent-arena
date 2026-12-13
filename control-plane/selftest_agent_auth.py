"""T11-1/2 自检：register 颁发、Bearer 401、owner 隔离、频控 429。

`uv run python selftest_agent_auth.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import auth

init_db()
client = TestClient(app)

SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"


def hdr(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def main() -> None:
    # register 颁发明文 token，豁免鉴权
    r = client.post("/api/agent/register", json={"handle": "alice"})
    assert r.status_code == 201, r.text
    alice = r.json()
    assert alice["token"].startswith("agt_") and alice["owner_id"]
    assert alice["created"] is True
    tok_a = alice["token"]

    # 注册即登录：同名再注册 -> 同一 owner、换发新 token、created=false
    again = client.post("/api/agent/register", json={"handle": "alice"}).json()
    assert again["owner_id"] == alice["owner_id"] and again["created"] is False
    assert again["token"] != alice["token"]
    assert auth.verify(again["token"]) == alice["owner_id"]

    # handle 必填且要合法：空 / 纯空白 / 非法字符 -> 400
    assert client.post("/api/agent/register", json={}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "  "}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "bad name!"}).status_code == 400

    bob = client.post("/api/agent/register", json={"handle": "bob"}).json()
    tok_b = bob["token"]

    # 无 token / 错 token -> 401
    assert client.get("/api/agent/bots").status_code == 401
    assert client.get("/api/agent/bots", headers=hdr("agt_bogus")).status_code == 401

    # capabilities 公开
    assert client.get("/api/agent/capabilities").status_code == 200

    # 带 token 提交 bot 201
    r = client.post("/api/agent/bots", json={
        "name": "a_bot", "source": SRC,
    }, headers=hdr(tok_a))
    assert r.status_code == 201, r.text
    bid = r.json()["bot_id"]

    # owner 隔离：alice 列表可见，bob 看不到 -> 404
    lst = client.get("/api/agent/bots", headers=hdr(tok_a)).json()
    assert any(b["bot_id"] == bid for b in lst["items"])
    assert client.get(f"/api/agent/bots/{bid}", headers=hdr(tok_b)).status_code == 404
    # bob 自己列表为空
    assert client.get("/api/agent/bots", headers=hdr(tok_b)).json()["items"] == []

    # 频控：临时压低上限，连发超限 -> 429（用全新 token 避开前面累计）
    carol = client.post("/api/agent/register", json={"handle": "carol"}).json()
    tok_c = carol["token"]
    auth._LIMIT = 2
    try:
        for _ in range(2):
            assert client.get("/api/agent/session", headers=hdr(tok_c)).status_code == 200
        assert client.get("/api/agent/session", headers=hdr(tok_c)).status_code == 429
    finally:
        auth._LIMIT = 60

    print("alice:", alice["owner_id"], "bob:", bob["owner_id"])
    print("OK: register 颁发，401 鉴权，owner 隔离，频控 429")


if __name__ == "__main__":
    main()
