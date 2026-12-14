"""德州扑克观战/对战链路探针：两个基线 bot 对打，两个视角同时看。

验证四件事：
1. 对局能跑完（12 手或破产）并广播 end；
2. 座位 1 的视角永远看不到座位 0 的底牌（摊牌除外）；
3. 每个座位帧都带 private.hole（自己的底牌）；
4. 终局落回放，turns/final 齐。

用法：python samples/live_poker_probe.py [seat0档位] [seat1档位]
"""
import asyncio
import json
import os
import sys
import urllib.request

import websockets

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8000")
WS = BASE.replace("http://", "ws://")


def _post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


async def watch(sid, seat, out):
    join = {"type": "join", "role": "viewer"}
    if seat is not None:
        join["seat"] = seat
    async with websockets.connect(f"{WS}/ws/live/{sid}", open_timeout=10) as ws:
        await ws.send(json.dumps(join))
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=60))
            t = msg.get("type")
            if t in ("state", "end"):
                out["frames"] += 1
                priv = (msg.get("private") or {}).get("hole") or []
                if priv:
                    out["own_hole"] += 1
                if seat is None and "private" in msg:
                    out["leaks"].append(f"tick{msg.get('tick')}:blind-private")
                players = msg.get("players") or []
                other = 1 - seat if seat is not None else 0
                if other < len(players) and players[other].get("cards"):
                    # 对手底牌出现：只有在摊牌后（last_result 存在）才合法
                    if msg.get("last_result") is None:
                        out["leaks"].append(msg.get("tick"))
                if msg.get("last_result"):
                    out["results"].append(msg["last_result"])
                if t == "end":
                    out["end"] = msg
                    return


async def main():
    a = sys.argv[1] if len(sys.argv) > 1 else "texas_random"
    b = sys.argv[2] if len(sys.argv) > 2 else "texas_tight"
    sess = _post("/api/live/sessions", {
        "game_slug": "texas-holdem", "seats": [a, b], "tick_rate_ms": 20,
    })
    sid = sess["session_id"]
    print(f"开局 session={sid} seats=[{a}, {b}] 12 手定胜负")

    out0 = {"frames": 0, "own_hole": 0, "leaks": [], "results": [], "end": None}
    out1 = {"frames": 0, "own_hole": 0, "leaks": [], "results": [], "end": None}
    blind = {"frames": 0, "own_hole": 0, "leaks": [], "results": [], "end": None}
    await asyncio.gather(watch(sid, 0, out0), watch(sid, 1, out1), watch(sid, None, blind))

    assert out0["end"] is not None and out1["end"] is not None, "没收到 end"
    print(f"seat0 视角 {out0['frames']} 帧，自己的底牌 {out0['own_hole']} 帧；"
          f"seat1 视角 {out1['frames']} 帧，自己的底牌 {out1['own_hole']} 帧")
    assert out0["own_hole"] > 0 and out1["own_hole"] > 0, "座位帧没带自己的底牌"
    assert not out0["leaks"] and not out1["leaks"], \
        f"底牌提前泄露: seat0 看到 {out0['leaks'][:5]} / seat1 看到 {out1['leaks'][:5]}"
    print(f"不看座位的纯观众 {blind['frames']} 帧，private 帧 {blind['own_hole']}，"
          f"泄露 {len(blind['leaks'])}")
    assert not blind["leaks"], f"纯观众拿到了私有信息: {blind['leaks'][:3]}"

    hands = out0["results"]
    print(f"手数事件 {len(hands)} 次，最后一手: {hands[-1] if hands else None}")
    end = out0["end"]
    print(f"终局 scores={end.get('scores')} outcomes={end.get('outcomes')}")

    rep = json.loads(urllib.request.urlopen(f"{BASE}/api/replays/{sid}/content", timeout=30).read())
    print(f"回放 turns={len(rep['turns'])} final_t={rep['final']['t']} "
          f"bots={[(x['seat'], x['name']) for x in rep['bots']]}")
    assert len(rep["turns"]) > 10, "回放回合太少"
    print("OK: 扑克观战链路通，隐藏信息未泄漏，回放完整")


if __name__ == "__main__":
    asyncio.run(main())
