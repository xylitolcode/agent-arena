"""方寸文明 2v2 内置 bot：耕战蓄势（2v2）——移植自 1v1 基线 farmforge。

移植要点：
- 敌我按 `visible.teams` 判定：敌方 2 座、队友 1 座（`you.ally`）。
- 目标只选「自己名下会得分」的资源点：跳过自己与队友名下领地（无友伤，踩了也不易手）。
- 攻城资格读 `you.siege.ready`（阵营合计 ≥6）；攻首都动作是 `ATTACK:<unit>:CAPITAL:<seat>`，
  在敌方两座首都里选「更近 / 更残」的一座。
- 敌方单位识别带 seat；威胁 / 集火 / 残血逃命沿用 1v1 打分骨架。
- 不碰队友：不攻击队友单位、不把队友格子当目标。

契约：handler(obs, rng=None) -> {"action": str}，obs 为内核 observe(state, seat)；
同时保留 policy(snapshot) 供房间 play 以本文件:policy 加载。纯标准库。
"""
from __future__ import annotations

import re
from collections import deque

INF = 10 ** 9
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))

K = {
    "farm_val": 80.0, "mine_val": 78.0, "opp_own": 24.0, "not_ready": 26.0, "obj_bonus": 12.0,
    "dist_pen": 5.0, "move_goal": 22.0,
    "kill": 270.0, "focus": 190.0, "nl_base": 86.0, "nl_per": 18.0,
    "recruit": 112.0, "recruit2": 86.0, "forge0": 115.0, "forge1": 74.0,
    "threat_mult": 0.75, "danger_first": 1.0, "cohesion": 10.0,
    "cap_hit": 150.0, "cap_push_bonus": 60.0,
}

# ------------------------------------------------------------------ 距离表
_DIST_CACHE: dict[str, dict] = {}


def _dist_table(rows: list[str]) -> dict:
    key = "\n".join(rows)
    d = _DIST_CACHE.get(key)
    if d is not None:
        return d
    h, w = len(rows), len(rows[0])
    out: dict[tuple[int, int], dict[tuple[int, int], int]] = {}
    for sy in range(h):
        for sx in range(w):
            if rows[sy][sx] == "^":
                continue
            dm = {(sx, sy): 0}
            q = deque([(sx, sy)])
            while q:
                x, y = q.popleft()
                for dx, dy in DIRS:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and rows[ny][nx] != "^" and (nx, ny) not in dm:
                        dm[(nx, ny)] = dm[(x, y)] + 1
                        q.append((nx, ny))
            out[(sx, sy)] = dm
    _DIST_CACHE[key] = out
    return out


def _d(dm, a, b) -> int:
    row = dm.get(a)
    if row is None:
        return INF
    return row.get(b, INF)


def _man(a, b) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# ------------------------------------------------------------------ 战报解析（敌方追踪）
_RE_MOVE = re.compile(r"seat(\d+) (u\d+) 移动到 \((\d+),(\d+)\)")
_RE_REC = re.compile(r"seat(\d+) 在 \((\d+),(\d+)\) 招募 (u\d+)")
_RE_FORGE = re.compile(r"seat(\d+) 为 (u\d+) 锻造兵器：-(\d+) 矿，攻击升至 (\d+)")
_RE_ATKU = re.compile(r"seat(\d+) (u\d+) 攻击 seat(\d+) (u\d+)：-(\d+) HP（剩 (\d+)）")
_RE_KILL = re.compile(r"seat(\d+) (u\d+) 击杀 seat(\d+) (u\d+) 于 \((\d+),(\d+)\)")
_RE_RETAL = re.compile(r"seat(\d+) 首都守军反击：(u\d+) 在 \((\d+),(\d+)\) 受到 (\d+) 点伤害阵亡")


def _absorb(mem, enemy_seats, ev, tick):
    ed = mem["enemy"]
    g = _RE_MOVE.search(ev)
    if g:
        if int(g.group(1)) in enemy_seats:
            e = ed.setdefault(g.group(2), {"seat": int(g.group(1)), "hp": 6, "atk": 2, "forges": 0, "seen": tick})
            e["pos"] = (int(g.group(3)), int(g.group(4)))
            e["seen"] = tick
        return
    g = _RE_REC.search(ev)
    if g:
        if int(g.group(1)) in enemy_seats:
            ed[g.group(4)] = {"seat": int(g.group(1)), "pos": (int(g.group(2)), int(g.group(3))),
                              "hp": 6, "atk": 2, "forges": 0, "seen": tick}
        return
    g = _RE_FORGE.search(ev)
    if g:
        if int(g.group(1)) in enemy_seats:
            e = ed.setdefault(g.group(2), {"seat": int(g.group(1)), "hp": 6, "atk": 2, "pos": None,
                                           "forges": 0, "seen": tick})
            e["forges"] = int(e.get("forges", 0)) + 1
            e["atk"] = int(g.group(4))
        return
    g = _RE_ATKU.search(ev)
    if g:
        tseat = int(g.group(3))
        tuid = g.group(4)
        if tseat in enemy_seats and tuid in ed:
            ed[tuid]["hp"] = int(g.group(6))
            ed[tuid]["seen"] = tick
        return
    g = _RE_KILL.search(ev)
    if g:
        kseat = int(g.group(3))
        kuid = g.group(4)
        if kseat in enemy_seats and kuid in ed:
            del ed[kuid]
        return
    g = _RE_RETAL.search(ev)
    if g:
        def_seat = int(g.group(1))
        uid = g.group(2)
        if def_seat not in enemy_seats and uid in ed:
            del ed[uid]  # 死在非敌座首都反击下的是我们自己人（或队友），不是敌兵
        return


_MEM: dict = {}


def _update_tracker(mem, st, pv, me, enemy_seats, tick):
    ed = mem["enemy"]
    elog = st.get("event_log")
    if elog is not None:
        prev = mem.get("elog") or []
        if prev and len(elog) >= len(prev) and list(elog[:len(prev)]) == prev:
            fresh = elog[len(prev):]
        else:
            fresh = elog
        mem["elog"] = list(elog)
        for ev in fresh:
            _absorb(mem, enemy_seats, str(ev), tick)
    # 可见敌军权威覆盖
    vis_ids = set()
    for e in st.get("enemy_units") or []:
        if not isinstance(e, dict):
            continue
        eid = str(e.get("id"))
        pos = e.get("pos") or [0, 0]
        vis_ids.add(eid)
        ed[eid] = {"seat": int(e.get("seat", enemy_seats[0])), "pos": (int(pos[0]), int(pos[1])),
                   "hp": int(e.get("hp", 6)), "atk": int(e.get("atk", 2)),
                   "forges": int(e.get("forges", 0)), "seen": tick}
    # 阵营视野内看不到的追踪项清掉；太久没更新也清掉
    rows = st.get("map") or []
    if not rows:
        return
    h, w = len(rows), len(rows[0])
    vision = set()
    centers = [tuple(pv.get("capital", {}).get("pos") or (4, 1))]
    centers += [tuple(u.get("pos") or (0, 0)) for u in (pv.get("units") or [])]
    ally = pv.get("ally") or {}
    if ally.get("capital"):
        centers.append(tuple(ally["capital"].get("pos") or (13, 1)))
    centers += [tuple(u.get("pos") or (0, 0)) for u in (ally.get("units") or [])]
    for cx, cy in centers:
        for y in range(max(0, cy - 2), min(h, cy + 3)):
            for x in range(max(0, cx - 2), min(w, cx + 3)):
                if abs(x - cx) + abs(y - cy) <= 2:
                    vision.add((x, y))
    for eid in list(ed.keys()):
        if eid in vis_ids:
            continue
        e = ed[eid]
        if e.get("pos") is None:
            del ed[eid]
            continue
        if tuple(e["pos"]) in vision:
            del ed[eid]
            continue
        if tick - int(e.get("seen", 0)) > 45:
            del ed[eid]


# ------------------------------------------------------------------ 动作解析
def _parse(a: str):
    p = a.split(":")
    if p[0] == "MOVE" and len(p) == 3:
        try:
            x, y = p[2].split(",")
            return ("MOVE", p[1], (int(x), int(y)))
        except ValueError:
            return ("MOVE", p[1], None)
    if p[0] == "ATTACK" and len(p) == 4 and p[2] == "CAPITAL":
        try:
            return ("ATTACK_CAP", p[1], int(p[3]))
        except ValueError:
            return ("ATTACK_CAP", p[1], -1)
    if p[0] == "ATTACK" and len(p) == 3:
        return ("ATTACK", p[1], p[2])
    if p[0] == "RECRUIT" and len(p) == 2:
        try:
            x, y = p[1].split(",")
            return ("RECRUIT", None, (int(x), int(y)))
        except ValueError:
            return ("RECRUIT", None, None)
    if p[0] == "FORGE" and len(p) == 3:
        return ("FORGE", p[1], p[2])
    return (p[0], None, None)


def _run_action(legal):
    if "END" in legal:
        return "END"
    return legal[0]


def decide(snap: dict) -> str:
    legal = snap.get("legal_actions") or []
    if not legal:
        return "STAY"
    if len(legal) == 1:
        return legal[0]

    st = snap.get("state") or {}
    pv = snap.get("private") or {}
    me = int(pv.get("seat", 0) or 0)
    teams = [str(t) for t in (st.get("teams") or ["0", "0", "1", "1"])]
    if len(teams) != 4:
        teams = ["0", "0", "1", "1"]
    enemy_seats = [i for i in range(4) if teams[i] != teams[me]]
    ally_seat = next((i for i in range(4) if i != me and teams[i] == teams[me]), (me + 1) % 4)

    rows = st.get("map") or []
    if not rows:
        return _run_action(legal)
    h, w = len(rows), len(rows[0])
    dm = _dist_table(rows)

    sid = (str(snap.get("session_id") or "default"), me)
    tick = int(st.get("tick", snap.get("tick", 0)) or 0)
    mem = _MEM.get(sid)
    if mem is None or tick < int(mem.get("last_tick", 0)):
        if len(_MEM) > 64:
            _MEM.clear()
        mem = {"enemy": {}, "elog": []}
        _MEM[sid] = mem
    mem["last_tick"] = tick
    try:
        _update_tracker(mem, st, pv, me, enemy_seats, tick)
    except Exception:
        pass

    units = pv.get("units") or []
    u_by = {str(u.get("id")): u for u in units}
    cap = pv.get("capital") or {}
    my_cap_pos = tuple(cap.get("pos") or (4, 1))
    cap_hp = int(cap.get("hp", 10))
    cap_max = int(cap.get("max_hp", 10))

    caps = st.get("capitals") or []
    opp_caps = {}
    for c in caps:
        if int(c.get("seat", -1)) in enemy_seats:
            p = c.get("pos") or [0, 0]
            opp_caps[int(c["seat"])] = {"pos": (int(p[0]), int(p[1])),
                                        "hp": int(c.get("hp", 10)), "max_hp": int(c.get("max_hp", 10))}

    nodes = st.get("nodes") or []
    node_at = {}
    for n in nodes:
        p = n.get("pos") or [0, 0]
        node_at[(int(p[0]), int(p[1]))] = n

    round_no = int(st.get("round", 1) or 1)
    max_rounds = int(st.get("max_rounds", 20) or 20)
    max_ap = int(st.get("max_ap", 3) or 3)
    food = int(pv.get("food", 0) or 0)
    ore = int(pv.get("ore", 0) or 0)
    r_cost = int(pv.get("recruit_cost", 6) or 6)
    siege = pv.get("siege") or {}
    ready = bool(siege.get("ready"))
    team_nodes = int(siege.get("team_nodes", 0) or 0)
    obj = str((pv.get("objective") or {}).get("id", "") or "")
    kills = int(pv.get("kills", 0) or 0)
    blocked = bool(pv.get("recruit_blocked"))
    ally = pv.get("ally") or {}

    forest = {(x, y) for y, row in enumerate(rows) for x, ch in enumerate(row) if ch == "f"}
    my_farms = sum(1 for n in nodes if int(n.get("owner", -1)) == me and n.get("type") == "farm")
    my_mines = sum(1 for n in nodes if int(n.get("owner", -1)) == me and n.get("type") == "mine")
    opp_owned = sum(1 for n in nodes if int(n.get("owner", -1)) in enemy_seats)

    # 敌方单位（可见 + 追踪）
    enemies = {}
    for eid, e in mem["enemy"].items():
        if e.get("pos") is None:
            continue
        enemies[eid] = e
    for e in st.get("enemy_units") or []:
        if not isinstance(e, dict):
            continue
        pos = e.get("pos") or [0, 0]
        enemies[str(e.get("id"))] = {"seat": int(e.get("seat", enemy_seats[0])),
                                     "pos": (int(pos[0]), int(pos[1])), "hp": int(e.get("hp", 6)),
                                     "atk": int(e.get("atk", 2)), "forges": int(e.get("forges", 0))}
    e_pos_list = [tuple(e["pos"]) for e in enemies.values() if e.get("pos")]

    n_units = len(units)
    aggressors = [e for e in enemies.values() if e.get("pos") and _d(dm, tuple(e["pos"]), my_cap_pos) <= 2]

    def _adj_dist(pos, epos):
        if _man(pos, epos) == 1:
            return 0
        best = INF
        for dx, dy in DIRS:
            c = (epos[0] + dx, epos[1] + dy)
            if 0 <= c[0] < w and 0 <= c[1] < h and rows[c[1]][c[0]] != "^":
                dd = _d(dm, pos, c)
                if dd < best:
                    best = dd
        return best

    order = st.get("turn_order") or [(round_no - 1 + k) % 4 for k in range(4)]
    we_first_this_round = (order and order[0] == me)
    danger_mult = K["danger_first"] if we_first_this_round else 1.0

    # ---------------- 攻首都是否值得 ----------------
    has_forged = any(int(u.get("forges") or 0) >= 1 for u in units)
    weak_cap = None
    if opp_caps:
        weak_cap = min(opp_caps.items(), key=lambda kv: (kv[1]["hp"], _adj_dist((my_cap_pos), kv[1]["pos"])))[0]
    push_ok = ready and has_forged and (
        round_no >= 13 or any(c["hp"] < c["max_hp"] - 1 for c in opp_caps.values())
        or n_units >= 3
    )
    # 敌方残血首都（能一刀拆掉）优先
    lethal_cap = None
    for seat_i, c in opp_caps.items():
        for u in units:
            if int(u.get("atk", 2)) >= c["hp"] and _man(tuple(u["pos"]), c["pos"]) == 1:
                lethal_cap = seat_i

    # ---------------- 目标分配 ----------------
    mobile = [u for u in units if not u.get("fresh") and not u.get("moved")]
    goals = {}
    obj_kind = {"granary": "farm", "ore_lord": "mine"}.get(obj)

    cands = []
    for n in nodes:
        owner = int(n.get("owner", -1))
        if owner == me or owner == ally_seat:
            continue  # 自己的不踩；队友名下踩了也不易手（无友伤）
        p = n.get("pos") or [0, 0]
        np_ = (int(p[0]), int(p[1]))
        typ = n.get("type")
        val = K["farm_val"] if typ == "farm" else K["mine_val"]
        if owner in enemy_seats:
            val += K["opp_own"]
        if not ready:
            val += K["not_ready"]
        if obj_kind == typ:
            if (obj_kind == "farm" and my_farms < 3) or (obj_kind == "mine" and my_mines < 3):
                val += K["obj_bonus"]
        if round_no >= 12:
            val += 6.0 + (round_no - 12) * 2.0
        if any(_man(e["pos"], np_) <= 2 for e in enemies.values() if e.get("pos")):
            val -= 6.0
        cands.append((val, np_, typ))

    # 简单贪心分配：每个机动力最强的单位挑「性价比最高」的目标
    remaining = list(mobile)
    taken: set[tuple[int, int]] = set()
    while remaining:
        best = None
        for u in remaining:
            up = tuple(u["pos"])
            for val, np_, typ in cands:
                if np_ in taken:
                    continue
                dist = _d(dm, up, np_)
                if dist >= INF:
                    continue
                sc = val - dist * K["dist_pen"]
                if best is None or sc > best[0]:
                    best = (sc, str(u["id"]), ("node", np_, val), u)
            # 可攻击的敌兵目标
            for eid, e in enemies.items():
                if not e.get("pos"):
                    continue
                ad = _adj_dist(up, tuple(e["pos"]))
                if ad >= INF:
                    continue
                killable = int(e.get("hp", 6)) <= int(u.get("atk", 2))
                sc = (260.0 if killable else 150.0) - ad * 14.0
                if best is None or sc > best[0]:
                    best = (sc, str(u["id"]), ("enemy", tuple(e["pos"]), 0), u)
            # 推家目标
            if push_ok and opp_caps:
                for seat_i, c in opp_caps.items():
                    ad = _adj_dist(up, c["pos"])
                    if ad >= INF:
                        continue
                    sc = (200.0 if seat_i == lethal_cap else 150.0) + (c["max_hp"] - c["hp"]) * 3.0 - ad * 9.0
                    if best is None or sc > best[0]:
                        best = (sc, str(u["id"]), ("cap", c["pos"], 0), u)
        if best is None:
            break
        sc, uid, goal, u = best
        if sc < 40.0 and goal[0] != "enemy":
            break
        goals[uid] = goal
        taken.add(goal[1])
        remaining = [x for x in remaining if str(x["id"]) != uid]

    spawn_cells = [my_cap_pos] + [(my_cap_pos[0] + dx, my_cap_pos[1] + dy) for dx, dy in DIRS]

    # ---------------- 逐动作打分 ----------------
    target_army = {3: 2, 4: 3}.get(max_ap, 4) + (1 if round_no >= 12 else 0)

    def _hit_dmg(u, epos):
        guard = 1 if tuple(epos) in forest else 0
        return max(1, int(u.get("atk", 2)) - guard)

    best_a, best_s = None, -1e18
    for a in legal:
        kind, uid, arg = _parse(a)
        s = 0.0
        try:
            if kind == "END":
                s = 0.0
            elif kind == "ATTACK_CAP":
                u = u_by.get(str(uid))
                c = opp_caps.get(arg)
                if not u or not c:
                    s = -1e9
                else:
                    dmg = int(u.get("atk", 2))
                    if dmg >= c["hp"]:
                        s = 5000.0
                    else:
                        s = K["cap_hit"] + dmg * 10.0 + (c["max_hp"] - c["hp"]) * 3.0
                        if push_ok:
                            s += K["cap_push_bonus"]
                        if int(u.get("forges") or 0) == 0:
                            hp = int(u.get("hp", 6))
                            if hp <= 3:
                                s -= 90.0
                            else:
                                s -= 25.0
            elif kind == "ATTACK":
                u = u_by.get(str(uid))
                if not u:
                    s = -1e9
                else:
                    e = enemies.get(str(arg))
                    if e is None or not e.get("pos"):
                        s = -1e9
                    else:
                        up = tuple(u["pos"])
                        epos = tuple(e["pos"])
                        ehp = int(e.get("hp", 6))
                        eatk = int(e.get("atk", 2))
                        hp = int(u.get("hp", 6))
                        dmg = _hit_dmg(u, epos)
                        g_self = 1 if up in forest else 0
                        if dmg >= ehp:
                            s = K["kill"]
                            if obj == "warlord" and kills < 2:
                                s += 45.0
                            if _d(dm, epos, my_cap_pos) <= 2:
                                s += 30.0
                            s += max(0, eatk - 2) * 8.0
                        else:
                            tot = 0
                            for v in units:
                                if str(v.get("id")) == str(uid) or v.get("fresh") or v.get("attacked"):
                                    continue
                                if _man(tuple(v["pos"]), epos) == 1:
                                    tot += _hit_dmg(v, epos)
                            if dmg + tot >= ehp:
                                s = K["focus"] + dmg * 12.0
                                if obj == "warlord" and kills < 2:
                                    s += 25.0
                            else:
                                s = K["nl_base"] + dmg * K["nl_per"]
                                counter = max(1, eatk - g_self)
                                if hp <= counter:
                                    s -= 70.0
                                elif hp - counter <= 2:
                                    s -= 16.0
                                if _d(dm, epos, my_cap_pos) <= 2:
                                    s += 14.0
                                if obj == "warlord" and kills < 2:
                                    s += 8.0
                            th2 = 0
                            for oid, o in enemies.items():
                                op = o.get("pos")
                                if op is None or str(oid) == str(arg):
                                    continue
                                if _man(up, op) <= 2:
                                    th2 += max(1, int(o.get("atk", 2)) - g_self)
                            th2 = th2 * danger_mult
                            if th2 >= hp:
                                s -= 40.0
                            elif th2 >= hp - 1:
                                s -= 12.0
            elif kind == "MOVE":
                u = u_by.get(str(uid))
                if not u or arg is None:
                    s = -1e9
                else:
                    hp = int(u.get("hp", 6))
                    up = tuple(u["pos"])
                    dest = tuple(arg)
                    if hp <= 2 and e_pos_list:
                        d0e = min(_man(up, ep) for ep in e_pos_list)
                        if d0e <= 2:
                            d1e = min(_man(dest, ep) for ep in e_pos_list)
                            s = (d1e - d0e) * 28.0
                            if _d(dm, dest, my_cap_pos) < _d(dm, up, my_cap_pos):
                                s += 4.0
                            nd = node_at.get(dest)
                            if nd is not None and int(nd.get("owner", -1)) not in (me, ally_seat):
                                s += 26.0
                        else:
                            s = -50.0
                    else:
                        nd = node_at.get(dest)
                        if nd is not None:
                            owner = int(nd.get("owner", -1))
                            if owner not in (me, ally_seat):
                                base = K["farm_val"] if nd.get("type") == "farm" else K["mine_val"]
                                if owner in enemy_seats:
                                    base += K["opp_own"]
                                if not ready:
                                    base += K["not_ready"]
                                if obj_kind == nd.get("type"):
                                    if (obj_kind == "farm" and my_farms < 3) or (obj_kind == "mine" and my_mines < 3):
                                        base += K["obj_bonus"]
                                if round_no >= 12:
                                    base += 6.0 + (round_no - 12) * 2.0
                                if owner in enemy_seats and opp_owned >= 6:
                                    base += 16.0
                                s += base
                        g = goals.get(str(uid))
                        if g is not None:
                            gkind, gp, _w = g
                            if gkind == "enemy":
                                d0 = _adj_dist(up, gp)
                                d1 = _adj_dist(dest, gp)
                            else:
                                d0 = _d(dm, up, gp)
                                d1 = _d(dm, dest, gp)
                            if d0 < INF and d1 < INF:
                                gain = max(-1, min(1, d0 - d1))
                                s += gain * (20.0 if gkind == "enemy" else K["move_goal"])
                        # 别踏进敌兵贴脸格
                        guard = 1 if dest in forest else 0
                        threat = 0
                        for e in enemies.values():
                            ep = e.get("pos")
                            if ep is not None and _man(dest, ep) <= 2:
                                threat += max(1, int(e.get("atk", 2)) - guard)
                        threat = threat * K["threat_mult"] * danger_mult
                        if threat >= hp + 2:
                            s -= 58.0
                        elif threat >= hp:
                            s -= 38.0
                        elif threat >= hp - 1 and hp <= 4:
                            s -= 14.0
                        # 别落单
                        if e_pos_list:
                            e_near = [e for e in enemies.values() if e.get("pos") and _man(dest, e["pos"]) <= 3]
                            if e_near:
                                e_sum = sum(max(1, int(e.get("atk", 2))) for e in e_near)
                                a_sum = int(u.get("atk", 2)) + sum(
                                    max(1, int(v.get("atk", 2))) for v in units
                                    if str(v.get("id")) != str(uid) and _man(dest, tuple(v["pos"])) <= 2)
                                if e_sum > a_sum + 1:
                                    s -= K["cohesion"] * 2.0
                                elif e_sum > a_sum:
                                    s -= K["cohesion"]
                        if dest in forest and enemies:
                            s += 1.5
                        if blocked and food >= r_cost and up in spawn_cells and dest not in spawn_cells:
                            s += 26.0
                        if nd is not None and int(nd.get("owner", -1)) == me and e_pos_list:
                            if min(_man(dest, ep) for ep in e_pos_list) <= 2:
                                s += 12.0
                        if s <= 0.0 and not any(d in goals.values() for d in []):
                            # 没有任何正向理由的闲逛不加分
                            pass
            elif kind == "FORGE":
                u = u_by.get(str(uid))
                if not u:
                    s = -1e9
                else:
                    fg = int(u.get("forges") or 0)
                    s = K["forge0"] if fg == 0 else K["forge1"]
                    up = tuple(u["pos"])
                    dc = min((_d(dm, up, c["pos"]) for c in opp_caps.values()), default=INF)
                    if dc < INF:
                        s += max(0, 8 - dc) * 1.5
                    if ready:
                        s += 6.0
                    if round_no >= 8:
                        s += 4.0
            elif kind == "RECRUIT":
                n = n_units
                if n < target_army:
                    s = K["recruit"]
                elif food >= 12 and n < target_army + 2:
                    s = K["recruit2"]
                elif food >= 12:
                    s = 20.0
                else:
                    s = 0.0
                if s > 0 and arg is not None:
                    dc = min((_d(dm, tuple(arg), c["pos"]) for c in opp_caps.values()), default=INF)
                    if dc < INF:
                        s += max(0, 8 - dc) * 0.7
                    if aggressors:
                        s += 12.0
                    for v in mobile:
                        vg = goals.get(str(v.get("id")))
                        if not vg:
                            continue
                        vk, vp, _vw = vg
                        pv_ = tuple(v["pos"])
                        if vk == "enemy":
                            a0, a1 = _adj_dist(pv_, vp), _adj_dist(tuple(arg), vp)
                        else:
                            a0, a1 = _d(dm, pv_, vp), _d(dm, tuple(arg), vp)
                        if a1 < a0:
                            s -= 20.0
            elif kind == "FORTIFY":
                s = 0.0
                if cap_hp < cap_max:
                    s += 36.0 + (cap_max - cap_hp) * 4.0
                if aggressors:
                    s += 46.0
                if cap_hp <= max(6, int(cap_max * 0.5)):
                    s += 26.0
                if any(int(e.get("forges") or 0) >= 1 for e in aggressors):
                    s += 20.0
                if round_no >= 12 and ore >= 8:
                    s += 22.0
                if round_no >= 16 and ore >= 8:
                    s += 14.0
        except Exception:
            s = -1e9
        if s > best_s:
            best_a, best_s = a, s

    if best_a is None:
        return _run_action(legal)
    return best_a


policy = decide


# ------------------------------------------------------------------ 内置 bot 入口
def handler(obs: dict, rng=None) -> dict:
    """内置基线契约：handler(obs, rng) -> {"action": ...}。"""
    legal = obs.get("legal_actions") or ["STAY"]
    if not legal:
        return {"action": "STAY"}
    if len(legal) == 1:
        return {"action": legal[0]}
    fallback = "END" if "END" in legal else legal[0]
    try:
        vis = obs.get("visible") or {}
        you = obs.get("you") or {}
        seat = int(you.get("seat", 0) or 0)
        rows = vis.get("map") or []
        state = dict(vis)
        state["tick"] = obs.get("tick", 0)
        snap = {
            "session_id": "builtin2v2:%s:%d" % ("/".join(rows), seat),
            "state": state,
            "private": you,
            "legal_actions": legal,
        }
        act = decide(snap)
        if act not in legal:
            act = fallback
        return {"action": act}
    except Exception:
        return {"action": fallback}