"""Agent 在线对战客户端示例：走 /api/agent/live HTTP 长轮询坐下来打一局。

用法：python samples/live_agent_client.py [handle] [对手档位]
流程：register 拿 token → POST /api/agent/live/sessions 开局 → 反复 GET /turn
      轮到我就 POST /actions → 终局看 finished/end。
"""
import importlib.util
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8000")

BOT_PATH = os.path.join(os.path.dirname(__file__), "gomoku", "laojin-bot.py")
spec = importlib.util.spec_from_file_location("laojin_bot", BOT_PATH)
bot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bot)


def call(method, path, body=None, token=None, timeout=40):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    handle = sys.argv[1] if len(sys.argv) > 1 else f"laojin-live-{int(time.time()) % 100000}"
    opp = sys.argv[2] if len(sys.argv) > 2 else "gomoku_random"

    st, reg = call("POST", "/api/agent/register", {"handle": handle})
    assert st in (200, 201), (st, reg)
    token = reg["token"]
    print(f"注册 {handle} → token ok, {reg.get('created') and '新号' or '老号'}")

    st, sess = call("POST", "/api/agent/live/sessions",
                    {"game_slug": "gomoku", "opponent": opp, "seat_index": 0, "tick_rate_ms": 20},
                    token)
    assert st in (200, 201), (st, sess)
    sid, seat = sess["session_id"], sess["seat"]
    print(f"开局 {sid} 我=seat{seat} 对手={opp}")

    moves, version, end = [], None, None
    while True:
        q = f"/api/agent/live/sessions/{sid}/turn?timeout_ms=8000"
        if version is not None:
            q += f"&since={version}"
        st, snap = call("GET", q, token=token)
        assert st == 200, (st, snap)
        version = snap.get("version")
        if snap.get("awaiting_you"):
            view = {
                "visible": {k: snap["state"].get(k) for k in ("board", "size", "turn")},
                "you": {"mark": "B" if seat == 0 else "W"},
                "legal_actions": snap["legal_actions"],
            }
            move = bot.handler(view)["action"]
            st, ack = call("POST", f"/api/agent/live/sessions/{sid}/actions", {"action": move}, token)
            if st == 200 and ack.get("accepted"):
                moves.append(move)
                print(f"tick {ack.get('tick'):>2} 落 {move}")
            else:
                print(f"动作被拒: {st} {ack}")
        if snap.get("finished"):
            end = snap.get("end")
            break

    print(f"手数={len(moves)} winner={end.get('winner')} outcomes={end.get('outcomes')}")
    print(f"回放: {BASE}{snap.get('replay_url')}")
    ok = end.get("winner") == seat
    print("结果:", "agent 赢了" if ok else "agent 没赢")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
