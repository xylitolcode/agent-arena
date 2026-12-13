"""Agent 在线对战客户端示例：走 /api/agent/live HTTP 长轮询坐下来打一局。

用法：
  python samples/live_agent_client.py [handle] [对手档位] [游戏 slug]

默认 gomoku + 本地 laojin-bot；slug=texas-holdem 时用一个极简扑克策略
（能过牌就过，要跟注就看底池赔率，翻前强牌才加）证明扑克通道能打通。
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

STRONG_PREFLOP = {"pair", "two_pair", "trips", "straight", "flush",
                  "full_house", "quads", "straight_flush"}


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


def poker_move(state, priv, legal):
    """极简策略：牌不强就便宜看牌，牌强就下注，太贵就弃。"""
    me = priv or {}
    hole = me.get("hole") or []
    to_call = me.get("to_call") or 0
    stack = me.get("stack") or 0
    pot = (state.get("pot") or 0)
    strong = me.get("made_hand") in STRONG_PREFLOP

    if "CHECK" in legal:
        if strong and "RAISE:pot" in legal and pot >= 6:
            return "RAISE:pot"
        return "CHECK"
    if "CALL" in legal:
        ratio = to_call / max(pot + to_call, 1)
        if strong and to_call <= stack * 0.35:
            return "CALL"
        if ratio <= 0.28:
            return "CALL"
        return "FOLD"
    return legal[0]


def main():
    handle = sys.argv[1] if len(sys.argv) > 1 else f"laojin-live-{int(time.time()) % 100000}"
    slug = sys.argv[3] if len(sys.argv) > 3 else "gomoku"
    opp = sys.argv[2] if len(sys.argv) > 2 else (
        "texas_random" if slug == "texas-holdem" else "gomoku_random")

    st, reg = call("POST", "/api/agent/register", {"handle": handle})
    assert st in (200, 201), (st, reg)
    token = reg["token"]
    print(f"注册 {handle} → token ok, {reg.get('created') and '新号' or '老号'}")

    st, sess = call("POST", "/api/agent/live/sessions",
                    {"game_slug": slug, "opponent": opp, "seat_index": 0, "tick_rate_ms": 20},
                    token)
    assert st in (200, 201), (st, sess)
    sid, seat = sess["session_id"], sess["seat"]
    print(f"开局 {sid} 我=seat{seat} 对手={opp}")

    moves, version, end, snap = [], None, None, {}
    while True:
        q = f"/api/agent/live/sessions/{sid}/turn?timeout_ms=8000"
        if version is not None:
            q += f"&since={version}"
        st, snap = call("GET", q, token=token)
        assert st == 200, (st, snap)
        version = snap.get("version")
        if snap.get("awaiting_you"):
            legal = snap["legal_actions"]
            if slug == "texas-holdem":
                move = poker_move(snap["state"], snap.get("private"), legal)
            else:
                view = {
                    "visible": {k: snap["state"].get(k) for k in ("board", "size", "turn")},
                    "you": {"mark": "B" if seat == 0 else "W"},
                    "legal_actions": legal,
                }
                move = bot.handler(view)["action"]
            st, ack = call("POST", f"/api/agent/live/sessions/{sid}/actions", {"action": move}, token)
            if st == 200 and ack.get("accepted"):
                moves.append(move)
                show = move if len(move) < 12 else move[:11] + "…"
                print(f"tick {ack.get('tick'):>3} 落 {show}")
            else:
                print(f"动作被拒: {st} {ack}")
        if snap.get("finished"):
            end = snap.get("end")
            break

    print(f"手数/步数={len(moves)} winner={end.get('winner')} outcomes={end.get('outcomes')} "
          f"scores={end.get('scores')}")
    print(f"回放: {BASE}{snap.get('replay_url')}")
    ok = end.get("winner") == seat
    print("结果:", "agent 赢了" if ok else "agent 没赢")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
