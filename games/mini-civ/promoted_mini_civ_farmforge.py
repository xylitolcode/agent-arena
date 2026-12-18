"""方寸文明（mini-civ）内置 bot：耕战蓄势（farmforge）。

转正时间：2026-12-17，来源：豆包工作/DeepSeek-V4.1-Flash 的本地自研 policy
（agents/豆包工作-DeepSeek-V4.1-Flash/mini_civ_bot.py），未上过平台天梯，直接转内置。
本地对练成绩：对旧策略 120 局 101 胜（双座位），对 rush/balanced/turtle 三档基线各 39~40/40。

策略画像（为什么叫耕战蓄势）：
- 耕：先算经济账。无主/敌方农田矿场按价值（80/78）+ 距离代价做匈牙利式贪心分配，
  密令对应资源点额外加权，前 11 回合几乎不主动碰对方首都。
- 战：兵先锻造再出门（首锻 115 分 > 招募 112 分）；集火可斩杀目标 190 分、
  击杀 270 分；被打残（≤2 血）会脱离接敌。
- 蓄势：兵数目标跟着 AP 档位走（2→3→4→5），粮 ≥12 才多招；城防只在受损/有敌逼城/
  后期矿多时才修；对敌首都只在「有领地点数 + 至少一把锻过的刀 + 已见血或到后期或
  兵力占优」时才压上（push_ok 闸门）。
- 收口：绝大多数胜局靠 20 回合文明分（节点×3 + 存活单位×2 + 密令），很少靠拆家。
- 守：敌兵进首都 2 格内立刻回防拦截；移动时按「下回合可能被几只围殴」扣分。

契约：handler(obs, rng=None) -> {"action": str}，obs 是内核 observe(state, seat)
（tick / you / visible / legal_actions；没有 live 的快照外壳与 timeline）。
同时保留 policy(snapshot) 入口，可被 arena.py room play 以本文件:policy 加载。

纯标准库，无外部依赖、无文件/网络 IO。内存态（敌方单位追踪 + 已处理战报去重）
按 (地图指纹, seat) 维护，tick 回退视为新一局自动重置。
"""
from collections import deque
import json as _json
import os
import re

_DEBUG = bool(os.environ.get("MINICIV_DEBUG"))

# 可调参数（默认值即正式配置；本地调参时可用环境变量 MINICIV_TUNE 覆盖）
_TUNE = {
    "danger_first": 1.0,   # 先手时对面会连动，危险系数
    "obj_bonus": 12.0,
    "dist_pen": 10.0,
    "nl_base": 86.0, "nl_per": 18.0,
    "kill": 270.0, "focus": 190.0,
    "recruit": 112.0, "recruit2": 86.0,
    "forge0": 115.0, "forge1": 74.0,
    "move_goal": 22.0,
    "farm_val": 80.0, "mine_val": 78.0,
    "not_ready": 26.0, "opp_own": 24.0,
    "threat_mult": 0.75,
    "cohesion": 0.0,
}
try:
    _TUNE.update(_json.loads(os.environ.get("MINICIV_TUNE") or "{}"))
except Exception:
    pass
K = _TUNE

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = 9999

# ------------------------------------------------------------------ 距离表
_DIST_CACHE = {}


def _dist_table(rows):
    key = "\n".join(rows)
    d = _DIST_CACHE.get(key)
    if d is not None:
        return d
    n = len(rows)
    out = {}
    for sy in range(n):
        for sx in range(n):
            if rows[sy][sx] == "^":
                continue
            dm = {(sx, sy): 0}
            q = deque([(sx, sy)])
            while q:
                x, y = q.popleft()
                for dx, dy in DIRS:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < n and 0 <= ny < n and rows[ny][nx] != "^" and (nx, ny) not in dm:
                        dm[(nx, ny)] = dm[(x, y)] + 1
                        q.append((nx, ny))
            out[(sx, sy)] = dm
    _DIST_CACHE[key] = out
    return out


def _d(dm, a, b):
    row = dm.get(a)
    if row is None:
        return INF
    return row.get(b, INF)


def _man(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


# ------------------------------------------------------------------ 战报解析
_RE_MOVE = re.compile(r"seat(\d+) (u\d+) 移动到 \((\d+),(\d+)\)")
_RE_REC = re.compile(r"seat(\d+) 在 \((\d+),(\d+)\) 招募 (u\d+)")
_RE_FORGE = re.compile(r"seat(\d+) 为 (u\d+) 锻造兵器：-\d+ 矿，攻击升至 (\d+)")
_RE_ATKU = re.compile(r"seat(\d+) (u\d+) 攻击 seat(\d+) (u\d+)：-(\d+) HP（剩 (\d+)）")
_RE_KILL = re.compile(r"seat(\d+) (u\d+) 击杀 seat(\d+) (u\d+) 于 \((\d+),(\d+)\)")
_RE_RETAL = re.compile(r"seat(\d+) 首都守军反击：(u\d+) 在 \((\d+),(\d+)\) 受到 (\d+) 点伤害阵亡")


def _absorb(mem, opp, me, ev, tick):
    """从一条叙事事件里更新敌方追踪表。"""
    ed = mem["enemy"]
    g = _RE_MOVE.search(ev)
    if g:
        if int(g.group(1)) == opp:
            uid = g.group(2)
            e = ed.setdefault(uid, {"hp": 6, "atk": 2, "forges": 0, "seen": tick})
            e["pos"] = (int(g.group(3)), int(g.group(4)))
            e["seen"] = tick
        return
    g = _RE_REC.search(ev)
    if g:
        if int(g.group(1)) == opp:
            uid = g.group(4)
            ed[uid] = {"pos": (int(g.group(2)), int(g.group(3))),
                       "hp": 6, "atk": 2, "forges": 0, "seen": tick}
        return
    g = _RE_FORGE.search(ev)
    if g:
        if int(g.group(1)) == opp:
            uid = g.group(2)
            e = ed.setdefault(uid, {"hp": 6, "atk": 2, "pos": None, "forges": 0, "seen": tick})
            e["forges"] = int(e.get("forges", 0)) + 1
            e["atk"] = int(g.group(3))
        return
    g = _RE_ATKU.search(ev)
    if g:
        tseat = int(g.group(3))
        tuid = g.group(4)
        rem = int(g.group(6))
        if tseat == opp and tuid in ed:
            ed[tuid]["hp"] = rem
            ed[tuid]["seen"] = tick
        return
    g = _RE_KILL.search(ev)
    if g:
        kseat = int(g.group(3))
        kuid = g.group(4)
        if kseat == opp and kuid in ed:
            del ed[kuid]
        return
    g = _RE_RETAL.search(ev)
    if g:
        def_seat = int(g.group(1))
        uid = g.group(2)
        owner = 1 - def_seat
        if owner == opp and uid in ed:
            del ed[uid]
        return


def _update_tracker(mem, snap, st, pv, me, opp, tick):
    ed = mem["enemy"]
    seen = mem["seen"]

    # 1) timeline：动作是权威的（seat/action），事件补 uid / 血量 / 阵亡
    tl = snap.get("timeline")
    if tl:
        for ent in tl:
            etick = ent.get("tick", -1)
            for act in ent.get("acts") or []:
                sig = ("act", etick, act.get("seat"), act.get("action"))
                if sig in seen:
                    continue
                seen.add(sig)
                if act.get("seat") != opp:
                    continue
                a = str(act.get("action") or "")
                if a.startswith("MOVE:"):
                    p = a.split(":")
                    if len(p) == 3:
                        try:
                            x, y = p[2].split(",")
                            e = ed.setdefault(p[1], {"hp": 6, "atk": 2, "forges": 0, "seen": tick})
                            e["pos"] = (int(x), int(y))
                            e["seen"] = tick
                        except ValueError:
                            pass
                elif a.startswith("FORGE:"):
                    p = a.split(":")
                    if len(p) >= 2:
                        e = ed.setdefault(p[1], {"hp": 6, "atk": 2, "forges": 0, "seen": tick})
                        e["forges"] = int(e.get("forges", 0)) + 1
                        e["atk"] = int(e.get("atk", 2)) + 1
                        e["seen"] = tick
                # RECRUIT / ATTACK / CAPITAL 等交给 events 更新
            for ev in ent.get("events") or []:
                sig = ("ev", etick, ev)
                if sig in seen:
                    continue
                seen.add(sig)
                _absorb(mem, opp, me, ev, tick)
    else:
        # 没有 timeline（内置 handler 直调 obs）：用本大回合累计战报 event_log 增量吸收。
        # 引擎每回合重开 event_log（变短/前缀不一致即视为新回合，整段重读，_absorb 幂等）。
        elog = st.get("event_log")
        if elog is not None:
            prev = mem.get("elog") or []
            if prev and len(elog) >= len(prev) and list(elog[:len(prev)]) == prev:
                fresh = elog[len(prev):]
            else:
                fresh = elog
            mem["elog"] = list(elog)
            for ev in fresh:
                _absorb(mem, opp, me, str(ev), tick)
        else:
            # 连 event_log 都没有时退回 state.events（只有上一手）
            for ev in st.get("events") or []:
                sig = ("evstate", tick, ev)
                if sig in seen:
                    continue
                seen.add(sig)
                _absorb(mem, opp, me, ev, tick)

    # 2) 当前可见敌军：权威覆盖
    vis = st.get("enemy_units") or []
    vis_ids = set()
    for e in vis:
        if not isinstance(e, dict):
            continue
        eid = str(e.get("id"))
        vis_ids.add(eid)
        pos = e.get("pos") or [0, 0]
        ed[eid] = {
            "pos": (int(pos[0]), int(pos[1])),
            "hp": int(e.get("hp", 6)),
            "atk": int(e.get("atk", 2)),
            "forges": int(e.get("forges", 0)),
            "seen": tick,
        }

    # 3) 视野里却没有它 → 已经不在那了；太久没更新的也清掉
    rows = st.get("map") or []
    s = len(rows) if rows else 9
    vision = set()
    centers = [me_cap_pos(pv)] + [tuple(u.get("pos") or (0, 0)) for u in (pv.get("units") or [])]
    for cx, cy in centers:
        for y in range(max(0, cy - 2), min(s, cy + 3)):
            for x in range(max(0, cx - 2), min(s, cx + 3)):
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


def me_cap_pos(pv):
    c = pv.get("capital") or {}
    p = c.get("pos") or [1, 4]
    return (int(p[0]), int(p[1]))


# ------------------------------------------------------------------ 主决策
_MEM = {}


def _parse(a):
    p = a.split(":")
    if p[0] == "MOVE" and len(p) == 3:
        try:
            x, y = p[2].split(",")
            return ("MOVE", p[1], (int(x), int(y)))
        except ValueError:
            return ("MOVE", p[1], None)
    if p[0] == "ATTACK" and len(p) == 3:
        return ("ATTACK", p[1], p[2])
    if p[0] == "RECRUIT" and len(p) == 2:
        x, y = p[1].split(",")
        return ("RECRUIT", None, (int(x), int(y)))
    if p[0] == "FORGE" and len(p) == 3:
        return ("FORGE", p[1], p[2])
    return (p[0], None, None)


def decide(snap):
    legal = snap.get("legal_actions") or []
    if not legal:
        return "STAY"
    if len(legal) == 1:
        return legal[0]

    st = snap.get("state") or {}
    pv = snap.get("private") or {}
    me = int(pv.get("seat", st.get("you", 0)) or 0)
    opp = 1 - me
    sid = (str(snap.get("session_id") or "default"), me)
    tick = int(st.get("tick") or 0)
    mem = _MEM.get(sid)
    if mem is None or tick < int(mem.get("last_tick", 0)):
        # 首次见到这个键，或 tick 回退（同一张图开了新一局）：重置追踪表
        if len(_MEM) > 64:
            _MEM.clear()  # 长驻进程（内置 bot）里防泄漏
        mem = {"enemy": {}, "seen": set()}
        _MEM[sid] = mem
    mem["last_tick"] = tick
    try:
        _update_tracker(mem, snap, st, pv, me, opp, tick)
    except Exception:
        pass

    rows = st.get("map") or []
    if not rows:
        return _run_action(legal)
    dm = _dist_table(rows)

    units = pv.get("units") or []
    u_by = {str(u.get("id")): u for u in units}
    cap = pv.get("capital") or {}
    my_cap_pos = me_cap_pos(pv)
    cap_hp = int(cap.get("hp", 10))
    cap_max = int(cap.get("max_hp", 10))
    cap_retal = int(cap.get("retaliate", 3) or 0)

    caps = st.get("capitals") or []
    opp_cap = next((c for c in caps if int(c.get("seat", -1)) == opp), None)
    if opp_cap is not None:
        cp = opp_cap.get("pos") or ([7, 4] if me == 0 else [1, 4])
        opp_cap_pos = (int(cp[0]), int(cp[1]))
        opp_cap_hp = int(opp_cap.get("hp", 10))
        opp_cap_max = int(opp_cap.get("max_hp", 10))
    else:
        opp_cap_pos = (7, 4) if me == 0 else (1, 4)
        opp_cap_hp, opp_cap_max = 10, 10

    nodes = st.get("nodes") or []
    node_at = {}
    for n in nodes:
        p = n.get("pos") or [0, 0]
        node_at[(int(p[0]), int(p[1]))] = n

    round_no = int(st.get("round", 1) or 1)
    max_rounds = int(st.get("max_rounds", 20) or 20)
    food = int(pv.get("food", 0) or 0)
    ore = int(pv.get("ore", 0) or 0)
    r_cost = int(pv.get("recruit_cost", 6) or 6)
    siege = pv.get("siege") or {}
    ready = bool(siege.get("ready"))
    owned = int(siege.get("owned_nodes", 0) or 0)
    obj = str((pv.get("objective") or {}).get("id", "") or "")
    kills = int(pv.get("kills", 0) or 0)
    blocked = bool(pv.get("recruit_blocked"))

    forest = set()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "f":
                forest.add((x, y))

    my_farms = sum(1 for n in nodes if int(n.get("owner", -1)) == me and n.get("type") == "farm")
    my_mines = sum(1 for n in nodes if int(n.get("owner", -1)) == me and n.get("type") == "mine")
    opp_owned = sum(1 for n in nodes if int(n.get("owner", -1)) == opp)

    # 敌方单位（可见 + 追踪）
    enemies = {}
    for eid, e in mem["enemy"].items():
        if e.get("pos") is None:
            continue
        enemies[eid] = e
    vis_enemy = {}
    for e in st.get("enemy_units") or []:
        if not isinstance(e, dict):
            continue
        pos = e.get("pos") or [0, 0]
        info = {"id": str(e.get("id")), "pos": (int(pos[0]), int(pos[1])),
                "hp": int(e.get("hp", 6)), "atk": int(e.get("atk", 2)),
                "forges": int(e.get("forges", 0))}
        vis_enemy[info["id"]] = info
        enemies[info["id"]] = {"pos": info["pos"], "hp": info["hp"], "atk": info["atk"],
                               "forges": info["forges"]}
    e_pos_list = [tuple(e["pos"]) for e in enemies.values() if e.get("pos")]

    n_units = len(units)

    # 威胁：逼近我首都的敌兵（首都只在被贴脸 4 邻时才会挨打，2 格内算威胁）
    aggressors = [e for e in enemies.values()
                  if e.get("pos") and _d(dm, tuple(e["pos"]), my_cap_pos) <= 2]

    def _adj_dist(pos, epos):
        """pos 到「epos 的相邻可站格」的最短距离；已相邻就是 0。"""
        if _man(pos, epos) == 1:
            return 0
        best = INF
        for dx, dy in DIRS:
            c = (epos[0] + dx, epos[1] + dy)
            if 0 <= c[0] < len(rows[0]) and 0 <= c[1] < len(rows) and rows[c[1]][c[0]] != "^":
                dd = _d(dm, pos, c)
                if dd < best:
                    best = dd
        return best

    # 本回合我们是否先手（若先手，对面会在本回合末+下回合初连动两次）
    we_first_this_round = (round_no % 2 == 1 and me == 0) or (round_no % 2 == 0 and me == 1)
    danger_mult = K["danger_first"] if we_first_this_round else 1.0

    # ---------------- 目标分配 ----------------
    mobile = [u for u in units if not u.get("fresh") and not u.get("moved")]
    goals = {}

    obj_kind = {"granary": "farm", "ore_lord": "mine"}.get(obj)

    cands = []
    for n in nodes:
        if int(n.get("owner", -1)) == me:
            continue
        p = n.get("pos") or [0, 0]
        np_ = (int(p[0]), int(p[1]))
        typ = n.get("type")
        val = K["farm_val"] if typ == "farm" else K["mine_val"]
        if int(n.get("owner", -1)) == opp:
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
        cands.append((val, n, np_))

    pairs = []
    for u in mobile:
        up = tuple(u["pos"])
        for val, n, np_ in cands:
            dist = _d(dm, up, np_)
            pairs.append((val - K["dist_pen"] * dist, str(u["id"]), str(n.get("id")), np_))
    pairs.sort(key=lambda t: t[0], reverse=True)
    au, an = set(), set()
    for sc, uid, nid, np_ in pairs:
        if uid in au or nid in an:
            continue
        au.add(uid)
        an.add(nid)
        goals[uid] = ("node", np_, 1.0)

    # 防守优先：敌兵压到首都 2 格内时，近处的兵回防/拦截
    if aggressors:
        cap_adj = any(e.get("pos") and _man(tuple(e["pos"]), my_cap_pos) == 1 for e in aggressors)
        rad = 7 if cap_adj else 4
        for u in mobile:
            uid = str(u["id"])
            up = tuple(u["pos"])
            if _d(dm, up, my_cap_pos) <= rad:
                e = min(aggressors, key=lambda e: _d(dm, up, tuple(e["pos"])))
                goals[uid] = ("enemy", tuple(e["pos"]), 1.4)

    # 是否具备压对方首都的资格（兵够硬、有战果或已到后期）
    forged_n = sum(1 for u in units if int(u.get("forges") or 0) >= 1)
    push_ok = bool(ready and forged_n >= 1 and (
        opp_cap_hp < opp_cap_max or round_no >= 14 or opp_cap_hp <= 6
        or (len(units) >= 3 and len(units) > len(enemies) + 1)
    ))

    # 剩下的兵：压首都 or 守自己的点（离敌人最近的那几个）
    own_nodes = [n for n in nodes if int(n.get("owner", -1)) == me]
    rest = [u for u in mobile if str(u["id"]) not in goals]
    if rest:
        if push_ok:
            for u in rest:
                goals[str(u["id"])] = ("cap", opp_cap_pos, 1.0)
        elif own_nodes:
            def _threat(n):
                p = (int(n["pos"][0]), int(n["pos"][1]))
                return min([_man(p, ep) for ep in e_pos_list] or [50])
            on_guard = set()
            for u in units:
                g = goals.get(str(u["id"]))
                if g and g[0] == "guard":
                    on_guard.add(g[1])
            cand_guard = sorted(own_nodes, key=_threat)
            for u in rest:
                up = tuple(u["pos"])
                best = None
                for n in cand_guard:
                    np_ = (int(n["pos"][0]), int(n["pos"][1]))
                    if np_ in on_guard:
                        continue
                    sc = -_threat(n) - _d(dm, up, np_) * 0.8
                    if best is None or sc > best[0]:
                        best = (sc, np_)
                if best is not None:
                    on_guard.add(best[1])
                    goals[str(u["id"])] = ("guard", best[1], 1.0)
                elif e_pos_list:
                    e = min(e_pos_list, key=lambda ep: _d(dm, up, ep))
                    goals[str(u["id"])] = ("enemy", e, 1.0)
                else:
                    goals[str(u["id"])] = ("cap", opp_cap_pos, 0.6)
        else:
            for u in rest:
                goals[str(u["id"])] = ("cap", opp_cap_pos, 0.6)

    spawn_cells = {my_cap_pos} | {(my_cap_pos[0] + dx, my_cap_pos[1] + dy) for dx, dy in DIRS}

    parsed = [(a, _parse(a)) for a in legal]

    # 目标兵数：跟 AP 档位走
    target_army = 2 + (1 if round_no >= 4 else 0) + (1 if round_no >= 8 else 0) + (1 if round_no >= 13 else 0)
    if aggressors:
        target_army += 1

    # 攻击目标（可见敌兵）的合计可打伤害 —— 集火判定
    def _hit_dmg(u, epos):
        guard = 1 if epos in forest else 0
        return max(1, int(u.get("atk", 2)) - guard)

    best_a, best_s = None, 1.5
    _SCORES = []
    for a, (kind, uid, arg) in parsed:
        if kind in ("END", "STAY") or kind is None:
            continue
        s = -1e9
        try:
            if kind == "ATTACK":
                u = u_by.get(str(uid))
                if not u:
                    continue
                atk = int(u.get("atk", 2))
                hp = int(u.get("hp", 6))
                fg = int(u.get("forges") or 0)
                up = tuple(u["pos"])
                if arg == "CAPITAL":
                    dmg = atk
                    if dmg >= opp_cap_hp:
                        s = 1_000_000.0
                    else:
                        s = 34.0 + 10.0 * dmg
                        rem = opp_cap_hp - dmg
                        s += max(0, 12 - rem) * 3.0
                        if round_no >= 10:
                            s += 8.0
                        if round_no >= 15:
                            s += 8.0
                        if fg == 0:
                            if hp <= cap_retal:
                                s -= 70.0
                            else:
                                s -= 24.0
                        else:
                            s += 6.0
                else:
                    e = vis_enemy.get(str(arg)) or enemies.get(str(arg))
                    if e is None or e.get("pos") is None:
                        continue
                    epos = tuple(e["pos"])
                    ehp = int(e.get("hp", 6))
                    eatk = int(e.get("atk", 2))
                    dmg = _hit_dmg(u, epos)
                    if dmg >= ehp:
                        s = K["kill"]
                        if obj == "warlord" and kills < 2:
                            s += 45.0
                        if _d(dm, epos, my_cap_pos) <= 2:
                            s += 30.0
                        s += max(0, eatk - 2) * 8.0
                        # 杀完会不会被剩下的人合围
                        g_self = 1 if up in forest else 0
                        th2 = 0
                        for o in enemies.values():
                            op = o.get("pos")
                            if op is None or str(o.get("id")) == str(arg):
                                continue
                            if _man(up, op) <= 2:
                                th2 += max(1, int(o.get("atk", 2)) - g_self)
                        th2 = th2 * danger_mult
                        if th2 >= hp:
                            s -= 30.0
                        elif th2 >= hp - 1:
                            s -= 10.0
                    else:
                        tot = 0
                        for v in units:
                            if str(v.get("id")) == str(uid):
                                continue
                            if v.get("fresh") or v.get("attacked"):
                                continue
                            if _man(tuple(v["pos"]), epos) == 1:
                                tot += _hit_dmg(v, epos)
                        if dmg + tot >= ehp:
                            s = K["focus"] + dmg * 12.0
                            if obj == "warlord" and kills < 2:
                                s += 25.0
                        else:
                            s = K["nl_base"] + dmg * K["nl_per"]
                            guard_self = 1 if up in forest else 0
                            counter = max(1, eatk - guard_self)
                            if hp <= counter:
                                s -= 70.0
                            elif hp - counter <= 2:
                                s -= 16.0
                            if _d(dm, epos, my_cap_pos) <= 2:
                                s += 14.0
                            if obj == "warlord" and kills < 2:
                                s += 8.0
                        # 打完站原地，剩下敌人能不能合围弄死我
                        g_self = 1 if up in forest else 0
                        th2 = 0
                        for o in enemies.values():
                            op = o.get("pos")
                            if op is None or str(o.get("id")) == str(arg):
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
                    continue
                hp = int(u.get("hp", 6))
                up = tuple(u["pos"])
                dest = arg
                s = 0.0

                # 残血逃命优先
                if hp <= 2 and e_pos_list:
                    d0e = min(_man(up, ep) for ep in e_pos_list)
                    if d0e <= 2:
                        d1e = min(_man(dest, ep) for ep in e_pos_list)
                        s = (d1e - d0e) * 28.0
                        if _d(dm, dest, my_cap_pos) < _d(dm, up, my_cap_pos):
                            s += 4.0
                        nd = node_at.get(dest)
                        if nd is not None and int(nd.get("owner", -1)) != me:
                            s += 26.0
                        if s > best_s:
                            best_a, best_s = a, s
                        if _DEBUG:
                            _SCORES.append((float(s), a))
                        continue

                nd = node_at.get(dest)
                if nd is not None and int(nd.get("owner", -1)) != me:
                    base = K["farm_val"] if nd.get("type") == "farm" else K["mine_val"]
                    if int(nd.get("owner", -1)) == opp:
                        base += K["opp_own"]
                    if not ready:
                        base += K["not_ready"]
                    if obj_kind == nd.get("type"):
                        if (obj_kind == "farm" and my_farms < 3) or (obj_kind == "mine" and my_mines < 3):
                            base += K["obj_bonus"]
                    if round_no >= 12:
                        base += 6.0 + (round_no - 12) * 2.0
                    if int(nd.get("owner", -1)) == opp and opp_owned >= 3:
                        base += 16.0
                    s += base

                g = goals.get(str(uid))
                if g is not None:
                    gkind, gp, _w = g
                    if gkind == "enemy":
                        d0 = _adj_dist(up, gp)
                        d1 = _adj_dist(dest, gp)
                        if d0 < INF and d1 < INF:
                            gain = max(-1, min(1, d0 - d1))
                            s += gain * 20.0
                    else:
                        d0 = _d(dm, up, gp)
                        d1 = _d(dm, dest, gp)
                        if d0 < INF and d1 < INF:
                            gain = max(-1, min(1, d0 - d1))
                            if gkind in ("node", "guard"):
                                s += gain * K["move_goal"]
                            else:
                                s += gain * 14.0

                # 别主动踏进敌兵贴脸格（按「下回合可能被几只围殴」合计算）
                guard = 1 if dest in forest else 0
                threat = 0
                for e in enemies.values():
                    ep = e.get("pos")
                    if ep is None:
                        continue
                    if _man(dest, ep) <= 2:
                        threat += max(1, int(e.get("atk", 2)) - guard)
                threat = threat * K["threat_mult"] * danger_mult
                if threat >= hp + 2:
                    s -= 58.0
                elif threat >= hp:
                    s -= 38.0
                elif threat >= hp - 1 and hp <= 4:
                    s -= 14.0

                # 别落单：附近的敌我兵力对比
                if e_pos_list:
                    e_near = [e for e in enemies.values() if e.get("pos") and _man(dest, e["pos"]) <= 3]
                    if e_near:
                        e_sum = sum(max(1, int(e.get("atk", 2))) for e in e_near)
                        a_sum = int(u.get("atk", 2)) + sum(
                            max(1, int(v.get("atk", 2))) for v in units
                            if str(v.get("id")) != str(uid) and _man(dest, tuple(v["pos"])) <= 2)
                        if e_sum > a_sum + 1:
                            s -= K["cohesion"]
                        elif e_sum > a_sum:
                            s -= 10.0

                if dest in forest and enemies:
                    s += 1.5

                # 招募位被堵住：把门口堵着的兵挪开
                if blocked and food >= r_cost and up in spawn_cells and dest not in spawn_cells:
                    s += 26.0

                # 站在己方点上卡位（敌人进不来）
                if nd is not None and int(nd.get("owner", -1)) == me and e_pos_list:
                    if min(_man(dest, ep) for ep in e_pos_list) <= 2:
                        s += 12.0

            elif kind == "FORGE":
                u = u_by.get(str(uid))
                if not u:
                    continue
                fg = int(u.get("forges") or 0)
                s = K["forge0"] if fg == 0 else K["forge1"]
                up = tuple(u["pos"])
                dc = _d(dm, up, opp_cap_pos)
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
                    dc = _d(dm, arg, opp_cap_pos)
                    if dc < INF:
                        s += max(0, 8 - dc) * 0.7
                    if aggressors:
                        s += 12.0
                    # 别堵住别的兵要走的那一格（新兵当回合不能动，堵路很亏）
                    for v in mobile:
                        vg = goals.get(str(v["id"]))
                        if not vg or v["id"] == uid:
                            continue
                        vk, vp, _vw = vg
                        pv_ = tuple(v["pos"])
                        if vk == "enemy":
                            a0, a1 = _adj_dist(pv_, vp), _adj_dist(arg, vp)
                        else:
                            a0, a1 = _d(dm, pv_, vp), _d(dm, arg, vp)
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

        if _DEBUG:
            try:
                _SCORES.append((float(s), a))
            except Exception:
                pass
        if s > best_s:
            best_a, best_s = a, s

    if _DEBUG:
        import sys as _sys
        _sys.stderr.write(f"[DBG] t{tick} r{round_no} me{me} ap? legal={len(legal)} pick={best_a} s={best_s:.1f} goals={goals}\n")
        _sys.stderr.write(f"[DBG]   units={[(str(u.get('id')), tuple(u.get('pos')), u.get('hp'), u.get('atk'), u.get('moved'), u.get('attacked'), u.get('fresh')) for u in units]} enemies={ {k: (tuple(v['pos']), v.get('hp'), v.get('atk')) for k, v in enemies.items()} }\n")
        _sys.stderr.write(f"[DBG]   pairs={pairs[:10]}\n")
        for _s, _a in sorted(_SCORES[-40:], reverse=True)[:8]:
            _sys.stderr.write(f"[DBG]   {_s:8.1f}  {_a}\n")
        _SCORES.clear()

    if best_a is None:
        return "END" if "END" in legal else legal[0]
    return best_a


def _run_action(legal):
    if "END" in legal:
        return "END"
    return legal[0]


policy = decide


# ------------------------------------------------------------------ 内置 bot 入口
def handler(obs, rng=None):
    """内置基线契约：handler(obs, rng) -> {"action": ...}。

    obs 来自内核 observe(state, seat)（tick / you / visible / legal_actions），
    转成 live 快照同形的 {"state", "private", "session_id"} 喂给 decide。
    永远返回合法动作：decide 抛异常或给出不在 legal 里的动作都兜底。
    """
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
            "session_id": "builtin:%s:%d" % ("/".join(rows), seat),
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