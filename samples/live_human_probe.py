"""人类/agent 席位自检：以玩家身份连进 live 会话，按 your_turn 出招，下到终局。

用的是 samples/gomoku/laojin-bot.py 同一套启发式，验证：
1. join role=player 能认领 human 席位；
2. 轮到人时服务端发 your_turn（带盘面 + legal_actions）并停表；
3. action 被接受、对局推进；
4. 终局拿到 end，回放落盘且回合数与出招数一致。
"""
import asyncio
import importlib.util
import json
import os
import sys
import urllib.request

import websockets

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8000")
WS = BASE.replace("http://", "ws://")

BOT_PATH = os.path.join(os.path.dirname(__file__), "gomoku", "laojin-bot.py")
spec = importlib.util.spec_from_file_location("laojin_bot", BOT_PATH)
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def _post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


async def _recv_until(ws, want):
    while True:
        msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
        if msg.get("type") == want:
            return msg


async def main():
    sess = _post("/api/live/sessions", {
        "game_slug": "gomoku",
        "seats": ["human", "gomoku_greedy"],
        "tick_rate_ms": 50,
    })
    sid = sess["session_id"]
    print("session", sid, "seats", [(s["seat_index"], s["bot_name"], s["kind"]) for s in sess["seats"]])

    turns, states, ends = 0, 0, None
    # 同时挂一个纯观众：它只能看默认视角，绝不能收到 your_turn
    viewer_ys, viewer_states, viewer_end = [0], [0], [None]

    async def watch(sid_):
        async with websockets.connect(f"{WS}/ws/live/{sid_}", open_timeout=10) as w:
            await w.send(json.dumps({"type": "join", "role": "viewer"}))
            while True:
                m = json.loads(await asyncio.wait_for(w.recv(), timeout=30))
                if m.get("type") == "your_turn":
                    viewer_ys[0] += 1
                elif m.get("type") == "state":
                    viewer_states[0] += 1
                elif m.get("type") == "end":
                    viewer_end[0] = m
                    return

    watcher = asyncio.create_task(watch(sid))

    async with websockets.connect(f"{WS}/ws/live/{sid}", open_timeout=10) as ws:
        await ws.send(json.dumps({"type": "join", "role": "player"}))
        joined = await _recv_until(ws, "joined")
        print("joined:", joined)
        assert joined["claimed"] and joined["seat"] == 0, "没认领到 human 席位"

        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
            t = msg.get("type")
            if t == "your_turn":
                obs = {
                    "visible": {k: msg[k] for k in ("board", "size", "turn", "last_move") if k in msg},
                    "you": {"mark": "B" if msg["seat"] == 0 else "W"},
                    "legal_actions": msg["legal_actions"],
                }
                move = bot.handler(obs)["action"]
                if turns == 0:
                    print("first your_turn tick:", msg["tick"], "legal:", len(msg["legal_actions"]), "->", move)
                await ws.send(json.dumps({"type": "action", "action": move}))
                ack = await _recv_until(ws, "action_ack")
                assert ack["accepted"], ack
                turns += 1
            elif t == "state":
                states += 1
            elif t == "end":
                ends = msg
                break

    print(f"states={states} my_turns={turns}")
    await asyncio.wait_for(watcher, timeout=30)
    print(f"viewer: your_turn={viewer_ys[0]} states={viewer_states[0]} end={'yes' if viewer_end[0] else 'no'}")
    assert viewer_ys[0] == 0, "观众不该收到 your_turn（隐藏信息座位隔离失效）"
    assert viewer_states[0] > 0 and viewer_end[0] is not None, "观众没看到完整流"
    assert turns > 0 and states > 0, "没走成一手"
    assert ends is not None, "没收到 end"
    print("end scores:", ends.get("scores"), "outcomes:", ends.get("outcomes"))

    rep = json.loads(urllib.request.urlopen(f"{BASE}/api/replays/{sid}/content", timeout=20).read())
    print(f"replay turns={len(rep['turns'])} final_t={rep['final']['t']} "
          f"bots={[(b['seat'], b['name'], b['kind']) for b in rep['bots']]}")
    # 现在只在我真要决策时才发 your_turn（对手回合不占用），所以出招数约等于总手数的一半
    assert len(rep["turns"]) >= turns, f"回放回合数 {len(rep['turns'])} 少于我的出招数 {turns}"
    assert turns * 2 >= len(rep["turns"]) - 1, f"出招数 {turns} 与总手数 {len(rep['turns'])} 不成比例"
    assert turns * 2 <= len(rep["turns"]) + 1, f"出招数 {turns} 与总手数 {len(rep['turns'])} 不成比例"
    print("OK: human 席位可认领、可出招、停表等待、终局与回放都对")


if __name__ == "__main__":
    asyncio.run(main())
