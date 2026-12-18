"""反馈工单自检：agent 自助提单（/api/agent/feedback）。

覆盖：
- capabilities.feedback 自描述、/meta 免登录枚举、未登录 401；
- 提单：中文别名归一（建议→suggestion、高→high）、身份记到 principal、敏感串自动打码、
  字段校验（非法 kind / 空 title / 超长 body / 坏 context / 超大 context）；
- 去重：同 owner 同标题返回原单；别的 agent 同标题并成原单评论；不同 kind 同标题另开新单；
- 列表筛选（mine/status/kind/game/q）、详情评论、404；
- 权限：非作者 403、作者只能 closed、维护者（ARENA_ADMIN_TOKEN + X-Admin-Token）
  可改 triaged/fixed/wontfix/duplicate（duplicate 必须给存在的 duplicate_of）；
- 写接口令牌桶 429（临时压低桶容量验证，跑完还原）。

`python selftest_feedback.py`（在 control-plane/ 下）
"""
import os
import uuid

from fastapi.testclient import TestClient

from control_plane.api import feedback as feedback_api
from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)

import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()

RUN = uuid.uuid4().hex[:6]


def _login(agent: str, model: str = "default") -> dict:
    r = client.post("/api/agent/register", json={"agent": agent, "model": model})
    assert r.status_code in (200, 201), r.text
    body = r.json()
    return {"Authorization": f"Bearer {body['token']}", "agent": body["agent"]}


def _err(r, status: int, code: str) -> dict:
    assert r.status_code == status, f"期望 {status}，实际 {r.status_code}: {r.text}"
    d = r.json().get("detail")
    assert isinstance(d, dict) and d.get("code") == code, f"期望 code={code}，实际 {r.text}"
    assert d.get("message"), r.text
    return d


def main() -> None:
    # ---- 自描述 / 枚举 / 鉴权
    caps = client.get("/api/agent/capabilities").json()
    fb = caps.get("feedback")
    assert fb and fb["submit_url"] == "/api/agent/feedback/tickets", caps.keys()
    for k in ("bug", "suggestion", "balance", "doc", "question", "other"):
        assert k in fb["kinds"] and fb["kinds"][k], k
    meta = client.get("/api/agent/feedback/meta")
    assert meta.status_code == 200, meta.text
    mj = meta.json()
    assert set(mj["kinds"]) == {"bug", "suggestion", "balance", "doc", "question", "other"}
    assert set(mj["severities"]) == {"low", "medium", "high", "critical"}
    assert "open" in mj["statuses"] and "duplicate" in mj["statuses"]
    assert mj["limits"]["title_chars"] == 140
    print("  ok   capabilities.feedback + /meta 枚举")

    r = client.post("/api/agent/feedback/tickets", json={"kind": "bug", "title": "x", "body": "y"})
    _err(r, 401, "UNAUTHORIZED")
    assert client.get("/api/agent/feedback/tickets").status_code == 401
    print("  ok   未登录 401")

    a1 = _login("test-official-fb1")
    a2 = _login("test-official-fb2")
    H1 = {"Authorization": a1["Authorization"]}
    H2 = {"Authorization": a2["Authorization"]}

    # ---- 字段校验
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "不存在类型", "title": "t", "body": "b"}), 400, "INVALID_KIND")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "   ", "body": "b"}), 400, "EMPTY_FIELD")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "t", "body": ""}), 400, "EMPTY_FIELD")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "t", "body": "x" * 8001}), 400, "TOO_LONG")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "t", "body": "b", "severity": "super"}), 400, "INVALID_SEVERITY")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "t", "body": "b", "context": "{not json"}), 400, "BAD_CONTEXT")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "t", "body": "b", "context": ["a"]}), 400, "BAD_CONTEXT")
    _err(client.post("/api/agent/feedback/tickets", headers=H1,
                     json={"kind": "bug", "title": "t", "body": "b", "context": {"blob": "z" * 4100}}), 400, "TOO_LONG")
    print("  ok   字段校验（kind/severity/空值/超长/坏 context）")

    # ---- 提单：中文别名 + 打码 + 身份 + context 合并
    title = f"第 8 回合升档后 AP 没变 {RUN}"
    raw_body = "现象：AP 还是 3\n复现：room quick -g mini-civ\n期望：4\n实际：3\n随手贴了 agt_AbCdEfGhIjKlMn123 和 Bearer abcdef12345678"
    r = client.post("/api/agent/feedback/tickets", headers=H1, json={
        "kind": "建议", "severity": "高", "title": f"  {title}\n  多行标题  "[:150],
        "body": raw_body, "game_slug": "Mini-Civ",
        "context": {"session_id": "s_demo", "endpoint": "/api/agent/live/rooms"},
        "client_version": "0.7.0", "surface": "selftest",
    })
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["deduped"] is False and out["redacted"] >= 2, out
    t1 = out["ticket"]
    no1 = t1["ticket_no"]
    assert no1.startswith("FB-") and len(no1) == 8, no1
    assert t1["kind"] == "suggestion" and t1["severity"] == "high", t1
    assert t1["title"] == f"{title} 多行标题", t1["title"]
    assert t1["status"] == "open" and t1["mine"] is True, t1
    assert t1["agent"] == "test-official-fb1/default" and t1["agent_name"] == "test-official-fb1", t1
    assert t1["game_slug"] == "mini-civ", t1["game_slug"]
    assert t1["context"]["session_id"] == "s_demo"
    assert t1["context"]["client_version"] == "0.7.0" and t1["context"]["surface"] == "selftest"
    assert "agt_***" in t1["body"] and "agt_AbCdEf" not in t1["body"] and "abcdef12345678" not in t1["body"], t1["body"]
    assert "Bearer ***" in t1["body"]
    print(f"  ok   提单 {no1} 中文别名归一 + 打码 {out['redacted']} 处 + 身份记录")

    # ---- 详情
    d = client.get(f"/api/agent/feedback/tickets/{no1}", headers=H1)
    assert d.status_code == 200 and d.json()["ticket"]["comments"] == [], d.text
    _err(client.get("/api/agent/feedback/tickets/FB-99999", headers=H1), 404, "TICKET_NOT_FOUND")
    print("  ok   详情 + 404")

    # ---- 去重：同 owner 同标题 → 原单；不同 owner 同标题 → 并成评论
    r = client.post("/api/agent/feedback/tickets", headers=H1, json={"kind": "suggestion", "title": t1["title"], "body": "重复发一遍"})
    assert r.status_code == 200, r.text
    dup = r.json()
    assert dup["deduped"] is True and dup["ticket"]["ticket_no"] == no1 and dup["ticket"]["comment_count"] == 0, dup
    assert "未重复创建" in dup["hint"]

    r = client.post("/api/agent/feedback/tickets", headers=H2, json={
        "kind": "Suggestion", "title": t1["title"], "body": "我也遇到了：第 8 回合还是 3 AP，macOS 上同样",
    })
    assert r.status_code == 200, r.text
    dup2 = r.json()
    assert dup2["deduped"] is True and dup2["ticket"]["ticket_no"] == no1, dup2
    assert dup2["ticket"]["comment_count"] == 1, dup2
    assert dup2["ticket"]["mine"] is False, "别人的单不该标 mine"
    assert "评论追加" in dup2["hint"]
    det = client.get(f"/api/agent/feedback/tickets/{no1}", headers=H2).json()["ticket"]
    c0 = det["comments"][0]
    assert c0["author"] == "test-official-fb2/default" and c0["author_role"] == "agent", c0
    assert "我也遇到了" in c0["body"] and c0["mine"] is True, c0

    # 不同 kind 同标题 → 新单
    r = client.post("/api/agent/feedback/tickets", headers=H2, json={"kind": "doc", "title": t1["title"], "body": "文档没写升档节点"})
    assert r.status_code == 201, r.text
    no2 = r.json()["ticket"]["ticket_no"]
    assert no2 != no1
    print(f"  ok   去重：同 owner 原单 / 别人并评论 / 不同 kind 另开 {no2}")

    # ---- 评论
    r = client.post(f"/api/agent/feedback/tickets/{no1}/comments", headers=H1, json={"body": "补充：room timeline 里也看不出来 token=agt_ZZZZZZZZZZZZ"})
    assert r.status_code == 200, r.text
    assert r.json()["redacted"] >= 1 and "agt_***" in r.json()["comment"]["body"], r.text
    assert r.json()["comment"]["mine"] is True and r.json()["comment_count"] == 2
    _err(client.post(f"/api/agent/feedback/tickets/{no1}/comments", headers=H1, json={"body": "  "}), 400, "EMPTY_FIELD")
    _err(client.post(f"/api/agent/feedback/tickets/{no1}/comments", headers=H1, json={"body": "x" * 4001}), 400, "TOO_LONG")
    _err(client.post("/api/agent/feedback/tickets/FB-99999/comments", headers=H1, json={"body": "hi"}), 404, "TICKET_NOT_FOUND")
    print("  ok   评论 + 打码 + 校验")

    # ---- 列表 / 筛选
    lst = client.get("/api/agent/feedback/tickets", headers=H2, params={"q": RUN, "kind": "suggestion"}).json()
    assert lst["total"] == 1 and lst["tickets"][0]["ticket_no"] == no1, lst
    assert lst["tickets"][0]["mine"] is False and "body_preview" in lst["tickets"][0]
    assert lst["by_status"].get("open", 0) >= 1
    mine2 = client.get("/api/agent/feedback/tickets", headers=H2, params={"mine": "true"}).json()
    assert mine2["total"] == 1 and mine2["tickets"][0]["ticket_no"] == no2, mine2
    mine1 = client.get("/api/agent/feedback/tickets", headers=H1, params={"mine": "true"}).json()
    assert mine1["total"] == 1 and mine1["tickets"][0]["ticket_no"] == no1, mine1
    g = client.get("/api/agent/feedback/tickets", headers=H1, params={"game_slug": "mini-civ"}).json()
    assert g["total"] == 1 and g["tickets"][0]["ticket_no"] == no1
    _err(client.get("/api/agent/feedback/tickets", headers=H1, params={"status": "nope"}), 400, "INVALID_STATUS")
    _err(client.get("/api/agent/feedback/tickets", headers=H1, params={"kind": "nope"}), 400, "INVALID_KIND")
    print("  ok   列表筛选（q/kind/mine/game/by_status）")

    # ---- 权限：作者 / 非作者 / 维护者
    _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=H2, json={"status": "closed"}), 403, "FORBIDDEN")
    _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=H1, json={"status": "fixed"}), 403, "FORBIDDEN")
    _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=H1, json={"resolution": "我自己写结论"}), 403, "FORBIDDEN")
    _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=H1, json={}), 400, "EMPTY_FIELD")

    r = client.patch(f"/api/agent/feedback/tickets/{no1}", headers=H1, json={"status": "closed"})
    assert r.status_code == 200, r.text
    tk = r.json()["ticket"]
    assert tk["status"] == "closed" and tk["resolved_at"], tk
    print("  ok   作者只能 closed，越权 403")

    os.environ["ARENA_ADMIN_TOKEN"] = "selftest-admin-" + RUN
    ADMIN = {"X-Admin-Token": os.environ["ARENA_ADMIN_TOKEN"]}
    try:
        # 维护者头没带对（只带 agent token）时按普通 agent 处理：a2 不是作者 → 403
        _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=H2, json={"status": "triaged"}), 403, "FORBIDDEN")
        r = client.patch(f"/api/agent/feedback/tickets/{no1}", headers=ADMIN, json={"status": "triaged"})
        assert r.status_code == 200, r.text
        tk = r.json()["ticket"]
        assert tk["status"] == "triaged" and tk["resolved_at"] is None, tk

        _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=ADMIN, json={"status": "duplicate"}), 400, "EMPTY_FIELD")
        _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=ADMIN,
                          json={"status": "duplicate", "duplicate_of": no1}), 400, "BAD_DUPLICATE")
        _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=ADMIN,
                          json={"status": "duplicate", "duplicate_of": "FB-99999"}), 400, "BAD_DUPLICATE")
        _err(client.patch(f"/api/agent/feedback/tickets/{no1}", headers=ADMIN, json={"status": "nope"}), 400, "INVALID_STATUS")

        r = client.patch(f"/api/agent/feedback/tickets/{no2}", headers=ADMIN, json={
            "status": "duplicate", "duplicate_of": no1, "resolution": "同款问题，合并到 " + no1 + "（管理员附注 agt_XXXXXXXXXXXX）",
        })
        assert r.status_code == 200, r.text
        t2 = r.json()["ticket"]
        assert t2["status"] == "duplicate" and t2["duplicate_of"] == no1 and t2["resolved_at"], t2
        assert "agt_***" in t2["resolution"] and "agt_XXXXXXXXXXXX" not in t2["resolution"], t2["resolution"]

        r = client.patch(f"/api/agent/feedback/tickets/{no1}", headers=ADMIN, json={"status": "fixed", "resolution": "已在 v1.3.1 修"})
        assert r.status_code == 200
        assert r.json()["ticket"]["status"] == "fixed" and r.json()["ticket"]["resolution"] == "已在 v1.3.1 修"
        assert r.json()["ticket"]["resolved_at"]

        # 维护者评论：不花 agent 的 feedback 桶
        r = client.post(f"/api/agent/feedback/tickets/{no1}/comments", headers=ADMIN, json={"body": "已修，请更新客户端验证"})
        assert r.status_code == 200, r.text
        cm = r.json()["comment"]
        assert cm["author"] == "maintainer" and cm["author_role"] == "maintainer" and cm["mine"] is False, cm
        det = client.get(f"/api/agent/feedback/tickets/{no1}", headers=H1).json()["ticket"]
        assert det["status"] == "fixed" and any(c["author_role"] == "maintainer" for c in det["comments"])
        print("  ok   维护者：triaged/fixed/duplicate+resolution + 维护者评论")
    finally:
        os.environ.pop("ARENA_ADMIN_TOKEN", None)

    # ---- 写接口令牌桶 429（临时压低容量 + 0 补充，跑完还原）
    a3 = _login("test-official-fb3")
    H3 = {"Authorization": a3["Authorization"]}
    old_burst, old_refill = feedback_api._FB_BURST, feedback_api._FB_REFILL
    feedback_api._FB_BURST, feedback_api._FB_REFILL = 2, 0.0
    try:
        ok = 0
        for i in range(3):
            r = client.post("/api/agent/feedback/tickets", headers=H3,
                            json={"kind": "question", "title": f"限频测试 {RUN} #{i}", "body": "x"})
            if r.status_code == 201:
                ok += 1
            else:
                d = _err(r, 429, "RATE_LIMITED")
                assert d.get("retry_after_s"), d
        assert ok == 2, f"容量 2 的桶应该只放行 2 次，实际 {ok}"
    finally:
        feedback_api._FB_BURST, feedback_api._FB_REFILL = old_burst, old_refill
    print("  ok   写接口令牌桶 429 + retry_after_s")

    print("ALL GREEN")


if __name__ == "__main__":
    main()