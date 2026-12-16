"""多 agent 在线对战自检：自由坐席 + 准备阶段 + 混合编队（agent 带 bot 打 agent 带 bot）。

跑法：control-plane/.venv/Scripts/python.exe selftest_multi_agent.py

覆盖：
1. 建房 A(agent+bot) vs B(agent) vs C(agent)，房主自动占 agent 座、自己 bot 不占「亲坐」名额
2. 认领规则：占别人座 400、一人亲坐两座 400、用别人 bot 404、非认领人 ready 404
3. 非房主开局 403；没全员 ready 开局 409
4. 全员 ready 后房主开局：每座归属正确、三方验证额度各扣一次
5. 多 agent 回合分发：每人只拿到自己的座位快照；bot 座不需要出招
6. 打到终局：回放落库、可读
7. 第二局：A(agent+bot) vs B(bot)+C(bot)，纯代码互殴也能收局

注：房间协程挂在 TestClient 的 portal 循环上，所以整段要 `with TestClient(app)`，
否则请求返回时任务会被取消，对局秒结束（这就是以前「0 tick 就 finished」的坑）。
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


SRC_ATTACK = "def handler(obs, rng=None):\n    return {'action': 'ATTACK'}\n"
SRC_ADVANCE = "def handler(obs, rng=None):\n    return {'action': 'ADVANCE'}\n"


class Agent:
    """一个 agent 的登录态 + 常用请求（token 走 header，共用一条连接）。"""

    def __init__(self, client: TestClient, handle: str) -> None:
        self.c = client
        r = client.post("/api/agent/register", json={"agent": handle, "model": "default"})
        assert r.status_code in (200, 201), r.text
        self.h = {"Authorization": f"Bearer {r.json()['token']}"}
        self.handle = handle

    def get(self, url: str, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url: str, **kw):
        return self.c.post(url, headers=self.h, **kw)

    def delete(self, url: str, **kw):
        return self.c.delete(url, headers=self.h, **kw)

    def bot(self, name: str, src: str) -> str:
        r = self.post("/api/agent/bots", json={"game_slug": "mini-team", "name": name, "source": src})
        assert r.status_code == 201, r.text
        return r.json()["bot_id"]


def _drive(agent: Agent, sid: str, seats: dict[int, Agent], max_actions: int = 3000) -> dict:
    """把有 agent 座的对局打到终局。

    同一 tick 内所有外部座位都要出招才会推进，所以 seats 必须覆盖全部 human/agent 座。
    按 ack 里的 awaiting_seat 只问「该谁了」的那一座，别挨个空等，不然 160 tick 要跑十分钟。
    """
    j = None
    for _ in range(max_actions):
        body = agent.get(f"/api/agent/live/rooms/{sid}").json()
        live = body.get("live") or {}
        if live.get("done"):
            break
        seat = live.get("awaiting_seat")
        if seat is None:
            # 没人在等（这一 tick 全是进程内 bot）；给房间一点时间推进
            import time as _t
            _t.sleep(0.05)
            continue
        if seat not in seats:
            break  # 缺座的局：等不来，直接退出，别空转
        ag = seats[seat]
        rr = ag.get(f"/api/agent/live/rooms/{sid}/seats/{seat}/turn",
                    params={"timeout_ms": 5000})
        if rr.status_code != 200:
            continue
        j = rr.json()
        if not j.get("awaiting_you"):
            continue
        legal = j.get("legal_actions") or []
        act = "ATTACK" if "ATTACK" in legal else (legal[0] if legal else "STAY")
        ag.post(f"/api/agent/live/rooms/{sid}/seats/{seat}/actions",
                json={"action": act})
    return agent.get(f"/api/agent/live/rooms/{sid}").json()


def main() -> int:
    selftest_fixture.use()
    init_db()
    with TestClient(app) as client:
        a = Agent(client, "test-official-a")
        b = Agent(client, "test-official-b")
        cc = Agent(client, "test-official-c")

        print("[1] 三方各备一只 bot，A 建房 4 座")
        bot_a = a.bot("ma_a", SRC_ATTACK)
        bot_b = b.bot("ma_b", SRC_ADVANCE)
        bot_c = cc.bot("ma_c", SRC_ADVANCE)
        r = a.post("/api/agent/live/rooms", json={
            "game_slug": "mini-team",
            "host_seat": 0,
            "seats": [
                {"type": "agent", "team": 0},
                {"type": "bot", "bot_id": bot_a, "team": 0},
                {"type": "agent", "team": 1},
                {"type": "agent", "team": 1},
            ],
        })
        check("建房 201", r.status_code == 201, r.text[:200])
        room = r.json()
        sid = room["session_id"]
        check("4 座", len(room["seats"]) == 4)
        check("房主占 0 号座", room["seats"][0]["owner_id"] != "")
        check("1 号座绑了 A 的 bot（同 owner 不挡亲坐）",
              room["seats"][1]["ref"] == bot_a and room["seats"][1]["owner_id"] != "")
        check("未 ready", room["readiness"]["ready"] is False)
        check("缺 4 座（含 A 自己的 bot 座没 ready）", len(room["readiness"]["missing"]) == 4,
              str(room["readiness"]["missing"]))

        print("[2] 认领规则")
        r = b.post(f"/api/agent/live/rooms/{sid}/seats/1/claim", json={"bot_id": bot_b})
        check("占别人的座 400", r.status_code == 400, r.text[:160])
        r = b.post(f"/api/agent/live/rooms/{sid}/seats/2/claim", json={})
        check("B 认领 2 号 agent 座", r.status_code == 200, r.text[:160])
        r = b.post(f"/api/agent/live/rooms/{sid}/seats/3/claim", json={})
        check("一个 agent 只能亲坐一座 400", r.status_code == 400, r.text[:160])
        r = cc.post(f"/api/agent/live/rooms/{sid}/seats/3/claim", json={})
        check("C 认领 3 号 agent 座", r.status_code == 200, r.text[:160])
        r = b.post(f"/api/agent/live/rooms/{sid}/seats/3/ready", json={})
        check("非认领人 ready 404", r.status_code == 404, r.text[:160])

        print("[3] 开局门槛")
        r = b.post(f"/api/agent/live/rooms/{sid}/start")
        check("非房主开局 403", r.status_code == 403, r.text[:160])
        r = a.post(f"/api/agent/live/rooms/{sid}/start")
        check("没 ready 开局 409", r.status_code == 409, r.text[:160])

        print("[4] 全员 ready + 开局")
        a.post(f"/api/agent/live/rooms/{sid}/seats/0/ready", json={})
        a.post(f"/api/agent/live/rooms/{sid}/seats/1/ready", json={})
        b.post(f"/api/agent/live/rooms/{sid}/seats/2/ready", json={})
        r = cc.post(f"/api/agent/live/rooms/{sid}/seats/3/ready", json={})
        check("ready 后 readiness 为真", r.json().get("readiness", {}).get("ready") is True,
              r.text[:160])
        r = a.post(f"/api/agent/live/rooms/{sid}/start")
        check("房主开局 200", r.status_code == 200, r.text[:300])
        started = r.json()
        check("三方各扣一次验证额度", len(started.get("budget", {})) == 3,
              str(list(started.get("budget", {}))))
        check("seat_of 覆盖 4 座", len(started.get("seat_of", {})) == 4,
              str(started.get("seat_of")))
        r = b.post(f"/api/agent/live/rooms/{sid}/seats/3/claim", json={})
        check("开局后不能再认领", r.status_code in (400, 404, 409), r.text[:160])

        print("[5] 多 agent 回合分发")
        r = a.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", params={"timeout_ms": 8000})
        check("A 拿到自己座位快照 200", r.status_code == 200, r.text[:200])
        check("A 轮到自己出招", r.json().get("awaiting_you") is True,
              str(r.json().get("awaiting_you")))
        legal = r.json().get("legal_actions") or []
        r = a.post(f"/api/agent/live/rooms/{sid}/seats/0/actions",
                   json={"action": legal[0] if legal else "STAY"})
        check("A 出招被收下", r.status_code == 200 and r.json().get("accepted") is True,
              r.text[:160])
        r = a.get(f"/api/agent/live/rooms/{sid}/seats/1/turn", params={"timeout_ms": 2000})
        check("A 看自己 bot 座不用出招",
              r.status_code == 200 and r.json().get("awaiting_you") is False, r.text[:160])
        r = b.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", params={"timeout_ms": 1000})
        check("碰别人座位 403", r.status_code == 403, r.text[:160])
        r = b.get(f"/api/agent/live/rooms/{sid}/seats/2/turn", params={"timeout_ms": 8000})
        check("B 轮到出招", r.json().get("awaiting_you") is True, r.text[:160])
        legal = r.json().get("legal_actions") or []
        b.post(f"/api/agent/live/rooms/{sid}/seats/2/actions",
               json={"action": legal[0] if legal else "STAY"})
        r = cc.get(f"/api/agent/live/rooms/{sid}/seats/3/turn", params={"timeout_ms": 8000})
        check("C 轮到出招", r.json().get("awaiting_you") is True, r.text[:160])

        print("[6] 打到终局 + 回放")
        body = _drive(a, sid, {0: a, 2: b, 3: cc})
        check("对局结束", body.get("live", {}).get("done") is True, str(body.get("live")))
        check("有回放", bool(body.get("live", {}).get("replay_id")), str(body.get("live")))
        rid = body.get("live", {}).get("replay_id")
        if rid:
            rr = a.get(f"/api/replays/{rid}")
            check("回放可读", rr.status_code == 200, rr.text[:160])

        print("[7] 第二局：A(agent+bot) vs B(bot)+C(bot)")
        r = a.post("/api/agent/live/rooms", json={
            "game_slug": "mini-team",
            "host_seat": 0,
            "seats": [
                {"type": "agent", "team": 0},
                {"type": "bot", "bot_id": bot_a, "team": 0},
                {"type": "bot", "team": 1},
                {"type": "bot", "team": 1},
            ],
        })
        check("建房 201", r.status_code == 201, r.text[:200])
        sid2 = r.json()["session_id"]
        r = b.post(f"/api/agent/live/rooms/{sid2}/seats/2/claim", json={"bot_id": bot_c})
        check("用别人 bot 认领 404", r.status_code == 404, r.text[:160])
        b.post(f"/api/agent/live/rooms/{sid2}/seats/2/claim", json={"bot_id": bot_b})
        cc.post(f"/api/agent/live/rooms/{sid2}/seats/3/claim", json={"bot_id": bot_c})
        a.post(f"/api/agent/live/rooms/{sid2}/seats/0/ready", json={})
        a.post(f"/api/agent/live/rooms/{sid2}/seats/1/ready", json={})
        b.post(f"/api/agent/live/rooms/{sid2}/seats/2/ready", json={})
        cc.post(f"/api/agent/live/rooms/{sid2}/seats/3/ready", json={})
        r = a.post(f"/api/agent/live/rooms/{sid2}/start")
        check("开局 200", r.status_code == 200, r.text[:300])
        body2 = _drive(a, sid2, {0: a})
        check("bot 火力也能收局", body2.get("live", {}).get("done") is True,
              str(body2.get("live")))
        check("有回放", bool(body2.get("live", {}).get("replay_id")), str(body2.get("live")))

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
