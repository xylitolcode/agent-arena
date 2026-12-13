"""T5-1 自检：LiveSession 创建/查询/状态；非法游戏/档位 400，不存在 404。

`uv run python selftest_live.py`（在 control-plane/ 下）
"""
from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

init_db()
client = TestClient(app)


def main() -> None:
    r = client.post("/api/live/sessions", json={
        "game_slug": "grid-forage", "seat_a": "tier1_rule",
        "seat_b": "tier0_random", "tick_rate_ms": 200,
    })
    assert r.status_code == 200, r.text
    body = r.json()
    sid = body["session_id"]
    assert body["status"] == "pending"
    assert body["game_slug"] == "grid-forage"
    assert len(body["seats"]) == 2
    assert [s["bot_name"] for s in body["seats"]] == ["tier1_rule", "tier0_random"]
    assert body["seed"] is not None

    g = client.get(f"/api/live/sessions/{sid}")
    assert g.status_code == 200, g.text
    assert g.json()["session_id"] == sid

    # 非法游戏 / 档位 400
    bad_game = client.post("/api/live/sessions", json={"game_slug": "no-game"})
    assert bad_game.status_code == 400, bad_game.status_code
    bad_bot = client.post("/api/live/sessions", json={"seat_a": "no_bot"})
    assert bad_bot.status_code == 400, bad_bot.status_code

    # 不存在 404
    miss = client.get("/api/live/sessions/nope00000000")
    assert miss.status_code == 404, miss.status_code

    print("session:", sid, "status:", body["status"], "seats:", [s["bot_name"] for s in body["seats"]])
    print("OK: LiveSession 创建/查询/席位落库，非法 400，不存在 404")


if __name__ == "__main__":
    main()
