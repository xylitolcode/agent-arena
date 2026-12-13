"""实景观战补充探针：两个观众同看一局、有人中途加入，帧要一致。

另外核对：live 会话是否留下回放/对局记录（德州扑克做手牌历史会用到）。
"""
import asyncio
import json
import os
import urllib.request

import websockets

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8000")
WS = BASE.replace("http://", "ws://")


def _post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, None


async def watch(sid, name, delay=0.0):
    await asyncio.sleep(delay)
    seen = []
    end = None
    try:
        async with websockets.connect(f"{WS}/ws/live/{sid}", open_timeout=10) as ws:
            await ws.send(json.dumps({"type": "join", "seat": 0}))
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("type") == "state":
                    seen.append(msg.get("tick"))
                if msg.get("type") == "end":
                    end = msg
                    break
    except Exception as e:  # noqa: BLE001
        print(f"{name}: 断开 {type(e).__name__}")
    print(f"{name}: frames={len(seen)} ticks={seen[:3]}..{seen[-3:] if seen else []} end={'yes' if end else 'no'}")
    return seen, end


async def main():
    s = _post("/api/live/sessions", {
        "game_slug": "gomoku", "seat_a": "gomoku_minimax", "seat_b": "gomoku_greedy",
        "tick_rate_ms": 250, "visibility": "public",
    })
    sid = s["session_id"]
    print("session", sid)

    a, b = await asyncio.gather(watch(sid, "watcher-A", 0.0), watch(sid, "watcher-B", 0.8))
    states_a, end_a = a
    states_b, end_b = b
    assert end_a and end_b, "有观众没收到 end 帧"
    # 后进来的不该看到重复/倒退的 tick
    assert states_b == sorted(states_b), "B 的 tick 乱序"
    assert set(states_b).issubset(set(states_a)), "B 看到 A 没见过的 tick"
    print(f"A 看到 {len(states_a)} 帧，B 中途加入看到 {len(states_b)} 帧，均为 A 的子集")

    code, _ = _get(f"/api/replays/{sid}/content")
    print(f"live 会话当 match_id 取回放: HTTP {code}")
    sess = _get(f"/api/live/sessions/{sid}")[1]
    print("会话状态:", sess.get("status"))


if __name__ == "__main__":
    asyncio.run(main())
