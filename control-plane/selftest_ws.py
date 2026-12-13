"""T5-3 自检：WS /ws/live/{session_id} 收到 state 序列并以 end 收尾，join 帧被处理。

`uv run python selftest_ws.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)


def main() -> None:
    r = client.post("/api/live/sessions", json={
        "game_slug": "grid-forage", "seat_a": "tier1_rule",
        "seat_b": "tier0_random", "tick_rate_ms": 50,
    })
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]

    types = []
    with client.websocket_connect(f"/ws/live/{sid}") as ws:
        ws.send_json({"type": "join", "seat": 0})
        while True:
            msg = ws.receive_json()
            types.append(msg["type"])
            if msg["type"] == "end":
                assert "scores" in msg and "outcomes" in msg
                break

    assert "joined" in types, "join 帧应得到 joined 回应"
    assert "state" in types and types[-1] == "end"
    assert types.count("state") >= 1

    # 不存在会话：连接被关闭
    closed = False
    try:
        with client.websocket_connect("/ws/live/nope00000000") as ws:
            ws.receive_json()
    except Exception:
        closed = True
    assert closed, "未知会话应被关闭"

    print("frames:", types[:3], "... last:", types[-1], "total:", len(types))
    print("OK: WS 推 state 序列并以 end 收尾，join 被处理，未知会话关闭")


if __name__ == "__main__":
    main()
