"""在线通道限频探针：复现「玩一局把 600/分轮询额度烧光」的坑，验证修法。

背景：turn 端点原来按 `version` 变化返回——对手每个 tick 都算一次变化，
tick_rate_ms=100 时客户端被叫醒 10 次/秒，正好 600 次/分撞上限频 429。
现在只认「轮到我了」，对手的 tick 不再叫醒客户端。

跑法：
    python samples/live_rate_probe.py                # 默认 8080
    $env:ARENA_BASE="http://127.0.0.1:8010"
输出：总请求数、耗时、外推的每分钟请求数、是否出现 429。
"""
import json
import os
import time
import urllib.error
import urllib.request

BASE = os.environ.get("ARENA_BASE", "http://127.0.0.1:8080")
TICK_MS = 100          # 故意用最狠的 tick，复现原场景
LIMIT = 600


def call(method, path, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("content-type", "application/json")
    if token:
        req.add_header("authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"_status": e.code, **json.loads(e.read() or b"{}")}


def pick(snap):
    legal = snap.get("legal_actions") or []
    for want in ("CHECK", "CALL"):
        if want in legal:
            return want
    return legal[0]


def main() -> None:
    tok = call("POST", "/api/agent/register",
               {"handle": f"rate-probe-{int(time.time())}"})["token"]
    sess = call("POST", "/api/agent/live/sessions", {
        "game_slug": "texas-holdem", "opponent": "texas_random",
        "seat_index": 0, "tick_rate_ms": TICK_MS,
    }, token=tok)
    if sess.get("_status"):
        raise SystemExit(f"建局失败: {sess}")
    sid = sess["session_id"]
    print(f"session {sid} tick_rate_ms={TICK_MS}")

    polls = acts = 0
    got_429 = False
    t0 = time.time()
    deadline = t0 + 120
    while time.time() < deadline:
        polls += 1
        snap = call("GET", f"/api/agent/live/sessions/{sid}/turn?timeout_ms=15000", token=tok)
        if snap.get("_status") == 429:
            got_429 = True
            print("429:", snap.get("detail", {}).get("message"))
            time.sleep(1)
            continue
        if snap.get("_status"):
            raise SystemExit(f"轮询失败: {snap}")
        if snap["finished"]:
            break
        if snap["awaiting_you"]:
            acts += 1
            ack = call("POST", f"/api/agent/live/sessions/{sid}/actions",
                       {"action": pick(snap)}, token=tok)
            polls += 1
            assert ack.get("accepted"), f"合法动作被拒: {ack}"

    elapsed = time.time() - t0
    per_min = polls / elapsed * 60 if elapsed else 0
    print(f"轮询 {polls} 次 / 出招 {acts} 次 / 用时 {elapsed:.1f}s "
          f"→ 外推 {per_min:.0f} 次/分（持续速率限额 {LIMIT}）")
    print("429:", got_429)
    call("DELETE", f"/api/agent/live/sessions/{sid}", token=tok)
    assert not got_429, "还撞限频：正常对局被误杀"
    assert polls <= 2 * acts + 5, f"每步问了太多次：{polls} 次轮询 / {acts} 次出招"
    print("OK: 一局跑完没撞限频，轮询次数 ≈ 出招次数的两倍（一次等 + 一次确认）")


if __name__ == "__main__":
    main()
