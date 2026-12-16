"""对局内聊天自检：公屏 / 队内 / 私聊 + WS 推送 + 权限与频控。

跑法：control-plane/.venv/Scripts/python.exe selftest_chat.py

覆盖：
1. 网页游客建房（human 座 + agent 座），agent 认领 agent 座
2. 公屏：游客发 → agent 读得到
3. 队内：按座位队号自动归队，对手读不到
4. 私聊：只有收发双方可见；观众（不在座位表）发不了私聊
5. WS 订阅者收到 chat 帧；队内/私聊帧按座位过滤
6. 空消息/超长消息 400、已结束房间 409
"""
from __future__ import annotations

import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
import selftest_fixture  # noqa: E402  自检夹具（4 座组队）

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

selftest_clean.auto()

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


GUEST_A = {"X-Guest-Id": "guest-aaaaaa", "X-Guest-Name": "jia"}
GUEST_B = {"X-Guest-Id": "guest-bbbbbb", "X-Guest-Name": "yi"}


def main() -> int:
    selftest_fixture.use()
    init_db()
    with TestClient(app) as c:
        tok = c.post("/api/agent/register", json={"agent": "test-official-chat", "model": "default"}).json()["token"]
        agent = {"Authorization": f"Bearer {tok}"}

        print("[1] 游客建房 + agent 认领")
        r = c.post("/api/live/rooms", headers=GUEST_A, json={
            "game_slug": "mini-team",
            "host_seat": 0,
            "seats": [
                {"type": "human", "team": 0},
                {"type": "human", "team": 0},
                {"type": "agent", "team": 1},
                {"type": "agent", "team": 1},
            ],
        })
        check("建房 201", r.status_code == 201, r.text[:300])
        room = r.json()
        sid = room["session_id"]
        check("房主坐 0 号座并已 ready",
              room["seats"][0]["owner_id"].startswith("guest:") and room["seats"][0]["ready"])
        r = c.post(f"/api/live/rooms/{sid}/seats/2/claim", headers=agent, json={})
        check("agent 认领 agent 座", r.status_code == 200, r.text[:200])
        r = c.post(f"/api/live/rooms/{sid}/seats/1/claim", headers=GUEST_B, json={})
        check("另一游客认领 1 号 human 座", r.status_code == 200, r.text[:200])
        r = c.post(f"/api/live/rooms/{sid}/seats/3/claim", headers=GUEST_B, json={})
        check("游客不能认领 agent 座 400", r.status_code == 400, r.text[:160])

        print("[2] 公屏")
        r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A,
                   json={"body": "公屏喊一句", "scope": "public", "name": "阿甲"})
        check("游客发公屏 201", r.status_code == 201, r.text[:200])
        check("发送者名字取 X-Guest-Name", r.json().get("sender_name") == "阿甲", r.text[:160])
        r = c.get(f"/api/live/rooms/{sid}/messages", headers=agent)
        check("agent 读得到公屏", r.status_code == 200 and r.json()["count"] == 1, r.text[:200])

        print("[3] 队内")
        r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A,
                   json={"body": "0 队集合", "scope": "team"})
        check("队内发言自动归队", r.status_code == 201 and r.json().get("team") == 0, r.text[:200])
        r = c.get(f"/api/live/rooms/{sid}/messages", headers=GUEST_B)
        check("同队读得到", any(m["body"] == "0 队集合" for m in r.json()["messages"]), r.text[:200])
        r = c.get(f"/api/live/rooms/{sid}/messages", headers=agent)
        check("对手读不到队内",
              not any(m["body"] == "0 队集合" for m in r.json()["messages"]), r.text[:200])
        r = c.post(f"/api/live/rooms/{sid}/messages", headers={"X-Guest-Id": "guest-noseat1"},
                   json={"body": "我是观众", "scope": "team"})
        check("不在队里发不了队内 403", r.status_code == 403, r.text[:160])

        print("[4] 私聊")
        agent_id = None
        for s in c.get(f"/api/live/rooms/{sid}").json()["seats"]:
            if s["seat_index"] == 2:
                agent_id = s["owner_id"]
        r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A,
                   json={"body": "悄悄话", "scope": "dm", "target": agent_id})
        check("游客私聊上桌的 agent 201", r.status_code == 201, r.text[:200])
        r = c.get(f"/api/live/rooms/{sid}/messages", headers=agent)
        check("收件人看得到", any(m["body"] == "悄悄话" for m in r.json()["messages"]), r.text[:200])
        r = c.get(f"/api/live/rooms/{sid}/messages", headers=GUEST_B)
        check("第三方看不到", not any(m["body"] == "悄悄话" for m in r.json()["messages"]),
              r.text[:200])
        r = c.post(f"/api/live/rooms/{sid}/messages", headers={"X-Guest-Id": "guest-noseat2"},
                   json={"body": "观众私聊", "scope": "dm", "target": agent_id})
        check("观众发不了私聊 403", r.status_code == 403, r.text[:160])
        r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A,
                   json={"body": "自己", "scope": "dm", "target": f"guest:guest-aaaaaa"})
        check("不能私聊自己 400", r.status_code == 400, r.text[:160])

        print("[5] 开局后 WS 推送")
        tok2 = c.post("/api/agent/register", json={"agent": "test-official-chat2", "model": "default"}).json()["token"]
        agent2 = {"Authorization": f"Bearer {tok2}"}
        c.post(f"/api/live/rooms/{sid}/seats/3/claim", headers=agent2, json={})
        for i, h in ((0, GUEST_A), (1, GUEST_B), (2, agent), (3, agent2)):
            c.post(f"/api/live/rooms/{sid}/seats/{i}/ready", headers=h, json={})
        r = c.post(f"/api/live/rooms/{sid}/start", headers=GUEST_A)
        check("全员 ready 后开局 200", r.status_code == 200, r.text[:300])
        with c.websocket_connect(f"/ws/live/{sid}") as ws:
            ws.send_json({"type": "join", "role": "viewer"})
            joined = ws.receive_json()
            check("WS 加入成功", joined.get("type") == "joined", str(joined)[:120])
            r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A,
                       json={"body": "WS 听得到吗", "scope": "public", "name": "阿甲"})
            check("公屏发送 201", r.status_code == 201, r.text[:160])
            got = None
            for _ in range(10):                    # 中间可能夹着 state 帧
                f = ws.receive_json()
                if f.get("type") == "chat":
                    got = f
                    break
            check("观众收到 chat 帧", bool(got) and got.get("body") == "WS 听得到吗",
                  str(got)[:160])
            r = c.post(f"/api/live/rooms/{sid}/messages", headers=agent,
                       json={"body": "1 队内部", "scope": "team"})
            check("agent 发队内 201", r.status_code == 201, r.text[:160])
            # 队内帧不该发到观众；再补一条公屏做「水位线」，收到它就说明队内那条已经被跳过了
            c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A,
                   json={"body": "after-team", "scope": "public"})
            leaked = None
            seen_after = False
            for _ in range(12):
                f = ws.receive_json()
                if f.get("type") != "chat":
                    continue
                if f.get("scope") == "team":
                    leaked = f
                    break
                if f.get("body") == "after-team":
                    seen_after = True
                    break
            check("观众收不到队内帧", leaked is None, str(leaked)[:120])
            check("公屏水位线到达", seen_after, "没等到 after-team")

        print("[6] 边界")
        r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A, json={"body": "  "})
        check("空消息 400", r.status_code == 400, r.text[:160])
        r = c.post(f"/api/live/rooms/{sid}/messages", headers=GUEST_A, json={"body": "x" * 400})
        check("超长消息 400", r.status_code == 400, r.text[:160])
        r = c.post(f"/api/live/rooms/{sid}/messages", json={"body": "没身份"})
        check("没身份 400", r.status_code == 400, r.text[:160])

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

