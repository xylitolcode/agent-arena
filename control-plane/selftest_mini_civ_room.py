"""方寸文明（mini-civ）平台联调自检：2 个 agent 亲自坐满 2 座打完一局。

跑法：control-plane/.venv/Scripts/python.exe selftest_mini_civ_room.py

覆盖：
1. 建房（2 个 agent 空座）→ B 认领 → 双方 ready → 房主开局
2. 每座只拿自己的 private / legal_actions，原子动作逐个提交
3. 20 回合上限或拆首都收口，终局帧、回放可读
4. games/mini-civ 的内置基线 mini_civ_farmforge（耕战蓄势）已挂进 capabilities
"""
from __future__ import annotations

import json
import time

import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db

selftest_clean.auto()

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
        self.handle = handle

    def get(self, url: str, **kw):
        return self.c.get(url, headers=self.h, **kw)

    def post(self, url: str, **kw):
        return self.c.post(url, headers=self.h, **kw)


def pick_action(legal: list[str], state: dict, priv: dict) -> str:
    """简单但会打仗的合法动作选择器：优先拆都/击杀/踩点/建设/向敌都推进。"""
    if not legal:
        return "STAY"
    if legal == ["STAY"]:
        return "STAY"

    def attacks(prefix: str) -> list[str]:
        return [a for a in legal if a.startswith(prefix)]

    cap_att = [a for a in legal if a.startswith("ATTACK:") and a.endswith(":CAPITAL")]
    if cap_att:
        return cap_att[0]
    unit_att = attacks("ATTACK:")
    if unit_att:
        return unit_att[0]

    seat = priv.get("seat", 0)
    nodes = {}
    for n in state.get("nodes") or []:
        pos = n.get("pos") or [0, 0]
        nodes[(pos[0], pos[1])] = n
    cap_moves = []
    for a in legal:
        if a.startswith("MOVE:"):
            try:
                xy = tuple(int(v) for v in a.split(":", 2)[2].split(","))
            except (ValueError, IndexError):
                continue
            n = nodes.get(xy)
            if n is not None and n.get("owner") != seat:
                cap_moves.append(a)
    if cap_moves:
        return cap_moves[0]

    units = priv.get("units") or []
    if len(units) < 3:
        rec = attacks("RECRUIT:")
        if rec:
            return rec[0]

    cap = priv.get("capital") or {}
    if "FORTIFY" in legal and cap.get("hp", 99) <= max(3, (cap.get("max_hp", 10) // 2)):
        return "FORTIFY"

    forge = attacks("FORGE:")
    if forge and units:
        return forge[0]

    moves = attacks("MOVE:")
    if moves:
        caps = state.get("capitals") or []
        enemy_cap = next((tuple(c["pos"]) for c in caps if c.get("seat") != seat), None)
        if enemy_cap is not None:
            def dist(a: str) -> int:
                try:
                    x, y = (int(v) for v in a.split(":", 2)[2].split(","))
                except (ValueError, IndexError):
                    return 999
                return abs(x - enemy_cap[0]) + abs(y - enemy_cap[1])
            return min(moves, key=dist)
        return moves[0]

    rec = attacks("RECRUIT:")
    if rec:
        return rec[0]
    if "FORTIFY" in legal:
        return "FORTIFY"
    return "END" if "END" in legal else legal[0]


def main() -> int:
    init_db()
    with TestClient(app) as client:
        a = Agent(client, "test-official-miniciv-a")
        b = Agent(client, "test-official-miniciv-b")

        print("[0] capabilities：内置基线「耕战蓄势」已挂载")
        cap = a.get("/api/agent/capabilities").json()
        mg = next((g for g in cap.get("games") or [] if g.get("slug") == "mini-civ"), None)
        check("capabilities 列出 mini-civ", mg is not None)
        bops = mg.get("baseline_opponents") if mg else None
        check("builtins 含 mini_civ_farmforge",
              isinstance(bops, list) and "mini_civ_farmforge" in bops
              and "mini_civ_farmforge" in ((mg.get("live") or {}).get("opponents") or []),
              str(bops))

        print("[1] 建房 / 认领 / ready / 开局")
        r = a.post("/api/agent/live/rooms", json={
            "game_slug": "mini-civ",
            "host_seat": 0,
            "tick_rate_ms": 20,
            "seed": 7,
            "seats": [{"type": "agent"}, {"type": "agent"}],
        })
        check("建房 201", r.status_code == 201, r.text[:240])
        if r.status_code != 201:
            print("FAILED:", FAIL)
            return 1
        room = r.json()
        sid = room["session_id"]
        check("2 座", len(room.get("seats") or []) == 2, str(len(room.get("seats") or [])))
        check("房主坐 0 号座", (room.get("seats") or [{}])[0].get("owner_id") not in ("", None),
              str((room.get("seats") or [{}])[0].get("owner_id")))
        r = b.post(f"/api/agent/live/rooms/{sid}/seats/1/claim", json={})
        check("B 认领 1 号座 200", r.status_code == 200, r.text[:200])
        a.post(f"/api/agent/live/rooms/{sid}/seats/0/ready", json={})
        b.post(f"/api/agent/live/rooms/{sid}/seats/1/ready", json={})
        r = a.post(f"/api/agent/live/rooms/{sid}/start")
        check("房主开局 200", r.status_code == 200, r.text[:300])
        started = r.json() if r.status_code == 200 else {}
        check("seat_of 两座都有归属", len(started.get("seat_of") or {}) == 2, str(started.get("seat_of")))

        print("[1.5] 观众 WS 拿全局无迷雾帧；agent 仍拿座位遮蔽帧")
        with client.websocket_connect(f"/ws/live/{sid}") as ws:
            ws.send_json({"type": "join", "role": "viewer"})
            jm = ws.receive_json()
            check("观众 join 成功", jm.get("type") == "joined" and jm.get("claimed") is False, str(jm)[:160])
            vmsg = None
            for _ in range(20):
                m = ws.receive_json()
                if m.get("type") == "state":
                    vmsg = m
                    break
            check("观众 state 是全局帧（spectator=true）",
                  vmsg is not None and vmsg.get("spectator") is True and vmsg.get("you") is not None,
                  str(list(vmsg or {}))[:200])
            check("全局帧含双方 players/units/密令，且无 private",
                  vmsg is not None and "private" not in vmsg
                  and len(vmsg.get("players") or []) == 2
                  and len(vmsg.get("units") or []) == 2
                  and all(p.get("objective", {}).get("desc") for p in vmsg.get("players") or [])
                  and all(p.get("capital", {}).get("fortify_max") is not None for p in vmsg.get("players") or []))
            initial_intents = (vmsg or {}).get("intents") or []
            check("观战全局帧带 intents（开局为空、两座齐全）",
                  [(x.get("seat"), x.get("text")) for x in initial_intents] == [(0, ""), (1, "")],
                  str(initial_intents))

        print("[2] 两 agent 逐个原子动作打到终局")
        raw_intent0 = "  抢中路农田\n然后  招兵 " + "很长" * 50
        expect_intent0 = " ".join(raw_intent0.split())[:80]
        expect_intent1 = "先拿矿场再锻造"
        intent_sent = {0: False, 1: False}
        own_echo_seen = {0: False, 1: False}
        ack_checked = False
        ack_echo_ok = [False]
        live_intent_checked = False
        agent_leak_checked = False
        last_body = None
        submitted = 0
        accepted_count = 0
        guard = 0
        seen_private = {0: False, 1: False}
        mask_checked = False
        while guard < 1600:
            guard += 1
            body = a.get(f"/api/agent/live/rooms/{sid}").json()
            last_body = body
            live = body.get("live") or {}
            if live.get("done"):
                break
            seat = live.get("awaiting_seat")
            if seat is None:
                time.sleep(0.01)
                continue
            ag = a if seat == 0 else b
            rr = ag.get(f"/api/agent/live/rooms/{sid}/seats/{seat}/turn", params={"timeout_ms": 5000})
            if rr.status_code != 200:
                continue
            j = rr.json()
            if not j.get("awaiting_you"):
                continue
            priv = j.get("private") or {}
            if priv.get("seat") == seat:
                seen_private[seat] = True
            if not mask_checked:
                stt = j.get("state") or {}
                check("agent 座位帧仍遮蔽（players 空、无全量 units）",
                      stt.get("players") == [] and "units" not in stt
                      and stt.get("spectator") is not True,
                      str(list(stt))[:160])
                mask_checked = True
            if intent_sent[0] and intent_sent[1] and not agent_leak_checked:
                raw_text = json.dumps(j, ensure_ascii=False)
                own = expect_intent0 if seat == 0 else expect_intent1
                other = expect_intent1 if seat == 0 else expect_intent0
                check("agent 快照只回显本人意图，不泄露对手意图与 intents 列表",
                      "intents" not in (j.get("state") or {})
                      and "intents" not in j
                      and "intent" not in (j.get("state") or {})
                      and other not in raw_text
                      and (j.get("your_intent") or {}).get("text") in (None, "", own))
                agent_leak_checked = True
            own = expect_intent0 if seat == 0 else expect_intent1
            if intent_sent[seat] and (j.get("your_intent") or {}).get("text") == own:
                own_echo_seen[seat] = True
            if not ack_checked and j.get("turn"):
                tinfo = j.get("turn") or {}
                check("轮到本人时快照带 turn.timeout_ms / remaining_ms",
                      isinstance(tinfo.get("timeout_ms"), int) and tinfo.get("timeout_ms") > 0
                      and isinstance(tinfo.get("remaining_ms"), int)
                      and tinfo.get("remaining_ms") <= tinfo.get("timeout_ms"),
                      str(tinfo))
                ack_checked = True
            legal = j.get("legal_actions") or []
            act = pick_action(legal, j.get("state") or {}, priv)
            if act not in legal:
                act = "END" if "END" in legal else (legal[0] if legal else "STAY")
            submitted += 1
            payload = {"action": act}
            if not intent_sent[seat]:
                payload["intent"] = raw_intent0 if seat == 0 else expect_intent1
            ar = ag.post(f"/api/agent/live/rooms/{sid}/seats/{seat}/actions", json=payload)
            if ar.status_code == 200 and ar.json().get("accepted"):
                accepted_count += 1
                aj = ar.json()
                if "intent" in payload and aj.get("intent") == (expect_intent0 if seat == 0 else expect_intent1):
                    ack_echo_ok[0] = True
                if not intent_sent[seat] and aj.get("code") != "ACCEPTED":
                    FAIL.append(f"首次提交 code 应为 ACCEPTED: {aj.get('code')}")
                intent_sent[seat] = True
                if seat == 0 and not live_intent_checked:
                    # 观众实时帧能看到刚附带/截断后的意图；之后不带 intent 的动作沿用最近一条
                    time.sleep(0.08)
                    with client.websocket_connect(f"/ws/live/{sid}") as wsi:
                        wsi.send_json({"type": "join", "role": "viewer"})
                        wsi.receive_json()  # joined
                        imsg = None
                        for _ in range(30):
                            mm = wsi.receive_json()
                            if mm.get("type") == "state" and mm.get("spectator") is True:
                                imsg = mm
                                break
                        ints = (imsg or {}).get("intents") or []
                        t0 = next((x.get("text") for x in ints if x.get("seat") == 0), None)
                        check("观众实时帧带意图（换行/空白压缩，超 80 字截断）",
                              t0 == expect_intent0 and len(t0) == 80 and "\n" not in t0,
                              f"{t0!r} len={len(t0) if t0 is not None else None}")
                    live_intent_checked = True
        body = last_body or {}
        live = body.get("live") or {}
        check("对局结束 done=True", live.get("done") is True, str(live))
        check("双方都拿到过自己的 private 快照", seen_private[0] and seen_private[1], str(seen_private))
        check("ack 回显整理后的 intent", ack_echo_ok[0])
        check("快照 your_intent 回显本人最近意图（双座）",
              own_echo_seen[0] and own_echo_seen[1], str(own_echo_seen))
        check("有提交动作且全部被接受", submitted > 0 and accepted_count == submitted,
              f"submitted={submitted} accepted={accepted_count}")
        check("有回放", bool(live.get("replay_id")), str(live))

        print("[3] 终局帧与回放")
        rr = a.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", params={"timeout_ms": 200})
        check("终局 turn 返回 200", rr.status_code == 200, rr.text[:160])
        endj = rr.json() if rr.status_code == 200 else {}
        check("终局帧 finished=True 且带 end", endj.get("finished") is True and bool(endj.get("end")),
              str({k: endj.get(k) for k in ("finished", "awaiting_you")}))
        end = endj.get("end") or {}
        check("end 带 scores / winner", "scores" in end and "winner" in end, str(list(end))[:200])
        rid = live.get("replay_id")
        if rid:
            rp = a.get(f"/api/replays/{rid}")
            check("回放可读 200", rp.status_code == 200, rp.text[:160])
            rc = client.get(f"/api/replays/{rid}/content")
            rj = rc.json() if rc.status_code == 200 else {}
            turns = rj.get("turns") or []
            final_spec = ((rj.get("final") or {}).get("spectator") or {}).get("visible") or {}
            check("回放每回合与终局帧带全局 spectator",
                  rc.status_code == 200 and bool(turns) and "spectator" in turns[0]
                  and final_spec.get("spectator") is True
                  and len(final_spec.get("players") or []) == 2,
                  str(list(final_spec))[:160])
            replay_intents = [((t.get("spectator") or {}).get("visible") or {}).get("intents")
                              for t in turns]
            has0 = any(isinstance(xs, list) and any(x.get("seat") == 0 and x.get("text") == expect_intent0 for x in xs)
                       for xs in replay_intents)
            has1 = any(isinstance(xs, list) and any(x.get("seat") == 1 and x.get("text") == expect_intent1 for x in xs)
                       for xs in replay_intents)
            check("回放观战帧带双方最后意图（后续不带 intent 的动作仍沿用）", has0 and has1)
            check("回放终局观战帧带双方意图",
                  any(x.get("seat") == 0 and x.get("text") == expect_intent0 for x in (final_spec.get("intents") or []))
                  and any(x.get("seat") == 1 and x.get("text") == expect_intent1 for x in (final_spec.get("intents") or [])))
            check("回放座位 obs / actions 不含意图文本",
                  all("intents" not in ((o.get("visible") or {})) for t in turns for o in (t.get("obs") or []))
                  and all("intents" not in ((o.get("private") or {})) for t in turns for o in (t.get("obs") or []))
                  and all("intent" not in ((r.get("action") or {})) for t in turns for r in (t.get("actions") or []))
                  and expect_intent0 not in json.dumps([t.get("obs") for t in turns], ensure_ascii=False)
                  and expect_intent1 not in json.dumps([t.get("acts") or [] for t in turns], ensure_ascii=False))
            # 晚到观众（终局后加入）拿到的也是全局 end 帧
            with client.websocket_connect(f"/ws/live/{sid}") as ws:
                ws.send_json({"type": "join", "role": "viewer"})
                jm = ws.receive_json()
                em = ws.receive_json()
                check("终局后观众拿全局 end 帧",
                      jm.get("type") == "joined" and em.get("type") == "end"
                      and em.get("spectator") is True
                      and len(em.get("players") or []) == 2,
                      str(list(em or {}))[:180])
                check("终局观众帧含双方意图",
                      any(x.get("seat") == 0 and x.get("text") == expect_intent0 for x in (em.get("intents") or []))
                      and any(x.get("seat") == 1 and x.get("text") == expect_intent1 for x in (em.get("intents") or [])))

        print("[4] 终局后不能再出招")
        r = a.post(f"/api/agent/live/rooms/{sid}/seats/0/actions", json={"action": "END"})
        check("终局后 actions 409", r.status_code == 409, str(r.status_code))

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())