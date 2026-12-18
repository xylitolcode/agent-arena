"""出招回执语义 / 超时兜底 / 局中时间线 自检。

覆盖 agent 反馈里的几个坑：
1. accepted=false 必须真的是「没生效」，并带 code/reason/legal_actions；
2. 同一手重复提交幂等（ALREADY_PENDING / ALREADY_APPLIED），不会出现
   「回执 false 但动作生效了」；上一手没落地时叠新动作返回 ACTION_PENDING 而不覆盖；
3. 超时兜底优先 END（不再拿 legal[0] 替 agent 下进攻命令），并写入时间线 + 广播事件；
4. 快照带 turn.timeout_ms / remaining_ms，your_intent 回显本人意图；
5. GET /api/agent/live/rooms/{id}/timeline 可局中回看。

`python selftest_action_ack.py`（在 control-plane/ 下）
"""
from __future__ import annotations

import time

import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.services import live_room
from control_plane.services.live_driver import SteppedMatch

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


class Agent:
    def __init__(self, client: TestClient, handle: str) -> None:
        self.c = client
        r = client.post("/api/agent/register", json={"agent": handle, "model": "default"})
        assert r.status_code in (200, 201), r.text
        self.h = {"Authorization": f"Bearer {r.json()['token']}"}

    def get(self, url: str, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url: str, **kw):
        return self.c.post(url, headers=self.h, **kw)


def wait_seat(client: TestClient, sid: str, seat: int, timeout_s: float = 5.0):
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        body = client.get(f"/api/agent/live/rooms/{sid}").json()
        live = body.get("live") or {}
        if live.get("awaiting_seat") == seat:
            return True
        time.sleep(0.02)
    return False


def test_driver_semantics() -> None:
    print("[1] 驱动器层：accept 语义 / 重复幂等 / 不覆盖在途动作")
    m = SteppedMatch(seed=7, seats_spec=[{"kind": "agent"}, {"kind": "agent"}],
                     game_slug="mini-civ")
    m.start()
    fr = m.step()
    check("开局停在 seat0", fr and fr.get("type") == "await" and fr.get("seat") == 0, str(fr)[:120])
    legal = m.legal_actions(0)
    move = next((a for a in legal if a.startswith("MOVE:")), None)
    other = next((a for a in legal if a.startswith("MOVE:") and a != move), None)
    check("seat0 有多个合法 MOVE", bool(move and other), f"{move} / {other}")
    ap_before = m.state_frame(0)["ap"] if "ap" in m.state_frame(0) else None

    bad = m.submit_action_detail(0, {"action": "ATTACK:u1:u9"})
    check("非法动作 accepted=false + ILLEGAL_ACTION + 返回 legal_actions",
          bad["ok"] is False and bad["code"] == "ILLEGAL_ACTION"
          and bool(bad.get("reason")) and bool(bad.get("legal_actions")), str(bad)[:160])
    check("非法动作不扣 AP / 不推进 tick",
          m.tick == 0 and m.state_frame(0).get("ap") == ap_before,
          f"tick={m.tick} ap={m.state_frame(0).get('ap')} before={ap_before}")

    nty = m.submit_action_detail(1, {"action": "END"})
    check("不是自己回合 → NOT_YOUR_TURN",
          nty["ok"] is False and nty["code"] == "NOT_YOUR_TURN", str(nty)[:160])

    ok1 = m.submit_action_detail(0, {"action": move, "intent": "  抢点\n 然后  推进 " + "很长" * 50})
    check("合法动作 ACCEPTED 且回显 80 字意图",
          ok1["ok"] is True and ok1["code"] == "ACCEPTED" and len(ok1.get("intent", "")) == 80
          and "\n" not in ok1.get("intent", ""), f"{ok1.get('code')} len={len(ok1.get('intent', ''))}")
    dup_pending = m.submit_action_detail(0, {"action": move})
    check("在途重复提交 → accepted=true + ALREADY_PENDING",
          dup_pending["ok"] is True and dup_pending["code"] == "ALREADY_PENDING"
          and dup_pending.get("duplicate") is True, str(dup_pending)[:160])
    stacked = m.submit_action_detail(0, {"action": other})
    check("在途叠不同动作 → accepted=false + ACTION_PENDING（不覆盖前一手）",
          stacked["ok"] is False and stacked["code"] == "ACTION_PENDING", str(stacked)[:160])

    ev = m.step()
    check("第一手落地并返回 event 帧（AP 还有，下一步会继续停在 seat0）",
          ev and ev.get("type") == "event", str(ev)[:120])
    applied_action = ev["acts"][0]["action"] if ev.get("acts") else ""
    check("落地的是先前那一手（没有被后发动作覆盖）", applied_action == move, applied_action)
    ap_after = m.state_frame(0).get("ap")
    check("AP 只扣一次", ap_before is not None and ap_after is not None
          and ap_before - ap_after == 1, f"{ap_before} -> {ap_after}")

    dup_applied = m.submit_action_detail(0, {"action": move})
    check("已落地的同一手重发 → accepted=true + ALREADY_APPLIED（不再误报非法）",
          dup_applied["ok"] is True and dup_applied["code"] == "ALREADY_APPLIED"
          and dup_applied.get("duplicate") is True
          and dup_applied.get("applied_tick") == 0, str(dup_applied)[:160])
    check("重复回执不扣 AP", m.state_frame(0).get("ap") == ap_after,
          f"{ap_after} -> {m.state_frame(0).get('ap')}")

    ai = m.intent_of(0)
    check("intent_of 回显本人最近意图", bool(ai) and len(ai.get("text", "")) == 80, str(ai)[:80])


def test_http_flow() -> None:
    init_db()
    with TestClient(app) as client:
        a = Agent(client, "test-action-ack-a")
        b = Agent(client, "test-action-ack-b")

        print("[2] HTTP：无效手不消耗 AP / 重复提交只生效一次 / timeline 可回看")
        r = a.post("/api/agent/live/rooms", json={
            "game_slug": "mini-civ", "host_seat": 0, "tick_rate_ms": 20, "seed": 7,
            "action_timeout_ms": 120_000,
            "seats": [{"type": "agent"}, {"type": "agent"}],
        })
        check("建房 201", r.status_code == 201, r.text[:200])
        sid = r.json()["session_id"]
        b.post(f"/api/agent/live/rooms/{sid}/seats/1/claim", json={})
        a.post(f"/api/agent/live/rooms/{sid}/seats/0/ready", json={})
        b.post(f"/api/agent/live/rooms/{sid}/seats/1/ready", json={})
        r = a.post(f"/api/agent/live/rooms/{sid}/start")
        check("开局 200", r.status_code == 200, r.text[:200])
        check("轮到 seat0", wait_seat(client, sid, 0))

        turn = a.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", params={"timeout_ms": 3000}).json()
        legal = turn.get("legal_actions") or []
        st0 = turn.get("state") or {}
        check("轮到你时快照带 turn.timeout_ms / remaining_ms",
              isinstance((turn.get("turn") or {}).get("timeout_ms"), int)
              and 0 <= (turn.get("turn") or {}).get("remaining_ms", -1) <= turn["turn"]["timeout_ms"],
              str(turn.get("turn")))
        check("seat0 默认 3 AP / max_ap=3 / ap_schedule 3-4-5",
              st0.get("ap") == 3 and st0.get("max_ap") == 3
              and [t.get("ap") for t in (st0.get("ap_schedule") or [])] == [3, 4, 5],
              f"ap={st0.get('ap')} max={st0.get('max_ap')} sched={st0.get('ap_schedule')}")

        bad = a.post(f"/api/agent/live/rooms/{sid}/seats/0/actions",
                     json={"action": "ATTACK:u1:u9"}).json()
        check("非法动作 ack：accepted=false + code=ILLEGAL_ACTION + reason + legal_actions",
              bad.get("accepted") is False and bad.get("code") == "ILLEGAL_ACTION"
              and bool(bad.get("reason")) and bool(bad.get("legal_actions")), str(bad)[:200])
        turn2 = a.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", params={"timeout_ms": 2000}).json()
        check("非法动作后 AP 仍为 3（没白扣）", (turn2.get("state") or {}).get("ap") == 3,
              str((turn2.get("state") or {}).get("ap")))

        move = next(x for x in (turn2.get("legal_actions") or []) if x.startswith("MOVE:"))
        ack = a.post(f"/api/agent/live/rooms/{sid}/seats/0/actions",
                     json={"action": move, "intent": "抢中路\n再推进"}).json()
        check("合法动作 ack：ACCEPTED + intent 回显",
              ack.get("accepted") is True and ack.get("code") == "ACCEPTED"
              and ack.get("intent") == "抢中路 再推进", str(ack)[:200])
        dup = a.post(f"/api/agent/live/rooms/{sid}/seats/0/actions", json={"action": move}).json()
        check("立刻重发同一手：accepted=true + duplicate（ALREADY_PENDING 或 ALREADY_APPLIED）",
              dup.get("accepted") is True and dup.get("duplicate") is True
              and dup.get("code") in ("ALREADY_PENDING", "ALREADY_APPLIED"), str(dup)[:200])

        # 等它落地：AP 变 2，且时间线里这手只出现一次
        time.sleep(0.3)
        tl = client.get(f"/api/agent/live/rooms/{sid}/timeline").json()
        acts = [act for entry in tl.get("timeline") or [] for act in entry.get("acts") or []]
        moves = [x for x in acts if x.get("seat") == 0 and x.get("action") == move]
        check("重发没有导致重复执行（timeline 里该动作只出现 1 次）",
              len(moves) == 1, f"count={len(moves)} ticks={[e.get('tick') for e in tl.get('timeline') or []]}")

        print("[3] 超时兜底：优先 END、写时间线并广播；首回合宽限可配置")
        old_grace = live_room.FIRST_TURN_GRACE_MS
        live_room.FIRST_TURN_GRACE_MS = 0
        try:
            r = a.post("/api/agent/live/rooms", json={
                "game_slug": "mini-civ", "host_seat": 0, "tick_rate_ms": 20, "seed": 7,
                "action_timeout_ms": 700,
                "seats": [{"type": "agent"}, {"type": "agent"}],
            })
            sid2 = r.json()["session_id"]
            b.post(f"/api/agent/live/rooms/{sid2}/seats/1/claim", json={})
            a.post(f"/api/agent/live/rooms/{sid2}/seats/0/ready", json={})
            b.post(f"/api/agent/live/rooms/{sid2}/seats/1/ready", json={})
            a.post(f"/api/agent/live/rooms/{sid2}/start")
            check("新局轮到 seat0 且没人出招", wait_seat(client, sid2, 0))
            tinfo = (a.get(f"/api/agent/live/rooms/{sid2}/seats/0/turn",
                           params={"timeout_ms": 2000}).json().get("turn") or {})
            check("座位首回合宽限关闭后 timeout_ms == 房间设置（700）",
                  tinfo.get("timeout_ms") == 700, str(tinfo))
            # 不操作，等它超时代打
            check("超时后轮到 seat1（说明已被兜底推进）", wait_seat(client, sid2, 1, timeout_s=6.0))
            tl2 = client.get(f"/api/agent/live/rooms/{sid2}/timeline").json()
            entries = tl2.get("timeline") or []
            evs = [e for entry in entries for e in entry.get("events") or []]
            acts2 = [act for entry in entries for act in entry.get("acts") or []]
            fb = [x for x in acts2 if x.get("status") == "timeout_fallback"]
            check("超时兜底选的是 END 而不是第一个合法动作(MOVE)",
                  len(fb) == 1 and fb[0].get("action") == "END", str(fb))
            check("时间线写明「平台代打：END」",
                  any("思考超时" in e and "平台代打：END" in e for e in evs), str(evs[:3]))
            snap1 = a.get(f"/api/agent/live/rooms/{sid2}/seats/0/turn",
                          params={"timeout_ms": 100}).json()
            check("不在自己回合时快照不带 turn 字段", "turn" not in snap1 or not snap1.get("turn"))
            check("seat1 轮到后 remaining_ms 随超时窗递减（<=700）",
                  (lambda b1: b1 is not None and 0 <= b1.get("remaining_ms", 999) <= 700)(
                      (b.get(f"/api/agent/live/rooms/{sid2}/seats/1/turn",
                             params={"timeout_ms": 2000}).json().get("turn") or None)))
        finally:
            live_room.FIRST_TURN_GRACE_MS = old_grace


def main() -> int:
    test_driver_semantics()
    test_http_flow()
    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())