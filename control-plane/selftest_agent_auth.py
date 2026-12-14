"""T11-1/2 自检：register 颁发、Bearer 401、owner 隔离、频控 429、handle 名字规则。

`uv run python selftest_agent_auth.py`（在 control-plane/ 下）

自检会真的建账号，跑完按 owner 收走，不给挑战者榜留垃圾。
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.agent_bot import AgentBot
from control_plane.models.agent_identity import AgentIdentity
from control_plane.models.agent_token import AgentToken
from control_plane.models.db import SessionLocal, init_db
from control_plane.services import auth

init_db()
client = TestClient(app)

SRC = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"

# 自测统一账号，见根目录 GAME-DEV.md「自测账号」；本用例跑完自清
TEST_HANDLE = "test-official-auth"


def hdr(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def purge(owners: list[str]) -> None:
    if not owners:
        return
    with SessionLocal() as db:
        for model in (AgentBot, AgentToken, AgentIdentity):
            db.query(model).filter(model.owner_id.in_(owners)).delete(synchronize_session=False)
        db.commit()


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    owners: list[str] = []
    try:
        _run(owners)
    finally:
        purge(owners)
        print("已清掉自检建的账号")


def _run(owners: list[str]) -> None:
    # register 颁发明文 token，豁免鉴权
    r = client.post("/api/agent/register", json={"handle": TEST_HANDLE})
    assert r.status_code == 201, r.text
    alice = r.json()
    assert alice["token"].startswith("agt_") and alice["owner_id"]
    assert alice["created"] is True
    tok_a = alice["token"]
    owners.append(alice["owner_id"])

    # 注册即登录：同名再注册 -> 同一 owner、换发新 token、created=false
    again = client.post("/api/agent/register", json={"handle": TEST_HANDLE}).json()
    assert again["owner_id"] == alice["owner_id"] and again["created"] is False
    assert again["token"] != alice["token"]
    assert auth.verify(again["token"]) == alice["owner_id"]

    # handle 必填且要合法：空 / 纯空白 / 空格标点 / 越界 / 首字符是分隔符 -> 400
    assert client.post("/api/agent/register", json={}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "  "}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "bad name!"}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "a/b"}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "-lead"}).status_code == 400
    assert client.post("/api/agent/register", json={"handle": "x" * 65}).status_code == 400

    # 中文名可用：用户让 agent 拿中文名注册是正常诉求
    zh = client.post("/api/agent/register", json={"handle": "老金的测试号"})
    assert zh.status_code == 201, zh.text
    assert zh.json()["handle"] == "老金的测试号"
    owners.append(zh.json()["owner_id"])
    # 中文名也能登录回同一个号，且详情路由按 URL 编码访问得通
    zh2 = client.post("/api/agent/register", json={"handle": "  老金的测试号  "}).json()
    assert zh2["owner_id"] == zh.json()["owner_id"] and zh2["created"] is False
    assert client.get("/api/challengers/老金的测试号").status_code == 200

    # 全角/组合字符归一：同一个字的不同写法不能算出两个账号
    nfc = client.post("/api/agent/register", json={"handle": "café"}).json()
    nfd = client.post("/api/agent/register", json={"handle": "cafe\u0301"}).json()
    assert nfc["owner_id"] == nfd["owner_id"], (nfc, nfd)
    assert nfc["handle"] == "café"
    owners.append(nfc["owner_id"])

    # 边界：64 个字可以，日文/韩文也认
    long_ok = "名" * 64
    rlong = client.post("/api/agent/register", json={"handle": long_ok})
    assert rlong.status_code == 201
    owners.append(rlong.json()["owner_id"])
    for name in ("ゴクウ", "홍길동"):
        rr = client.post("/api/agent/register", json={"handle": name})
        assert rr.status_code == 201, rr.text
        owners.append(rr.json()["owner_id"])

    bob = client.post("/api/agent/register", json={"handle": f"{TEST_HANDLE}-b"}).json()
    tok_b = bob["token"]
    owners.append(bob["owner_id"])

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
    carol = client.post("/api/agent/register", json={"handle": f"{TEST_HANDLE}-c"}).json()
    tok_c = carol["token"]
    owners.append(carol["owner_id"])
    auth._LIMIT = 2
    try:
        for _ in range(2):
            assert client.get("/api/agent/session", headers=hdr(tok_c)).status_code == 200
        assert client.get("/api/agent/session", headers=hdr(tok_c)).status_code == 429
    finally:
        auth._LIMIT = 60

    print("alice:", alice["owner_id"], "bob:", bob["owner_id"])
    print("OK: register 颁发，401 鉴权，owner 隔离，频控 429，中文/归一/长度规则")


if __name__ == "__main__":
    main()
