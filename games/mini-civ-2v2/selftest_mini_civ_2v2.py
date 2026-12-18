"""方寸文明 2v2（mini-civ-2v2）内核自检：不依赖平台，直接驱动六方法。

跑法：control-plane/.venv/Scripts/python.exe games/mini-civ-2v2/selftest_mini_civ_2v2.py

覆盖：种子复现 / 18×9 四象限镜像 / 4 首都 / 资源点四元组对称 / 连通性、
顺位轮转（每座每顺位各 5 次）、无友伤、阵营攻城（合计 ≥6）、守军反击、共享视野、
招兵僵直 / 锻造 / 森林减伤 / 击杀 / 城防上限、拆首都终局、20 回合队伍总分与平局链、
事件与 AP 升档、非法动作兜底、观战帧、随机整局收口、内置 2v2 基线 bot 整局。
"""
from __future__ import annotations

import random
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import (  # noqa: E402
    CAPITALS,
    CELL_FOREST,
    CELL_MOUNTAIN,
    MiniCiv2v2,
    Node,
    Unit,
    _quad_orbit,
    _round_order,
)

FAIL: list[str] = []
W, H = 18, 9


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def flat_state(k: MiniCiv2v2, seed: int = 1, **overrides):
    """平坦空地图 + 默认四都四兵，方便做确定性单测。"""
    st = k.init(seed, overrides, 4)
    st = replace(st, map=tuple("." * W for _ in range(H)), nodes=(), events=("harvest", "ore_rush", "armament"))
    return st


def act(k: MiniCiv2v2, st, seat: int, action: str):
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[seat] = {"action": action}
    return k.step(st, acts)


def default_units():
    return (
        Unit("u1", 0, 4, 1, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 7, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    )


def main() -> int:  # noqa: C901
    k = MiniCiv2v2()

    print("[1] 开局、复现与 18×9 地图")
    a = k.init(2026, {}, 4)
    b = k.init(2026, {}, 4)
    check("同 seed 指纹一致", k.hash(a) == k.hash(b))
    check("不同 seed 指纹不同", k.hash(a) != k.hash(k.init(2027, {}, 4)))
    check("9 行 × 18 列地图", len(a.map) == H and all(len(r) == W for r in a.map))
    check("字符只含 . f ^", set("".join(a.map)) <= {".", "f", CELL_MOUNTAIN})
    check("16 农田 + 16 矿场",
          sum(1 for n in a.nodes if n.kind == "farm") == 16
          and sum(1 for n in a.nodes if n.kind == "mine") == 16)
    check("20 山 + 16 森林",
          sum(r.count(CELL_MOUNTAIN) for r in a.map) == 20
          and sum(r.count(CELL_FOREST) for r in a.map) == 16,
          f"m={sum(r.count(CELL_MOUNTAIN) for r in a.map)} f={sum(r.count(CELL_FOREST) for r in a.map)}")
    check("四首都位置固定", CAPITALS == ((4, 1), (13, 1), (4, 7), (13, 7)))
    check("四座各 1 名初始勇士", all([u.seat for u in a.units].count(s) == 1 for s in range(4)))
    check("初始粮 6 / 矿 2（4 座）", a.food == (6,) * 4 and a.ore == (2,) * 4)
    check("首都初始 10 血（4 座）", a.cap_max_hp == (10,) * 4 and a.cap_hp == (10,) * 4)
    check("默认编队 teams=('0','0','1','1')", a.teams == ("0", "0", "1", "1"))
    check("第 1 回合 seat0 先手、3 AP、顺位 0→1→2→3",
          a.active == 0 and a.ap == 3 and _round_order(1) == [0, 1, 2, 3])
    for bad_seats in (2, 3, 5):
        try:
            k.init(1, {}, bad_seats)
            check(f"seats={bad_seats} 被拒", False)
        except ValueError:
            check(f"seats={bad_seats} 被拒", True)
    for bad_teams in (["0", "0", "1"], ["0", "1", "2", "3"], ["0", "0", "0", "1"]):
        try:
            k.init(1, {"teams": bad_teams}, 4)
            check(f"teams={bad_teams} 被拒", False)
        except ValueError:
            check(f"teams={bad_teams} 被拒", True)
    custom = k.init(2026, {"teams": ["红", "红", "蓝", "蓝"]}, 4)
    check("自定义队伍标签生效", custom.teams == ("红", "红", "蓝", "蓝"))

    for seed in (2026, 7, 99, 12345, 777):
        st = k.init(seed, {}, 4)
        m = st.map
        v_ok = all(m[y][x] == m[y][W - 1 - x] for y in range(H) for x in range(W))
        h_ok = all(m[y][x] == m[H - 1 - y][x] for y in range(H) for x in range(W))
        check(f"seed {seed} 左右镜像 + 上下镜像", v_ok and h_ok)
        check(f"seed {seed} 中轴行 y=4 恒为平原", all(ch == "." for ch in m[4]))
        cap_zone = set()
        for cx, cy in CAPITALS:
            cap_zone.add((cx, cy))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                cap_zone.add((cx + dx, cy + dy))
        check(f"seed {seed} 首都与四邻恒为平原",
              all(m[y][x] == "." for x, y in cap_zone))
        ncells = {(n.x, n.y) for n in st.nodes}
        quad_ok = True
        for n in st.nodes:
            for c in _quad_orbit(W, H, (n.x, n.y)):
                if c not in ncells:
                    quad_ok = False
                else:
                    same = next(x for x in st.nodes if (x.x, x.y) == c)
                    if same.kind != n.kind:
                        quad_ok = False
        check(f"seed {seed} 资源点四元组对称", quad_ok)
        adj_ok = True
        nl = list(ncells)
        for i in range(len(nl)):
            for j in range(i + 1, len(nl)):
                if max(abs(nl[i][0] - nl[j][0]), abs(nl[i][1] - nl[j][1])) <= 1:
                    adj_ok = False
        check(f"seed {seed} 资源点互不相邻且不压首都与四邻",
              adj_ok and not (ncells & cap_zone)
              and all(m[n.y][n.x] != CELL_MOUNTAIN for n in st.nodes))
        seen = {CAPITALS[0]}
        stack = [CAPITALS[0]]
        while stack:
            x, y = stack.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and (nx, ny) not in seen and m[ny][nx] != CELL_MOUNTAIN:
                    seen.add((nx, ny))
                    stack.append((nx, ny))
        check(f"seed {seed} 4 首都 + 32 资源点全连通", all(c in seen for c in set(CAPITALS) | ncells))
        # 每座象限资源份额相等
        check(f"seed {seed} 每个座位象限各 8 个资源点",
              [sum(1 for n in st.nodes if (n.x - CAPITALS[s][0]) * 0 == 0
                   and ((n.x < 9) == (CAPITALS[s][0] < 9)) and ((n.y < 4) == (CAPITALS[s][1] < 4))) for s in range(4)]
              == [8, 8, 8, 8])

    print("[2] 顺位轮转")
    st = flat_state(k)
    seq = []
    for _ in range(4):
        seq.append(st.active)
        st = act(k, st, st.active, "END")
    check("第 1 大回合顺序 0→1→2→3", seq == [0, 1, 2, 3], str(seq))
    check("进入第 2 大回合由 seat1 先手", st.round == 2 and st.active == 1, f"r{st.round} a{st.active}")
    seq2 = []
    for _ in range(4):
        seq2.append(st.active)
        st = act(k, st, st.active, "END")
    check("第 2 大回合顺序 1→2→3→0", seq2 == [1, 2, 3, 0], str(seq2))
    check("进入第 3 大回合由 seat2 先手", st.round == 3 and st.active == 2)
    check("第 3 大回合 visible.turn_order = [2,3,0,1]",
          k.observe(replace(st, active=2), 2)["visible"]["turn_order"] == [2, 3, 0, 1] or
          k.observe(st, 2)["visible"]["turn_order"] == [2, 3, 0, 1])
    pos_count = Counter()
    seat_pos = {s: Counter() for s in range(4)}
    for r in range(1, 21):
        for pos, s in enumerate(_round_order(r)):
            pos_count[(s, pos)] += 1
            seat_pos[s][pos] += 1
    check("20 回合每座每顺位各 5 次", all(seat_pos[s][p] == 5 for s in range(4) for p in range(4)))
    firsts = Counter(_round_order(r)[0] for r in range(1, 21))
    check("20 回合每座各先手 5 次", all(firsts[s] == 5 for s in range(4)), str(dict(firsts)))

    print("[3] 观察与合法动作")
    o0 = k.observe(a, 0)
    o2 = k.observe(a, 2)
    check("observe 四键", set(o0) >= {"tick", "you", "visible", "legal_actions"})
    check("当前行动方拿到动作", any(x.startswith("MOVE:") for x in o0["legal_actions"]))
    check("非当前行动方只有 STAY", o2["legal_actions"] == ["STAY"])
    vis = o0["visible"]
    check("visible 含 width/height/teams/turn_order", vis["width"] == 18 and vis["height"] == 9
          and vis["teams"] == ["0", "0", "1", "1"] and vis["turn_order"] == [0, 1, 2, 3])
    check("capitals 4 条且带 team", len(vis["capitals"]) == 4
          and [c["team"] for c in vis["capitals"]] == ["0", "0", "1", "1"]
          and [c["pos"] for c in vis["capitals"]] == [[4, 1], [13, 1], [4, 7], [13, 7]])
    check("you.ally 指向同队队友", o0["you"]["ally"]["seat"] == 1 and o2["you"]["ally"]["seat"] == 3
          and o0["you"]["ally"]["capital"]["pos"] == [13, 1])
    check("you.team 正确", o0["you"]["team"] == "0" and o2["you"]["team"] == "1")
    check("you.siege 初始 required=6 / ready=False",
          o0["you"]["siege"] == {"team_nodes": 0, "own_nodes": 0, "ally_nodes": 0, "required": 6, "ready": False},
          str(o0["you"]["siege"]))

    print("[4] 占点即时结算 + 无友伤")
    st = flat_state(k)
    st = replace(st, nodes=(
        Node("f1", "farm", 2, 2, 1),    # 队友（seat1）名下农田
        Node("f2", "farm", 3, 2, -1),   # 中立农田
        Node("m1", "mine", 3, 3, 2),    # 敌方（seat2）名下矿场
        Node("m2", "mine", 2, 3, 1),    # 队友名下矿场
    ), units=(
        Unit("u1", 0, 1, 2, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 7, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    legal = k._legal_for(st, 0)
    check("MOVE 进队友名下资源点合法", "MOVE:u1:2,2" in legal)
    food0 = st.food[0]
    st_ally = act(k, st, 0, "MOVE:u1:2,2")
    n = next(x for x in st_ally.nodes if x.nid == "f1")
    check("踩队友资源点不易手", n.owner == 1)
    check("踩队友资源点不结算奖励", st_ally.food[0] == food0, f"{food0}->{st_ally.food[0]}")
    check("踩队友资源点无占领事件", not any("占领" in e for e in st_ally.last_events), str(st_ally.last_events))
    st2 = act(k, replace(st, active=0, ap=3), 0, "MOVE:u1:3,2") if False else act(k, replace(st, units=(
        Unit("u1", 0, 2, 2, 6, 6, 2),) + default_units()[1:], active=0, ap=3), 0, "MOVE:u1:3,2")
    n2 = next(x for x in st2.nodes if x.nid == "f2")
    check("踩中立农田立即易手 +3 粮", n2.owner == 0 and st2.food[0] == food0 + 3, f"owner={n2.owner} food={st2.food}")
    st3 = act(k, replace(st, units=(
        Unit("u1", 0, 2, 3, 6, 6, 2),) + default_units()[1:], active=0, ap=3), 0, "MOVE:u1:3,3")
    n3 = next(x for x in st3.nodes if x.nid == "m1")
    check("踩敌方矿场立即易手 +2 矿", n3.owner == 0 and st3.ore[0] == 2 + 2, f"owner={n3.owner} ore={st3.ore}")
    # 敌方 seat2 踩走 seat1 的农田：正常易手（seat1 是 seat2 的敌人）
    st4 = replace(st, active=2, ap=3, units=(
        Unit("u1", 0, 1, 2, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 3, 2, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    st4 = act(k, st4, 2, "MOVE:u3:2,2")
    check("敌方踩走队友领地正常易手 + 奖励归敌方",
          next(x for x in st4.nodes if x.nid == "f1").owner == 2 and st4.food[2] == 6 + 3, str(st4.food))
    # 占领队友点不会动队友归属，反过来也不计团队数
    check("team_nodes 统计 = 本座 + 队友名下",
          k._team_nodes_of(replace(st, nodes=(Node("a", "farm", 2, 2, 0), Node("b", "farm", 3, 2, 1),
                                              Node("c", "farm", 3, 3, 2))), 0) == 2)

    print("[5] 招募、新兵僵直、锻造、攻击、森林减伤、击杀")
    st = flat_state(k)
    st = replace(st, units=(Unit("u1", 0, 4, 1, 6, 6, 2),) + default_units()[1:], food=(6, 6, 6, 6))
    check("有招兵动作", any(x.startswith("RECRUIT:") for x in k._legal_for(st, 0)))
    st = act(k, st, 0, "RECRUIT:5,1")
    newu = next(u for u in st.units if u.uid == "u5")
    check("新兵出现在首都四邻且扣 6 粮", (newu.x, newu.y) == (5, 1) and st.food[0] == 0 and newu.fresh)
    check("新兵当回合不能行动", not any(x.startswith(("MOVE:u5", "ATTACK:u5", "FORGE:u5")) for x in k._legal_for(st, 0)))
    st = act(k, st, 0, "END")           # seat0 结束
    for _ in range(3):
        st = act(k, st, st.active, "END")  # 走完 round 1，round 2 由 seat1 先手
    for _ in range(3):
        st = act(k, st, st.active, "END")  # seat1→seat2→seat3→seat0
    check("轮到 seat0 新回合时新兵解冻", st.active == 0 and st.round == 2
          and not next(u for u in st.units if u.uid == "u5").fresh
          and any(x.startswith("MOVE:u5") for x in k._legal_for(st, 0)))

    st = flat_state(k)
    st = replace(st, ore=(4, 2, 2, 2), units=(
        Unit("u1", 0, 4, 2, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 3, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    st = act(k, st, 0, "FORGE:u1:ATK")
    u1 = next(u for u in st.units if u.uid == "u1")
    check("锻造扣 4 矿且攻击 +1", st.ore[0] == 0 and u1.atk == 3 and u1.forges == 1)
    st = act(k, replace(st, ap=3), 0, "ATTACK:u1:u3")
    u3 = next(u for u in st.units if u.uid == "u3")
    check("攻击敌方单位（seat2）造成 atk 点伤害", u3.hp == 3, str(u3.hp))
    # 森林减伤
    rows = list(st.map)
    rows[3] = rows[3][:4] + CELL_FOREST + rows[3][5:]
    stf = replace(st, map=tuple(rows), active=0, ap=3, units=(
        Unit("u1", 0, 4, 2, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 3, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    stf = act(k, stf, 0, "ATTACK:u1:u3")
    check("森林中受击 -1（最低 1）", next(u for u in stf.units if u.uid == "u3").hp == 5)
    # 击杀
    stk = flat_state(k)
    stk = replace(stk, units=(
        Unit("u1", 0, 4, 2, 6, 6, 3),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 3, 1, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    stk = act(k, stk, 0, "ATTACK:u1:u3")
    check("击杀后单位移除且 kills+1（击杀 seat2 计 seat0）",
          all(u.uid != "u3" for u in stk.units) and stk.kills[0] == 1 and stk.kills[2] == 0)

    print("[6] 无友伤：不能打队友、不能给队友锻造、队友占格不可入")
    st = flat_state(k)
    st = replace(st, ore=(8, 2, 2, 2), units=(
        Unit("u1", 0, 4, 2, 6, 6, 2),
        Unit("u2", 1, 4, 3, 6, 6, 2),   # 队友紧贴
        Unit("u3", 2, 4, 7, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    legal = k._legal_for(st, 0)
    check("legal 永不出现队友单位目标", not any(x.startswith("ATTACK:u1:u2") for x in legal))
    check("legal 永不出现队友首都目标", not any("CAPITAL:1" in x for x in legal) and not any("CAPITAL:0" in x for x in legal))
    check("不能给队友单位锻造", not any(x.startswith("FORGE:u2") for x in legal))
    check("不能走进队友单位所在格", "MOVE:u1:4,3" not in legal)
    stx = act(k, st, 0, "ATTACK:u1:u2")
    check("手工提交打队友 → 兜底 END 换手且队友不掉血",
          stx.active == 1 and next(u for u in stx.units if u.uid == "u2").hp == 6
          and any("非法动作兜底" in e for e in stx.last_events), str(stx.last_events[:2]))
    stx = act(k, st, 0, "ATTACK:u1:CAPITAL:1")
    check("手工提交打队友首都 → 兜底 END 且不掉血",
          stx.active == 1 and stx.cap_hp[1] == 10, f"a={stx.active} hp={stx.cap_hp}")

    print("[7] 移动边界：队友首都格可走、敌方首都格不可入")
    st = flat_state(k)
    st_allycap = replace(st, units=(
        Unit("u1", 0, 12, 1, 6, 6, 2),   # 贴着队友 seat1 的首都 (13,1)，且该格为空
        Unit("u2", 1, 15, 1, 6, 6, 2),
        Unit("u3", 2, 4, 7, 6, 6, 2),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    check("队友首都格可进入（空格时）", "MOVE:u1:13,1" in k._legal_for(st_allycap, 0))
    st_allycap2 = act(k, st_allycap, 0, "MOVE:u1:13,1")
    check("走进队友首都格生效", (next(u for u in st_allycap2.units if u.uid == "u1").x,
                                 next(u for u in st_allycap2.units if u.uid == "u1").y) == (13, 1))
    st_ecap = replace(st, units=(
        Unit("u1", 0, 4, 6, 6, 6, 2),) + default_units()[1:])
    check("敌方首都格（seat2 的 (4,7)）不可进入", "MOVE:u1:4,7" not in k._legal_for(st_ecap, 0))
    # 招募只能在自己首都及四邻：不能招到队友首都旁
    st_r = replace(st, food=(6, 6, 6, 6), units=(Unit("u1", 0, 4, 1, 6, 6, 2),) + default_units()[1:])
    check("RECRUIT 只出现在自己首都及四邻",
          all(a.split(":")[1] in {"4,1", "3,1", "5,1", "4,0", "4,2"}
              for a in k._legal_for(st_r, 0) if a.startswith("RECRUIT:")))

    print("[8] 守军反击 / 爆城终局 / 阵营攻城门槛 6")
    team6 = (
        Node("f1", "farm", 2, 4, 0), Node("f2", "farm", 3, 4, 0), Node("m1", "mine", 1, 3, 0),
        Node("f3", "farm", 2, 3, 1), Node("m2", "mine", 3, 3, 1), Node("m3", "mine", 1, 5, 1),
    )
    team5 = team6[:5]
    st = flat_state(k)
    st = replace(st, nodes=team5, units=(
        Unit("u1", 0, 4, 6, 6, 6, 2),   # 贴着 seat2 首都 (4,7)
    ) + default_units()[1:])
    legal = k._legal_for(st, 0)
    check("阵营合计 5 块（未达 6）不能攻敌方首都", not any("CAPITAL" in x for x in legal), str(legal))
    check("you.siege 下发三计数",
          k.observe(st, 0)["you"]["siege"] == {"team_nodes": 5, "own_nodes": 3, "ally_nodes": 2,
                                                "required": 6, "ready": False},
          str(k.observe(st, 0)["you"]["siege"]))
    st6 = replace(st, nodes=team6)
    legal6 = k._legal_for(st6, 0)
    check("阵营合计 6 块后生成 ATTACK:u1:CAPITAL:2（只对相邻的敌方首都）",
          "ATTACK:u1:CAPITAL:2" in legal6 and "ATTACK:u1:CAPITAL:3" not in legal6, str(legal6))
    check("you.siege.ready 为真", k.observe(st6, 0)["you"]["siege"]["ready"] is True)
    # 队友踩点也算（seat0 只有 2 块 + 队友 4 块 = 6）
    st6b = replace(st, nodes=(
        Node("f1", "farm", 2, 4, 0), Node("f2", "farm", 3, 4, 0),
        Node("f3", "farm", 2, 3, 1), Node("m2", "mine", 3, 3, 1), Node("m3", "mine", 1, 5, 1),
        Node("m4", "mine", 5, 5, 1),
    ))
    check("队友名下资源点计入阵营攻城", "ATTACK:u1:CAPITAL:2" in k._legal_for(st6b, 0))
    # 敌方踩走任一成员领地 → 当回合掉到 5 → 断资格
    st_break = replace(st6, nodes=team6[:5] + (Node("m3", "mine", 1, 5, 2),))
    check("敌方占回 1 块领地后当回合失去攻城资格",
          not any("CAPITAL" in x for x in k._legal_for(st_break, 0)))
    # 未锻造攻城：吃 3 点反击
    st_att = act(k, replace(st6, active=0, ap=3), 0, "ATTACK:u1:CAPITAL:2")
    u1 = next(u for u in st_att.units if u.uid == "u1")
    check("未锻造攻城 -2 首都血 + 受 3 点守军反击",
          st_att.cap_hp[2] == 8 and u1.hp == 3 and not k.is_terminal(st_att),
          f"cap={st_att.cap_hp[2]} u1.hp={u1.hp}")
    # 反击致死：归被攻首都所属 seat 的击杀
    st_fatal = replace(st6, units=(
        Unit("u1", 0, 4, 6, 3, 6, 2),
    ) + default_units()[1:])
    st_fatal = act(k, replace(st_fatal, active=0, ap=3), 0, "ATTACK:u1:CAPITAL:2")
    check("反击可致死且击杀计被攻首都所属 seat（seat2）",
          all(u.uid != "u1" for u in st_fatal.units) and st_fatal.kills[2] == 1
          and st_fatal.cap_hp[2] == 8 and not k.is_terminal(st_fatal),
          f"kills={st_fatal.kills} cap={st_fatal.cap_hp[2]}")
    # 锻造 ≥1 免疫反击
    st_forged = replace(st6, units=(
        Unit("u1", 0, 4, 6, 6, 6, 3, forges=1),
    ) + default_units()[1:])
    st_forged = act(k, replace(st_forged, active=0, ap=3), 0, "ATTACK:u1:CAPITAL:2")
    u1f = next(u for u in st_forged.units if u.uid == "u1")
    check("锻造过至少一次免疫守军反击", st_forged.cap_hp[2] == 7 and u1f.hp == 6,
          f"cap={st_forged.cap_hp[2]} hp={u1f.hp}")
    # 拆首都终局：win 给 team "0"，seat1（队友）同胜
    st_win = replace(st6, cap_hp=(10, 10, 1, 10), active=0, ap=3, units=(
        Unit("u1", 0, 4, 6, 6, 6, 2, forges=1),
    ) + default_units()[1:])
    st_win = act(k, st_win, 0, "ATTACK:u1:CAPITAL:2")
    check("拆敌方任一首都立即终局：winner_team=0 / end_reason=capital",
          k.is_terminal(st_win) and st_win.winner_team == "0" and st_win.end_reason == "capital",
          f"wt={st_win.winner_team} r={st_win.end_reason}")
    res = k.result(st_win)
    check("result：outcome=win、winner=None、winner_team=0、team_scores 完整",
          res["outcome"] == "win" and res["winner"] is None and res["winner_team"] == "0"
          and res["reason"] == "capital" and set(res["team_scores"]) == {"0", "1"}
          and len(res["scores"]) == 4, str(res))
    res_ally = k.observe(st_win, 1)["visible"]
    check("终局后队友视角 winner_team 同样为 0、legal=STAY",
          res_ally["winner_team"] == "0" and k.observe(st_win, 1)["legal_actions"] == ["STAY"])
    # 拆 seat3 首都 → 同样 team "0" 胜
    st_win3 = replace(st6, cap_hp=(10, 10, 10, 1), active=0, ap=3, units=(
        Unit("u1", 0, 13, 6, 6, 6, 2, forges=1),
    ) + default_units()[1:])
    st_win3 = act(k, st_win3, 0, "ATTACK:u1:CAPITAL:3")
    check("拆 seat3 首都（另一敌座）也判 team 0 胜",
          k.is_terminal(st_win3) and st_win3.winner_team == "0", str(st_win3.winner_team))
    # seat2 拆 seat0 首都 → team "1" 胜（seat0 视角 loss）；先给 team1 凑够 6 块攻城领地
    team1_six = (Node("g1", "farm", 15, 4, 2), Node("g2", "farm", 14, 4, 2), Node("g3", "mine", 16, 3, 2),
                 Node("g4", "farm", 15, 3, 3), Node("g5", "mine", 14, 3, 3), Node("g6", "mine", 16, 5, 3))
    st_lose = replace(st6, nodes=team6 + team1_six, cap_hp=(1, 10, 10, 10), active=2, ap=3, units=(
        Unit("u1", 0, 4, 1, 6, 6, 2, forges=1),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 2, 6, 6, 2, forges=1),
        Unit("u4", 3, 13, 7, 6, 6, 2),
    ))
    st_lose = act(k, st_lose, 2, "ATTACK:u3:CAPITAL:0")
    check("敌方拆我方首都：winner_team=1 且 seat0 result.outcome=loss",
          st_lose.winner_team == "1" and k.result(st_lose)["outcome"] == "loss")

    print("[9] 修固城防上限")
    st = flat_state(k)
    st = replace(st, ore=(20, 2, 2, 2))
    for _ in range(3):
        st = act(k, st, st.active, "FORTIFY")
    check("城防 3 次后上限 10→19 且满血",
          st.cap_max_hp[0] == 19 and st.cap_hp[0] == 19, f"{st.cap_hp[0]}/{st.cap_max_hp[0]}")
    check("城防次数达上限后不可再修", "FORTIFY" not in k._legal_for(replace(st, active=0, ap=3), 0))
    check("其他座城防未被影响", all(st.cap_max_hp[i] == 10 for i in (1, 2, 3)))

    print("[10] 战争迷雾（阵营共享）")
    st = flat_state(k)
    st = replace(st, units=(
        Unit("u1", 0, 4, 1, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 4, 6, 6, 2),   # 距 u1 曼哈顿 3：单人视野外
        Unit("u4", 3, 10, 1, 6, 6, 2),  # 距队友 u2 曼哈顿 3：也在队友视野外
    ))
    vis = k.observe(st, 0)["visible"]
    check("视野外敌军不下发（含队友视野外）", vis["enemy_units"] == [], str(vis["enemy_units"]))
    st = replace(st, units=(
        Unit("u1", 0, 4, 1, 6, 6, 2),
        Unit("u2", 1, 13, 1, 6, 6, 2),
        Unit("u3", 2, 4, 3, 6, 6, 2),   # 距 u1 2：自己看到
        Unit("u4", 3, 11, 1, 6, 6, 2),  # 距队友 u2 2：队友看到也算我阵营看到
    ))
    vis = k.observe(st, 0)["visible"]
    ids = {(e["id"], e["seat"]) for e in vis["enemy_units"]}
    check("自己视野内敌军可见且带 seat", ("u3", 2) in ids)
    check("队友视野内敌军也可见（共享视野）", ("u4", 3) in ids, str(ids))
    check("you.ally 给出队友全部单位（含坐标/血/攻/锻造）",
          any(x["id"] == "u2" and x["pos"] == [13, 1] for x in k.observe(st, 0)["you"]["ally"]["units"]))
    # seat3 的座位视角：seat2 是队友，seat0 是敌人
    o3 = k.observe(st, 3)
    check("seat3 视角：ally=seat2、队友单位不进敌方列表",
          o3["you"]["ally"]["seat"] == 2 and "u3" not in {e["id"] for e in o3["visible"]["enemy_units"]})
    o3_enemy_ids = {e["id"] for e in o3["visible"]["enemy_units"]}
    check("seat3 共享 seat2 视野看到 u1（distance u3-u1 = 1）", "u1" in o3_enemy_ids, str(o3_enemy_ids))
    check("agent observe 仍遮蔽（players 空、无全局 units）",
          k.observe(st, 0)["visible"]["players"] == [] and "units" not in k.observe(st, 0)["visible"])

    print("[11] 事件 / AP 升档 / 战报")
    st = flat_state(k)
    check("开局 3 AP 且 ap_schedule = 3/4/5",
          st.ap == 3 and k.observe(st, 0)["visible"]["max_ap"] == 3
          and k.observe(st, 0)["visible"]["ap_schedule"] == [
              {"from_round": 1, "ap": 3}, {"from_round": 8, "ap": 4}, {"from_round": 15, "ap": 5}])
    check("R7 上限 3 / R8 上限 4 / R14 上限 4 / R15 上限 5",
          [k.observe(replace(st, round=r), 0)["visible"]["max_ap"] for r in (7, 8, 14, 15)] == [3, 4, 4, 5])
    st8 = flat_state(k)
    for _ in range(7):
        for _ in range(4):
            st8 = act(k, st8, st8.active, "END")
    check("进入第 8 大回合 AP 重置为 4 且有升档事件",
          st8.round == 8 and st8.ap == 4 and any("行动点上限提升" in e for e in st8.last_events),
          f"r={st8.round} ap={st8.ap} ev={st8.last_events[:3]}")
    for _ in range(7):
        for _ in range(4):
            st8 = act(k, st8, st8.active, "END")
    check("进入第 15 大回合 AP 重置为 5",
          st8.round == 15 and st8.ap == 5 and k.observe(st8, 0)["visible"]["max_ap"] == 5,
          f"r={st8.round} ap={st8.ap}")
    st5 = replace(flat_state(k), round=5)
    ei = k.observe(st5, 0)["visible"]["event"]
    check("event 带 desc 与当回合 effects", ei["id"] == "harvest" and ei["desc"]
          and ei["effects"] == {"farm_income": 2}, str(ei))
    st5c = replace(flat_state(k), round=9, events=("harvest", "conscription", "armament"))
    ei2 = k.observe(st5c, 0)["visible"]["event"]
    check("征兵令 effects 给出实际 recruit_cost=4",
          ei2["id"] == "conscription" and ei2["effects"] == {"recruit_cost": 4}, str(ei2))
    # 回合收益：第 1 回合 seat0 踩下农田后，下一回合轮到 seat0 时 +1 粮
    stn = flat_state(k)
    stn = replace(stn, nodes=(Node("f1", "farm", 5, 1, 0),))
    food_before = stn.food[0]
    for _ in range(4):
        stn = act(k, stn, stn.active, "END")
    check("第 2 回合 seat1 先手时 seat0 尚未收收益（顺位轮转）", stn.round == 2 and stn.active == 1 and stn.food[0] == food_before)
    for _ in range(3):
        stn = act(k, stn, stn.active, "END")
    check("轮到 seat0 时按名下农田 +1 粮", stn.active == 0 and stn.food[0] == food_before + 1,
          f"a={stn.active} food={stn.food}")
    check("seat1 名下无农田不产粮", stn.food[1] == 6)
    # 战报：新大回合清空
    stlog = flat_state(k)
    stlog = act(k, stlog, 0, "MOVE:u1:4,2")
    stlog = act(k, stlog, 0, "END")
    check("整回合战报保留多个动作", len(k.observe(stlog, 0)["visible"]["event_log"]) >= 2
          and any("移动到" in e for e in k.observe(stlog, 0)["visible"]["event_log"]))
    for _ in range(3):
        stlog = act(k, stlog, stlog.active, "END")
    log2 = k.observe(stlog, 0)["visible"]["event_log"]
    check("进入第 2 大回合后旧回合动作从战报清空",
          stlog.round == 2 and not any("移动到" in e for e in log2), str(log2[:3]))
    # 招兵位占满原因
    stfull = flat_state(k)
    stfull = replace(stfull, food=(6, 6, 6, 6), units=(
        Unit("u1", 0, 4, 1, 6, 6, 2),
        Unit("u5", 0, 3, 1, 6, 6, 2), Unit("u6", 0, 5, 1, 6, 6, 2),
        Unit("u7", 0, 4, 0, 6, 6, 2), Unit("u8", 0, 4, 2, 6, 6, 2),
    ) + default_units()[1:])
    yobs = k.observe(stfull, 0)["you"]
    check("招兵位占满时给出 recruit_blocked 原因",
          yobs["recruit_blocked"] == "no_empty_tile_near_capital"
          and not any(x.startswith("RECRUIT:") for x in k.observe(stfull, 0)["legal_actions"]))

    print("[12] 回合封顶 / 平局链")
    st = flat_state(k, rounds=1)
    for _ in range(4):
        st = act(k, st, st.active, "END")
    res = k.result(st)
    check("1 回合双方完全对称 → 平局：winner_team=None / end_reason=rounds / outcome=draw",
          k.is_terminal(st) and st.end_reason == "rounds" and st.winner_team is None
          and res["outcome"] == "draw", f"wt={st.winner_team} r={st.end_reason} res={res['outcome']}")
    st = replace(flat_state(k, rounds=1), nodes=(Node("f1", "farm", 5, 1, 0),))
    for _ in range(4):
        st = act(k, st, st.active, "END")
    res = k.result(st)
    check("20 回合封顶按队伍总分：team0 多 1 块农田 → winner_team=0",
          st.end_reason == "rounds" and st.winner_team == "0" and res["outcome"] == "win"
          and res["team_scores"]["0"] > res["team_scores"]["1"], str(res["team_scores"]))
    # 总分不等：team0 = seat0(1 田+兵=5) + seat1(兵=2) = 7；team1 = seat2(1 田 1 矿+兵=8) + seat3(兵=2) = 10
    st_tb = replace(flat_state(k, rounds=1),
                    nodes=(Node("f1", "farm", 5, 1, 0), Node("f2", "farm", 5, 2, 2), Node("m1", "mine", 6, 1, 2)),
                    objectives=("warlord",) * 4)
    for _ in range(4):
        st_tb = act(k, st_tb, st_tb.active, "END")
    check("总分不等时直接按总分定胜（team1 10 : 7）",
          st_tb.winner_team == "1" and k.result(st_tb)["team_scores"] == {"0": 7, "1": 10},
          f"wt={st_tb.winner_team} {k.result(st_tb)['team_scores']}")
    # 平局链第 1 级（阵营资源点合计）：总分同为 6，team0 有 2 块领地（无兵）、team1 有 0 块领地（3 个兵）→ team0 胜
    st_tb2 = replace(flat_state(k, rounds=1),
                     nodes=(Node("f1", "farm", 5, 1, 0), Node("m1", "mine", 6, 1, 0)),
                     objectives=("warlord",) * 4,
                     units=(Unit("u3", 2, 4, 7, 6, 6, 2), Unit("u5", 2, 4, 6, 6, 6, 2), Unit("u6", 2, 5, 7, 6, 6, 2)))
    for _ in range(4):
        st_tb2 = act(k, st_tb2, st_tb2.active, "END")
    res_tb2 = k.result(st_tb2)
    check("总分相同比阵营资源点合计：2 : 0 → team0 胜（血量少也先比领地）",
          st_tb2.winner_team == "0" and res_tb2["team_scores"] == {"0": 6, "1": 6},
          f"wt={st_tb2.winner_team} {res_tb2['team_scores']}")
    # 四级平局链走完仍相同 → 平局：两边各 1 块领地、各 2 兵；seat2 在第 1 回合开始时收 1 粮，预扣 1 粮使粮矿对齐
    st_tb3 = replace(flat_state(k, rounds=1),
                     nodes=(Node("f1", "farm", 5, 1, 0), Node("f2", "farm", 5, 2, 2)),
                     objectives=("warlord",) * 4, food=(6, 6, 5, 6))
    for _ in range(4):
        st_tb3 = act(k, st_tb3, st_tb3.active, "END")
    res_tb3 = k.result(st_tb3)
    check("四级平局链走完仍相同 → 平局（winner_team=None / outcome=draw）",
          st_tb3.winner_team is None and res_tb3["outcome"] == "draw"
          and res_tb3["team_scores"] == {"0": 7, "1": 7},
          f"wt={st_tb3.winner_team} scores={res_tb3['scores']}")

    print("[13] 非法动作兜底 / 非当前行动方")
    st = flat_state(k)
    stx = act(k, st, 1, "MOVE:u2:12,1")
    check("非当前行动方动作不生效（按 END 兜底换手）", stx.active == 1 and stx.ap == 3 and stx.tick == 1,
          f"a={stx.active} ap={stx.ap} t={stx.tick}")
    stx = act(k, st, 0, "NOT_A_REAL_ACTION")
    check("非法动作当 END 换手且不卡死", stx.active == 1 and any("非法动作兜底" in e for e in stx.last_events))
    stx = act(k, st, 0, "ATTACK:u1:CAPITAL:2")   # 不满足相邻 + 未达 6 块
    check("非法攻首都当 END 兜底", stx.active == 1 and stx.cap_hp[2] == 10)

    print("[14] 观战全局帧（spectate 无迷雾）")
    st = flat_state(k)
    st = replace(st, units=(Unit("u1", 0, 4, 1, 6, 6, 2), Unit("u2", 1, 13, 1, 6, 6, 2),
                            Unit("u3", 2, 4, 7, 6, 6, 2), Unit("u4", 3, 13, 7, 6, 6, 2)),
                  food=(9, 4, 5, 6), ore=(5, 3, 1, 2))
    out = k.spectate(st)
    vis = out.get("visible") or {}
    check("spectate 返回全局 visible", vis.get("spectator") is True and "you" not in out)
    check("全局帧含 4 座全部单位（无迷雾）",
          len(vis.get("units") or []) == 4 and {u["seat"] for u in vis["units"]} == {0, 1, 2, 3})
    check("全局帧含 4 座资源/密令/首都",
          len(vis.get("players") or []) == 4 and vis["players"][0]["food"] == 9
          and vis["players"][1]["ore"] == 3
          and all(p.get("objective", {}).get("desc") for p in vis["players"])
          and all(p.get("capital", {}).get("fortify_max") is not None for p in vis["players"]))
    check("全局帧 capitals 4 座、retaliate=3", len(vis["capitals"]) == 4
          and all(c["retaliate"] == 3 for c in vis["capitals"]))

    print("[15] 随机合法动作整局（确定性可收口）")
    for seed in (3, 7):
        st = k.init(seed, {}, 4)
        rng = random.Random(seed)
        guard = 0
        ok_legal = True
        while not k.is_terminal(st) and guard < 4000:
            guard += 1
            seat = st.active
            legal = k._legal_for(st, seat)
            act_str = rng.choice(legal)
            st = act(k, st, seat, act_str)
        check(f"seed {seed} 能收口（{guard} 步）", k.is_terminal(st) and st.end_reason in ("capital", "rounds"),
              f"reason={st.end_reason} round={st.round}")
        check(f"seed {seed} 非法兜底从未触发", not any("非法动作兜底" in e for e in st.event_log))

    print("[16] 内置 2v2 基线 bot 四座对打")
    try:
        from promoted_mini_civ_2v2_farmforge import handler
        for seed in (11, 22):
            st = k.init(seed, {}, 4)
            guard = 0
            bad = 0
            while not k.is_terminal(st) and guard < 4000:
                guard += 1
                seat = st.active
                obs = k.observe(st, seat)
                legal = obs["legal_actions"]
                try:
                    resp = handler(obs)
                    a = resp.get("action") if isinstance(resp, dict) else None
                except Exception:
                    a = None
                if a not in legal:
                    bad += 1
                    acts = [{"action": "STAY"} for _ in range(4)]
                    acts[seat] = {"action": "END"}
                    st = k.step(st, acts)
                else:
                    acts = [{"action": "STAY"} for _ in range(4)]
                    acts[seat] = {"action": a}
                    st = k.step(st, acts)
            check(f"seed {seed} bot 四座整局可收口（{guard} 步，reason={st.end_reason}）",
                  k.is_terminal(st) and bad == 0, f"bad={bad} reason={st.end_reason} round={st.round}")
    except Exception as exc:  # noqa: BLE001
        check("内置 2v2 基线 bot 可加载并对打", False, repr(exc))

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())