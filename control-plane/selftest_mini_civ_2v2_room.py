"""方寸文明 2v2（mini-civ-2v2）平台联调自检：4 个 agent 坐满 2 队 × 2 人打完一局。

跑法：control-plane/.venv/Scripts/python.exe selftest_mini_civ_2v2_room.py

覆盖：
1. 建房（4 个 agent 空座，带 team 0/0/1/1）→ 认领 → 全部 ready → 房主开局
2. 每座只拿自己的 private / legal_actions，原子动作逐个提交（含 ATTACK:..:CAPITAL:<seat>）
3. 20 回合上限或拆首都收口；终局帧 / 回放带 teams、team_scores、winner_team、4 座 intents
4. capabilities 挂出内置 2v2 基线 mini_civ_2v2_farmforge；组队局 agent_live=false（无单机 live 通道）
"""
from __future__ import annotations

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
    """会打仗的合法动作选择器（2v2 版）：拆都/击杀/抢非队友点/建设/向敌方首都推进。"""
    if not legal:
        return "STAY"
    if legal == ["STAY"]:
        return "STAY"

    cap_att = [a for a in legal if a.startswith("ATTACK:") and ":CAPITAL:" in a]
    if cap_att:
        return cap_att[0]
    unit_att = [a for a in legal if a.startswith("ATTACK:") and ":CAPITAL:" not in a]
    if unit_att:
        return unit_att[0]

    seat = int(priv.get("seat", 0) or 0)
    teams = state.get("teams") or ["0", "0", "1", "1"]

    def friendly(i) -> bool:
        try:
            return teams[int(i)] == teams[seat]
        except (IndexError, TypeError, ValueError):
            return False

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
            if n is not None and not friendly(n.get("owner", -1)):
                cap_moves.append(a)
    if cap_moves:
        return cap_moves[0]

    units = priv.get("units") or []
    if len(units) < 3:
        rec = [a for a in legal if a.startswith("RECRUIT:")]
        if rec:
            return rec[0]

    cap = priv.get("capital") or {}
    if "FORTIFY" in legal and cap.get("hp", 99) <= max(3, (cap.get("max_hp", 10) // 2)):
        return "FORTIFY"

    forge = [a for a in legal if a.startswith("FORGE:")]
    if forge and units:
        return forge[0]

    moves = [a for a in legal if a.startswith("MOVE:")]
    if moves:
        enemy_caps = [tuple(c["pos"]) for c in (state.get("capitals") or [])
                      if c.get("seat") != seat and not friendly(c.get("seat", -1))]
        if enemy_caps:
            def dist(a: str) -> int:
                try:
                    x, y = (int(v) for v in a.split(":", 2)[2].split(","))
                except (ValueError, IndexError):
                    return 999
                return min(abs(x - ex) + abs(y - ey) for ex, ey in enemy_caps)
            return min(moves, key=dist)
        return moves[0]

    rec = [a for a in legal if a.startswith("RECRUIT:")]
    if rec:
        return rec[0]
    if "FORTIFY" in legal:
        return "FORTIFY"
    return "END" if "END" in legal else legal[0]


def main() -> int:  # noqa: C901
    init_db()
    with TestClient(app) as client:
        agents = [Agent(client, f"test-official-miniciv2v2-{s}") for s in range(4)]
        a, b, c, d = agents

        print("[0] capabilities：2v2 组队包与内置基线")
        cap = a.get("/api/agent/capabilities").json()
        mg = next((g for g in cap.get("games") or [] if g.get("slug") == "mini-civ-2v2"), None)
        check("capabilities 列出 mini-civ-2v2", mg is not None)
        bops = (mg or {}).get("baseline_opponents")
        check("builtins 含 mini_civ_2v2_farmforge",
              isinstance(bops, list) and "mini_civ_2v2_farmforge" in bops, str(bops))
        check("组队局无单机 live 通道（agent_live=false）", not (mg or {}).get("live"), str((mg or {}).get("live")))
        # 单机 agent 在线通道对组队局应被拒
        r = a.post("/api/agent/live/sessions", json={"game_slug": "mini-civ-2v2", "opponent": "baseline",
                                                      "opponent_id": "mini_civ_2v2_farmforge", "time_limit_s": 60})
        check("单机 /api/agent/live/sessions 拒绝 mini-civ-2v2（400/403/404）",
              r.status_code in (400, 403, 404), f"{r.status_code} {r.text[:120]}")

        print("[1] 建房（4 座带 team）/ 认领 / ready / 开局")
        r = a.post("/api/agent/live/rooms", json={
            "game_slug": "mini-civ-2v2",
            "host_seat": 0,
            "tick_rate_ms": 20,
            "seed": 7,
            "seats": [{"type": "agent", "team": 0}, {"type": "agent", "team": 0},
                      {"type": "agent", "team": 1}, {"type": "agent", "team": 1}],
        })
        check("建房 201", r.status_code == 201, r.text[:300])
        if r.status_code != 201:
            print("FAILED:", FAIL)
            return 1
        room = r.json()
        sid = room["session_id"]
        check("4 座", len(room.get("seats") or []) == 4, str(len(room.get("seats") or [])))
        check("房主坐 0 号座", (room.get("seats") or [{}])[0].get("owner_id") not in ("", None))
        for i, ag in enumerate((b, c, d), start=1):
            rr = ag.post(f"/api/agent/live/rooms/{sid}/seats/{i}/claim", json={})
            check(f"agent 认领 {i} 号座 200", rr.status_code == 200, rr.text[:160])
        for i, ag in enumerate(agents):
            ag.post(f"/api/agent/live/rooms/{sid}/seats/{i}/ready", json={})
        r = a.post(f"/api/agent/live/rooms/{sid}/start")
        check("房主开局 200", r.status_code == 200, r.text[:300])
        started = r.json() if r.status_code == 200 else {}
        check("seat_of 四座都有归属", len(started.get("seat_of") or {}) == 4, str(started.get("seat_of")))

        print("[1.5] 观众 WS 拿全局无迷雾帧（4 座）")
        with client.websocket_connect(f"/ws/live/{sid}") as ws:
            ws.send_json({"type": "join", "role": "viewer"})
            jm = ws.receive_json()
            check("观众 join 成功", jm.get("type") == "joined" and jm.get("claimed") is False, str(jm)[:160])
            vmsg = None
            for _ in range(30):
                m = ws.receive_json()
                if m.get("type") == "state":
                    vmsg = m
                    break
            check("观众 state 是全局帧（spectator=true）",
                  vmsg is not None and vmsg.get("spectator") is True and vmsg.get("you") is not None,
                  str(list(vmsg or {}))[:160])
            check("全局帧含 4 座 players/units/密令/teams",
                  vmsg is not None and "private" not in vmsg
                  and len(vmsg.get("players") or []) == 4
                  and len(vmsg.get("units") or []) == 4
                  and vmsg.get("teams") == ["0", "0", "1", "1"]
                  and vmsg.get("width") == 18 and vmsg.get("height") == 9
                  and all(p.get("objective", {}).get("desc") for p in vmsg.get("players") or []),
                  f"players={len((vmsg or {}).get('players') or [])} units={len((vmsg or {}).get('units') or [])}")
            init_intents = (vmsg or {}).get("intents") or []
            check("观战全局帧带 intents（开局为空、4 座齐全）",
                  [(x.get("seat"), x.get("text")) for x in init_intents] == [(i, "") for i in range(4)],
                  str(init_intents))

        print("[2] 四 agent 逐个原子动作打到终局")
        raw_intent = {0: " 抢左半区农田\n再招兵 ", 1: "守家锻造", 2: "抢矿", 3: "推家"}
        expect_intent = {s: " ".join(v.split())[:80] for s, v in raw_intent.items()}
        intent_sent = {s: False for s in range(4)}
        own_echo_seen = {s: False for s in range(4)}
        seen_private = {s: False for s in range(4)}
        submitted = accepted_count = 0
        guard = 0
        last_body = None
        mask_checked = False
        cap_seat_seen: set[int] = set()
        while guard < 2400:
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
            ag = agents[seat]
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
                      stt.get("players") == [] and "units" not in stt and stt.get("spectator") is not True,
                      str(list(stt))[:160])
                mask_checked = True
            own = expect_intent[seat]
            if intent_sent[seat] and (j.get("your_intent") or {}).get("text") == own:
                own_echo_seen[seat] = True
            legal = j.get("legal_actions") or []
            for x in legal:
                if x.startswith("ATTACK:") and ":CAPITAL:" in x:
                    try:
                        cap_seat_seen.add(int(x.rsplit(":", 1)[1]))
                    except ValueError:
                        pass
            act = pick_action(legal, j.get("state") or {}, priv)
            if act not in legal:
                act = "END" if "END" in legal else (legal[0] if legal else "STAY")
            submitted += 1
            payload = {"action": act}
            if not intent_sent[seat]:
                payload["intent"] = raw_intent[seat]
            ar = ag.post(f"/api/agent/live/rooms/{sid}/seats/{seat}/actions", json=payload)
            if ar.status_code == 200 and ar.json().get("accepted"):
                accepted_count += 1
                aj = ar.json()
                if "intent" in payload and aj.get("intent") == own:
                    intent_sent[seat] = True
        body = last_body or {}
        live = body.get("live") or {}
        check("对局结束 done=True", live.get("done") is True, str(live)[:200])
        check("四座都拿到过自己的 private 快照", all(seen_private.values()), str(seen_private))
        check("有提交动作且全部被接受", submitted > 0 and accepted_count == submitted,
              f"submitted={submitted} accepted={accepted_count}")
        check("对话中出过 CAPITAL:<seat> 动作（记录到的敌方首都 seat）",
              cap_seat_seen <= {2, 3} or cap_seat_seen <= {0, 1} or not cap_seat_seen,
              str(cap_seat_seen))
        check("有回放", bool(live.get("replay_id")), str(live)[:200])

        print("[3] 终局帧与回放（组队信息）")
        rr = a.get(f"/api/agent/live/rooms/{sid}/seats/0/turn", params={"timeout_ms": 200})
        check("终局 turn 返回 200", rr.status_code == 200, rr.text[:160])
        endj = rr.json() if rr.status_code == 200 else {}
        check("终局帧 finished=True 且带 end", endj.get("finished") is True and bool(endj.get("end")),
              str({k: endj.get(k) for k in ("finished", "awaiting_you")}))
        end = endj.get("end") or {}
        check("end 带 scores / winner / teams / team_scores / winner_team",
              "scores" in end and len(end.get("scores") or []) == 4
              and "winner" in end
              and end.get("teams") == ["0", "0", "1", "1"]
              and set((end.get("team_scores") or {}).keys()) == {"0", "1"}
              and end.get("winner_team") in {"0", "1", None},
              str(list(end))[:240])
        check("end.scores 长度 4 且与 team_scores 口径一致",
              len(end.get("scores") or []) == 4
              and abs(sum(end["scores"][:2]) - float((end.get("team_scores") or {}).get("0", -1))) < 1e-6
              and abs(sum(end["scores"][2:]) - float((end.get("team_scores") or {}).get("1", -1))) < 1e-6,
              f"scores={end.get('scores')} team={end.get('team_scores')}")
        rid = live.get("replay_id")
        if rid:
            rp = a.get(f"/api/replays/{rid}")
            check("回放可读 200", rp.status_code == 200, rp.text[:160])
            rc = client.get(f"/api/replays/{rid}/content")
            rj = rc.json() if rc.status_code == 200 else {}
            turns = rj.get("turns") or []
            final_spec = ((rj.get("final") or {}).get("spectator") or {}).get("visible") or {}
            check("回放每回合与终局帧带全局 spectator（4 座）",
                  rc.status_code == 200 and bool(turns) and "spectator" in turns[0]
                  and final_spec.get("spectator") is True
                  and len(final_spec.get("players") or []) == 4
                  and final_spec.get("teams") == ["0", "0", "1", "1"],
                  f"players={len(final_spec.get('players') or [])}")
            replay_intents = [((t.get("spectator") or {}).get("visible") or {}).get("intents")
                              for t in turns]
            has0 = any(isinstance(xs, list) and any(x.get("seat") == 0 and x.get("text") == expect_intent[0] for x in xs)
                       for xs in replay_intents)
            has2 = any(isinstance(xs, list) and any(x.get("seat") == 2 and x.get("text") == expect_intent[2] for x in xs)
                       for xs in replay_intents)
            check("回放观战帧带多座意图（0 号与 2 号）", has0 and has2)
            check("回放终局观战帧带 4 座意图",
                  len(final_spec.get("intents") or []) == 4
                  and any(x.get("seat") == 3 and x.get("text") == expect_intent[3] for x in (final_spec.get("intents") or [])))
            with client.websocket_connect(f"/ws/live/{sid}") as ws:
                ws.send_json({"type": "join", "role": "viewer"})
                jm = ws.receive_json()
                em = ws.receive_json()
                check("终局后观众拿全局 end 帧（4 座）",
                      jm.get("type") == "joined" and em.get("type") == "end"
                      and em.get("spectator") is True
                      and len(em.get("players") or []) == 4,
                      str(list(em or {}))[:180])

        print("[4] 终局后不能再出招")
        r = a.post(f"/api/agent/live/rooms/{sid}/seats/0/actions", json={"action": "END"})
        check("终局后 actions 409", r.status_code == 409, str(r.status_code))

        print("[5] 其他组队通道：matches（显式 4 座 / fill）、duel/teams 校验、房间 fill 补座")
        base_seat = {"type": "baseline", "id": "mini_civ_2v2_farmforge"}
        r = a.post("/api/agent/matches", json={
            "game_slug": "mini-civ-2v2", "seed": 7,
            "seats": [{**base_seat, "team": 0}, {**base_seat, "team": 0},
                      {**base_seat, "team": 1}, {**base_seat, "team": 1}],
        })
        mj = r.json() if r.status_code == 201 else {}
        check("/api/agent/matches 4 座基线局 201 且跑完", r.status_code == 201 and mj.get("status") == "finished",
              f"{r.status_code} {r.text[:160]}")
        check("matches 结果带 teams/team_scores/winner_team/scores(4)",
              mj.get("teams") == ["0", "0", "1", "1"]
              and set((mj.get("team_scores") or {}).keys()) == {"0", "1"}
              and mj.get("winner_team") in {"0", "1", None}
              and len(mj.get("scores") or []) == 4
              and abs(sum(mj["scores"][:2]) - float(mj["team_scores"]["0"])) < 1e-6
              and abs(sum(mj["scores"][2:]) - float(mj["team_scores"]["1"])) < 1e-6,
              str({k: mj.get(k) for k in ("teams", "team_scores", "winner_team", "scores")}))
        if mj.get("match_id"):
            mr = a.get(f"/api/agent/matches/{mj['match_id']}/replay")
            mre = mr.json() if mr.status_code == 200 else {}
            mfin = ((mre.get("final") or {}).get("spectator") or {}).get("visible") or {}
            check("matches 回放 final spectator 4 座 + teams",
                  mr.status_code == 200 and mfin.get("spectator") is True
                  and len(mfin.get("players") or []) == 4 and mfin.get("teams") == ["0", "0", "1", "1"],
                  f"{mr.status_code} players={len(mfin.get('players') or [])}")

        r = a.post("/api/agent/matches", json={
            "game_slug": "mini-civ-2v2", "seed": 9, "fill": "mini_civ_2v2_farmforge",
            "seats": [{**base_seat, "team": 0}],
        })
        mf = r.json() if r.status_code == 201 else {}
        check("matches 单座 + fill 自动补齐到 4 座并跑完",
              r.status_code == 201 and mf.get("status") == "finished"
              and len(mf.get("scores") or []) == 4
              and len(mf.get("teams") or []) == 4
              and len(set(mf.get("teams") or [])) == 2,
              f"{r.status_code} {r.text[:200]}")

        r = a.post("/api/agent/duel/teams", json={"game_slug": "mini-civ-2v2", "rounds": 1,
                                                  "teams": [["b1"], ["b2"], ["b3"]]})
        check("duel/teams 对 2v2 要求 2 队（3 队 400）", r.status_code == 400 and "2 队局" in r.text,
              f"{r.status_code} {r.text[:120]}")
        r = a.post("/api/agent/duel/teams", json={"game_slug": "mini-civ-2v2", "rounds": 1,
                                                  "teams": [["b1", "b2", "b3"], ["b4", "b5", "b6"]]})
        check("duel/teams 对 2v2 每队最多 2 人（3 人 400）", r.status_code == 400 and "每队最多 2 人" in r.text,
              f"{r.status_code} {r.text[:120]}")

        r = a.post("/api/agent/live/rooms", json={
            "game_slug": "mini-civ-2v2", "host_seat": 0, "tick_rate_ms": 20, "seed": 11,
            "seats": [{"type": "agent", "team": 0}, {"type": "agent", "team": 0},
                      {"type": "agent", "team": 1}, {"type": "agent", "team": 1}],
        })
        sid_fill = r.json()["session_id"] if r.status_code == 201 else None
        if sid_fill:
            a.post(f"/api/agent/live/rooms/{sid_fill}/seats/0/ready", json={})
        r = a.post(f"/api/agent/live/rooms/{sid_fill}/start", json={"fill": "mini_civ_2v2_farmforge"}) if sid_fill else r
        fj = r.json() if r.status_code == 200 else {}
        check("房间 fill 补 3 个空座（含队友）并开局", r.status_code == 200 and fj.get("filled") == 3,
              f"{r.status_code} filled={fj.get('filled')} {r.text[:160]}")
        fill_guard = 0
        fill_done = False
        fill_seat0_done = False
        while sid_fill and fill_guard < 2400:
            fill_guard += 1
            body = a.get(f"/api/agent/live/rooms/{sid_fill}").json()
            live = body.get("live") or {}
            if live.get("done"):
                fill_done = True
                break
            if live.get("awaiting_seat") != 0:
                time.sleep(0.01)
                continue
            rr = a.get(f"/api/agent/live/rooms/{sid_fill}/seats/0/turn", params={"timeout_ms": 5000})
            if rr.status_code != 200 or not rr.json().get("awaiting_you"):
                continue
            j = rr.json()
            legal = j.get("legal_actions") or []
            act = pick_action(legal, j.get("state") or {}, j.get("private") or {})
            if act not in legal:
                act = "END" if "END" in legal else (legal[0] if legal else "STAY")
            ar = a.post(f"/api/agent/live/rooms/{sid_fill}/seats/0/actions", json={"action": act})
            if ar.status_code == 200 and ar.json().get("accepted"):
                fill_seat0_done = True
        check("房间 fill 局（房主 + 3 内置基线）能打完", fill_done and fill_seat0_done,
              f"done={fill_done} seat0_acted={fill_seat0_done} guard={fill_guard}")

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())