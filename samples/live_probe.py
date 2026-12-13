"""实时观战自检：开 live 会话 → 连 WS → 收帧直到 end，检查帧序列完整。

用法（control-plane venv）：
    python samples/live_probe.py gomoku
"""
import asyncio
import json
import os
import sys
import urllib.request

import websockets

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8000")
WS = BASE.replace("http://", "ws://")


def _post(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=30) as r:
        return json.loads(r.read())


async def run(game: str) -> None:
    seats = _post("/api/live/sessions", {
        "game_slug": game,
        "seat_a": "gomoku_greedy" if game == "gomoku" else "tier1_rule",
        "seat_b": "gomoku_random" if game == "gomoku" else "tier0_random",
        "tick_rate_ms": 20,
        "visibility": "public",
    })
    sid = seats["session_id"]
    print(f"session={sid} seats={[s['bot_name'] for s in seats['seats']]}")

    states, events, end = 0, 0, None
    ticks = []
    async with websockets.connect(f"{WS}/ws/live/{sid}", open_timeout=10) as ws:
        await ws.send(json.dumps({"type": "join", "seat": 0}))
        async for raw in ws:
            msg = json.loads(raw)
            t = msg.get("type")
            if t == "joined":
                print(f"joined session={msg['session_id']} seat={msg['seat']}")
            elif t == "state":
                states += 1
                ticks.append(msg.get("tick"))
            elif t == "event":
                events += 1
            elif t == "end":
                end = msg
                break

    print(f"states={states} events={events} tick_range={ticks[0] if ticks else None}..{ticks[-1] if ticks else None}")
    assert states > 0, "没收到 state 帧"
    assert ticks == sorted(ticks), "tick 不单调"
    assert end is not None, "没收到 end 帧"
    print("end=" + json.dumps(end, ensure_ascii=False)[:300])

    meta = _get(f"/api/live/sessions/{sid}")
    print("session status:", meta.get("status"), "turns:", meta.get("turns"))
    assert meta.get("status") in ("finished", "ended", "done"), meta.get("status")
    print("OK: live 会话帧序列完整，state 单调推进，end 帧到达，会话收尾")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1] if len(sys.argv) > 1 else "gomoku"))
