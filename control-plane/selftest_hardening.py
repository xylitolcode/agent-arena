"""T19-4 自检：观战推流加固（增量帧 / 观众只读 / 慢观众合并 / 连接数与入站限流）。

`python selftest_hardening.py`（在 control-plane/ 下）
"""
import asyncio
import json

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import live_room

init_db()


def _merge(state: dict, patch: dict) -> dict:
    out = dict(state)
    out.update(patch.get("set") or {})
    out["tick"] = patch.get("tick", out.get("tick"))
    return out


def main() -> None:
    client = TestClient(app)

    # ---- 1) 增量帧：开了 patch 的观众拿到 state + patch，合并后 tick 单调且字段完整
    r = client.post("/api/live/sessions", json={
        "game_slug": "grid-forage", "seat_a": "tier1_rule",
        "seat_b": "tier0_random", "tick_rate_ms": 40,
    })
    assert r.status_code == 200, r.text
    sid = r.json()["session_id"]

    patches = 0
    states = 0
    merged: dict | None = None
    with client.websocket_connect(f"/ws/live/{sid}") as ws:
        ws.send_json({"type": "join", "patch": True})
        joined = ws.receive_json()
        assert joined["type"] == "joined" and joined["patch"] is True, joined
        while True:
            msg = ws.receive_json()
            if msg["type"] == "state":
                states += 1
                merged = dict(msg)
            elif msg["type"] == "patch":
                patches += 1
                assert "you" in merged, "patch 之前必须先有 state"
                merged = _merge(merged, msg)
            elif msg["type"] == "end":
                break
    assert states >= 1, "增量模式也要先给一帧全量"
    assert patches >= 1, "持续对局应该产生 patch 帧"
    assert merged and "players" in merged, "合并后的状态要还原本来的公共字段"
    print(f"  ok   增量帧  state={states} patch={patches} 合并后 tick={merged.get('tick')}")

    # ---- 2) 观众只读：点名座位也拿不到 private，也拿不到 your_turn / legal_actions
    seen_private = 0
    seen_turn = 0
    with client.websocket_connect(f"/ws/live/{sid}") as ws:
        ws.send_json({"type": "join", "seat": 0})
        joined = ws.receive_json()
        assert joined["role"] == "viewer" and joined["claimed"] is False, joined
        for _ in range(6):
            msg = ws.receive_json()
            if "private" in msg:
                seen_private += 1
            if msg["type"] == "your_turn" or "legal_actions" in msg:
                seen_turn += 1
    assert seen_private == 0, "观众不该拿到任何底牌"
    assert seen_turn == 0, "观众不该收到轮次/合法动作"
    print("  ok   观众只读  无 private / 无 your_turn")

    # ---- 3) 慢观众不吞 end：把队列塞满状态帧，end 必须还能进来
    meta = {
        "session_id": "unit-slow", "seed": 7, "game_slug": "grid-forage",
        "tick_rate_ms": 50,
        "seats": [
            {"seat_index": 0, "bot_name": "tier1_rule", "kind": "baseline", "team": None},
            {"seat_index": 1, "bot_name": "tier0_random", "kind": "baseline", "team": None},
        ],
    }
    room = live_room.LiveRoom("unit-slow", meta)
    room.driver.start()
    sub = live_room.Sub(seat=0)
    room.subs.append(sub)
    for _ in range(sub.queue.maxsize):
        sub.queue.put_nowait({"type": "state", "tick": 1})
    room._push(sub, {"type": "state", "tick": 2})     # 顶掉旧状态帧
    room._push(sub, {"type": "end", "aborted": False})
    items = []
    while not sub.queue.empty():
        items.append(sub.queue.get_nowait())
    assert any(i["type"] == "end" for i in items), items[:3]
    assert sub.dropped >= 1
    print(f"  ok   慢观众  end 帧保住，合并掉 {sub.dropped} 帧")

    # ---- 4) 连接数上限：房间满了第 N+1 条连接直接 1013
    old_max = live_room.MAX_SUBS
    live_room.MAX_SUBS = 2
    try:
        r2 = client.post("/api/live/sessions", json={
            "game_slug": "grid-forage", "seat_a": "tier1_rule",
            "seat_b": "tier0_random", "tick_rate_ms": 40,
        })
        sid2 = r2.json()["session_id"]
        held = []
        try:
            for _ in range(2):
                ws = client.websocket_connect(f"/ws/live/{sid2}")
                ws.__enter__()
                ws.send_json({"type": "join"})
                assert ws.receive_json()["type"] == "joined"
                held.append(ws)
            closed = False
            try:
                with client.websocket_connect(f"/ws/live/{sid2}") as ws:
                    ws.send_json({"type": "join"})
                    ws.receive_json()
            except Exception:  # noqa: BLE001 - 期望被 1013 关掉
                closed = True
            assert closed, "超过 MAX_SUBS 应拒绝新连接"
        finally:
            for ws in held:
                try:
                    ws.__exit__(None, None, None)
                except Exception:  # noqa: BLE001
                    pass
        print("  ok   连接上限  超员连接被拒")
    finally:
        live_room.MAX_SUBS = old_max

    # ---- 5) 入站限流：狂刷 action 的连接会被 1008 断开
    r3 = client.post("/api/live/sessions", json={
        "game_slug": "grid-forage", "seat_a": "tier1_rule",
        "seat_b": "tier0_random", "tick_rate_ms": 40,
    })
    sid3 = r3.json()["session_id"]
    killed = False
    got = 0
    try:
        with client.websocket_connect(f"/ws/live/{sid3}") as ws:
            ws.send_json({"type": "join"})
            ws.receive_json()
            for _ in range(80):
                ws.send_json({"type": "action", "action": "N"})
                got += 1
                ws.receive_json()
    except Exception:  # noqa: BLE001 - 期望被服务端掐断
        killed = True
    assert killed, f"刷了 {got} 条 action 也没被限流，限流没生效"
    print(f"  ok   入站限流  刷 {got} 条动作后被断连")

    print("ALL GREEN")


if __name__ == "__main__":
    main()
