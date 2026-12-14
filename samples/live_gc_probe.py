"""GC 实机验证：agent 半路掉线、网页观战者走了，房间该被自动回收。

跑在 8010 短 TTL 实例上（AGENT_TTL=IDLE_TTL=6s，GC 间隔 2s）：
    $env:ARENA_LIVE_AGENT_TTL_S="6"; $env:ARENA_LIVE_GC_INTERVAL_S="2"; $env:ARENA_LIVE_IDLE_TTL_S="6"
"""
import asyncio
import json
import time
import urllib.request

import websockets

BASE = "http://127.0.0.1:8010"


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("content-type", "application/json")
    if token:
        req.add_header("authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read() or b"{}")


def rooms():
    return call("GET", "/api/live/rooms")["rooms"]


def find(sid):
    return [r for r in rooms() if r["session_id"] == sid]


async def watch_and_leave(sid: str) -> str:
    """以观战者身份连一下，收几帧后直接断开（模拟关标签页，不发 leave）。"""
    async with websockets.connect(f"ws://127.0.0.1:8010/ws/live/{sid}") as ws:
        await ws.send(json.dumps({"type": "join", "role": "viewer"}))
        for _ in range(3):
            await asyncio.wait_for(ws.recv(), timeout=5)
    return sid


def main() -> None:
    # 1) agent 建局后掉线（不再轮询）
    tok = call("POST", "/api/agent/register", {"handle": f"gc-probe-{int(time.time())}"})["token"]
    sess = call("POST", "/api/agent/live/sessions", {
        "game_slug": "gomoku", "opponent": "gomoku_random", "tick_rate_ms": 50,
    }, token=tok)
    sid = sess["session_id"]
    print("建局", sid)
    time.sleep(3)
    live = find(sid)
    assert live and not live[0]["gc"], f"刚建的房间不该被收: {live}"

    time.sleep(7)   # 过 AGENT_TTL，GC 至少扫两轮
    assert not find(sid), f"agent 掉线房间没回收: {find(sid)}"
    print("agent 掉线 → 房间已回收")

    # 掉线后同名 agent 能重新建局（不再 409 卡死）
    again = call("POST", "/api/agent/live/sessions", {
        "game_slug": "gomoku", "opponent": "gomoku_random", "tick_rate_ms": 50,
    }, token=tok)
    print("重连建局成功", again["session_id"])
    call("DELETE", f"/api/agent/live/sessions/{again['session_id']}", token=tok)

    # 2) 网页观战：连上收几帧就走，房间没人看也该回收
    #    用 gomoku（基线互打要跑很久，不会在下结论前自己终局）
    web = call("POST", "/api/live/sessions", {
        "game_slug": "gomoku", "seat_a": "gomoku_random", "seat_b": "gomoku_random",
        "tick_rate_ms": 200,
    })
    wid = web["session_id"]
    asyncio.run(watch_and_leave(wid))
    print("观战者已离开", wid)
    time.sleep(8)
    left = find(wid)
    assert not left or left[0]["done"], f"无人观看房间没回收: {left}"
    print("无人观看 → 房间已回收")

    assert not [r for r in rooms() if r["gc"]], f"还有该收没收的: {rooms()}"
    print("OK: GC 实机生效，死房间自愈，名额释放")


if __name__ == "__main__":
    main()
