"""老金亲自下场：以玩家身份在实时对战里打一局，打印每手和棋盘。

用法：python samples/live_play.py [对手档位]
默认对手 gomoku_random（最菜那只）。赢了退出码 0，输了 1。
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
OPP = "gomoku_random"
TICK = 20

BOT_PATH = os.path.join(os.path.dirname(__file__), "gomoku", "laojin-bot.py")
spec = importlib.util.spec_from_file_location("laojin_bot", BOT_PATH)
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def _post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def show(board):
    print("    " + "".join(chr(ord('A') + x) for x in range(len(board[0]))))
    for y, row in enumerate(board):
        print(f"{y + 1:>3} {row}")


async def main():
    opp = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else OPP
    sess = _post("/api/live/sessions", {
        "game_slug": "gomoku", "seats": ["human", opp], "tick_rate_ms": TICK,
    })
    sid = sess["session_id"]
    print(f"开打：session={sid} 我=黑(seat0) 对手={opp} 先手=黑")

    async with websockets.connect(f"{WS}/ws/live/{sid}", open_timeout=10) as ws:
        await ws.send(json.dumps({"type": "join", "role": "player"}))
        joined = json.loads(await ws.recv())
        assert joined["claimed"], f"没认领到座位: {joined}"

        moves, end = [], None
        sent_tick, awaiting_ack = None, False
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=40))
            t = msg.get("type")
            if t == "your_turn":
                if awaiting_ack or sent_tick == msg["tick"]:
                    continue  # 服务端每秒会重发一次 your_turn，别重复下
                view = {
                    "visible": {"board": msg.get("board"), "size": msg.get("size")},
                    "you": {"mark": "B"},
                    "legal_actions": msg["legal_actions"],
                }
                move = bot.handler(view)["action"]
                await ws.send(json.dumps({"type": "action", "action": move}))
                sent_tick, awaiting_ack = msg["tick"], True
                moves.append(move)
                print(f"\n--- 第 {msg['tick']} 手，我落 {move} ---")
            elif t == "action_ack":
                awaiting_ack = False
                assert msg["accepted"], f"动作被拒: {msg}"
            elif t == "state":
                show(msg["board"])
            elif t == "end":
                end = msg
                break

    show(end["board"])
    print(f"\n手数={len(moves)} winner={end.get('winner')} scores={end.get('scores')} "
          f"outcomes={end.get('outcomes')} win_line={end.get('win_line')}")
    ok = end.get("winner") == 0 and end["outcomes"][0] == "win"
    print("结果：我赢了" if ok else "结果：没赢")
    print(f"回放：{BASE}/api/replays/{sid}/content")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
