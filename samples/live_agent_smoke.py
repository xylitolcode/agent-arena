"""agent 在线模式冒烟：注册 → 建局 → 长轮询 → 出招几步 → 收摊。

不追求胜负，只验证这条通道是活的：帧在推进、动作被接受/被正确拒绝、
DELETE 之后房间从 /api/live/rooms 里消失。

    python samples/live_agent_smoke.py            # 默认 8080
    $env:ARENA_BASE="http://127.0.0.1:8010"      # 换实例
"""
import json
import os
import time
import urllib.error
import urllib.request

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8080")
PLIES = 8


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("content-type", "application/json")
    if token:
        req.add_header("authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"_status": e.code, **json.loads(e.read() or b"{}")}


def rooms():
    return call("GET", "/api/live/rooms")["rooms"]


def play(game_slug, opponent, seat_index, pick, label):
    print(f"\n=== {label}（{game_slug} vs {opponent}）")
    tok = call("POST", "/api/agent/register", {"handle": f"smoke-{int(time.time())}"})["token"]
    sess = call("POST", "/api/agent/live/sessions", {
        "game_slug": game_slug, "opponent": opponent,
        "seat_index": seat_index, "tick_rate_ms": 60, "action_timeout_ms": 5000,
    }, token=tok)
    if sess.get("_status"):
        raise SystemExit(f"建局失败: {sess}")
    sid = sess["session_id"]
    print("session", sid, "seat", sess["seat"], "开局 tick", sess["state"].get("tick"))

    plies = 0
    since = None
    deadline = time.time() + 90
    while plies < PLIES and time.time() < deadline:
        snap = call("GET", f"/api/agent/live/sessions/{sid}/turn?timeout_ms=4000"
                    + (f"&since={since}" if since is not None else ""), token=tok)
        if snap.get("_status"):
            raise SystemExit(f"轮询失败: {snap}")
        since = snap["version"]
        if snap["finished"]:
            print("对局提前结束，tick", snap["state"].get("tick"))
            break
        if not snap["awaiting_you"]:
            continue

        legal = snap["legal_actions"]
        action = pick(legal, snap)
        ack = call("POST", f"/api/agent/live/sessions/{sid}/actions", {"action": action}, token=tok)
        plies += 1
        print(f"  #{plies} tick={snap['state'].get('tick')} action={action!r} "
              f"accepted={ack['accepted']} next_awaiting={ack['awaiting_you']}")
        assert ack["accepted"], f"合法动作被拒: {action} / legal={legal}"

        # 偶尔探一下「不是自己回合」时会不会被正确拒绝（不许判死）
        if plies == 2:
            again = call("POST", f"/api/agent/live/sessions/{sid}/actions",
                         {"action": action}, token=tok)
            if again.get("_status"):
                # 对局刚好在这一步结束/房间被收，409 也算合法拒绝
                print(f"  ↳ 连发同一步：HTTP {again['_status']}（拒绝，不是白送）")
            else:
                print(f"  ↳ 连发同一步：accepted={again['accepted']}（False 才对，说明不是白送）")
                assert again["accepted"] is False, "连发同一步居然被吃两次"

    final = call("GET", f"/api/agent/live/sessions/{sid}/turn", token=tok)
    print("收摊前 tick", final["state"].get("tick"), "finished", final["finished"])

    closed = call("DELETE", f"/api/agent/live/sessions/{sid}", token=tok)
    print("DELETE", closed.get("closed"))
    left = [r for r in rooms() if r["session_id"] == sid]
    assert not left, f"DELETE 后房间还在: {left}"
    print("房间已释放 ✓")


def pick_gomoku(legal, snap):
    """简单贪心：挑靠近天元的合法点，免得乱走像是坏了。"""
    def dist(cell):
        col = "ABCDEFGHIJKLMNOPQRST"
        try:
            x = col.index(cell[0])
            y = int(cell[1:]) - 1
        except ValueError:
            return 99
        return abs(x - 7) + abs(y - 7)
    return min(legal, key=dist)


def pick_poker(legal, snap):
    # 能过牌就过牌，否则跟注，绝不弃牌——只看通道跑通
    for want in ("CHECK", "CALL"):
        if want in legal:
            return want
    return legal[0]


def main() -> None:
    cap = call("GET", "/api/agent/capabilities")
    live_games = [(g["slug"], g["protocol"]) for g in cap.get("games", []) if g.get("live")]
    print("在线通道游戏:", live_games)

    tok = call("POST", "/api/agent/register", {"handle": f"smoke-quota-{int(time.time())}"})["token"]
    # 未开 agent 在线的游戏要被明确挡住，而不是悄悄建局
    denied = call("POST", "/api/agent/live/sessions", {
        "game_slug": "gomoku", "opponent": "gomoku_random", "tick_rate_ms": 60,
    }, token=tok)
    assert denied.get("_status") == 400, f"五子棋未开放在线，应该 400，实际 {denied}"
    print("未开放在线通道的游戏被 400 挡住 ✓", (denied.get("detail") or {}).get("live_games"))

    first = call("POST", "/api/agent/live/sessions", {
        "game_slug": "texas-holdem", "opponent": "texas_random", "tick_rate_ms": 60,
    }, token=tok)
    dup = call("POST", "/api/agent/live/sessions", {
        "game_slug": "texas-holdem", "opponent": "texas_random", "tick_rate_ms": 60,
    }, token=tok)
    assert dup.get("_status") == 409, f"同名 agent 第二局应该 409，实际 {dup}"
    print("一 owner 一局：第二局被 409 挡住 ✓", dup.get("detail"))
    call("DELETE", f"/api/agent/live/sessions/{first['session_id']}", token=tok)

    play("texas-holdem", "texas_random", 0, pick_poker, "德州扑克")

    print("\n剩余房间:", rooms())


if __name__ == "__main__":
    main()
