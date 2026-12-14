"""human 座「晚到」自检：大厅开局后玩家才连 WS，必须当场拿到 your_turn；
没人在线的 human 座不能把整桌按 4 分钟思考超时焊住。

`python selftest_human_turn.py`（在 control-plane/ 下）

注意：必须用 `with TestClient(app)` 包住——裸 client 的请求一结束就把房间协程取消，
看起来像「房间秒死」，其实是测试写法把对局掐了。
"""
import time

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import live_room

init_db()


def main() -> None:
    with TestClient(app) as client:
        h1 = {"X-Guest-Id": "selftest-human-1"}

        # -- 1) 房主（游客）建 human+baseline 的房，认领 0 号 human 座并 ready，然后开局
        r = client.post("/api/live/rooms", headers=h1, json={
            "game_slug": "grid-forage",
            "seats": [{"type": "human"}, {"type": "baseline", "name": "tier1_rule"}],
            "host_seat": 0, "tick_rate_ms": 50,
        })
        assert r.status_code in (200, 201), r.text
        body = r.json()
        sid = body["session_id"]
        rd = body.get("readiness") or {}
        assert rd.get("ready") is True, rd

        r = client.post(f"/api/live/rooms/{sid}/start", headers=h1)
        assert r.status_code == 200, r.text
        print("  ok   大厅房开局  ", sid)

        # -- 2) 开局之后才连 WS：这一座已经停表在等他，要立刻收到 your_turn
        got_turn = None
        accepted = False
        with client.websocket_connect(f"/ws/live/{sid}") as ws:
            ws.send_json({"type": "join", "role": "player", "seat": 0,
                          "guest": "selftest-human-1"})
            joined = ws.receive_json()
            assert joined["type"] == "joined", joined
            assert joined["claimed"] is True and joined["seat"] == 0, joined
            for _ in range(8):
                msg = ws.receive_json()
                if msg.get("type") == "your_turn":
                    assert msg.get("legal_actions"), msg
                    got_turn = msg
                    break
            assert got_turn is not None, "晚到的玩家没收到 your_turn，对局会卡死"
            assert got_turn["seat"] == 0
            ws.send_json({"type": "action", "action": got_turn["legal_actions"][0]})
            for _ in range(8):
                ack = ws.receive_json()
                if ack.get("type") == "action_ack":
                    accepted = ack["accepted"]
                    break
        assert accepted is True, "补推了 turn，但动作没被接受"
        print(f"  ok   晚到玩家  your_turn legal={len(got_turn['legal_actions'])} 动作被接受")

        # -- 3) 认领了但人不来：不能按 240s 思考超时卡住，要按「缺席」快速兜底
        old = live_room.ABSENT_TURN_TIMEOUT_MS
        live_room.ABSENT_TURN_TIMEOUT_MS = 1200
        try:
            h2 = {"X-Guest-Id": "selftest-human-2"}
            r = client.post("/api/live/rooms", headers=h2, json={
                "game_slug": "grid-forage",
                "seats": [{"type": "human"}, {"type": "baseline", "name": "tier1_rule"}],
                "host_seat": 0, "tick_rate_ms": 50,
            })
            sid2 = r.json()["session_id"]
            client.post(f"/api/live/rooms/{sid2}/start", headers=h2)
            t0 = time.time()
            ticks = 0
            with client.websocket_connect(f"/ws/live/{sid2}") as ws:
                ws.send_json({"type": "join"})
                ws.receive_json()
                while time.time() - t0 < 10:
                    msg = ws.receive_json()
                    if msg.get("type") in ("state", "patch"):
                        ticks = max(ticks, msg.get("tick") or 0)
                    if msg.get("type") == "end":
                        break
                    if ticks >= 3:
                        break
            assert ticks >= 1, "缺席人类的座把对局钉在 tick 0 了"
            print(f"  ok   缺席兜底  {round(time.time() - t0, 1)}s 内推进到 tick={ticks}")
        finally:
            live_room.ABSENT_TURN_TIMEOUT_MS = old

        # -- 4) 别人抢座：不同 guest 连同一座要坐不进去（不能顶替房主下场）
        h3 = {"X-Guest-Id": "selftest-human-3"}
        r = client.post("/api/live/rooms", headers=h3, json={
            "game_slug": "grid-forage",
            "seats": [{"type": "human"}, {"type": "baseline", "name": "tier1_rule"}],
            "host_seat": 0, "tick_rate_ms": 50,
        })
        sid3 = r.json()["session_id"]
        with client.websocket_connect(f"/ws/live/{sid3}") as ws:
            ws.send_json({"type": "join", "role": "player", "seat": 0, "guest": "someone-else"})
            joined = ws.receive_json()
            assert joined["claimed"] is False, "别的游客不该能顶替已认领的座位"
        print("  ok   抢座拦截  非本人拿不到那一座")

    print("ALL GREEN")


if __name__ == "__main__":
    main()
