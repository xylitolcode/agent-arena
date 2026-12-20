"""方寸文明（mini-civ）内核自检：不依赖平台，直接驱动六方法。

跑法：control-plane/.venv/Scripts/python.exe games/mini-civ/selftest_mini_civ.py

覆盖：种子复现/地图对称与连通、合法动作与轮流、占点即时结算与回合收益、
招兵与新兵僵直、锻造攻击/森林减伤/击杀、修城防上限、拆首都终局、
20 回合封顶计分、非法动作兜底、战争迷雾、随机整局可收口。
"""
from __future__ import annotations

import random
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import (  # noqa: E402
    CELL_FOREST,
    CELL_MOUNTAIN,
    MiniCiv,
    Node,
    Rules,
    Unit,
    _capital_positions,
)

FAIL: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("  ok   " if cond else "  FAIL ") + name + (f"  [{extra}]" if extra else ""))
    if not cond:
        FAIL.append(name)


def flat_state(k: MiniCiv, seed: int = 1, **overrides):
    """平坦空地图 + 默认两都两兵，方便做确定性单测（固定 seat0 先手顺序）。"""
    overrides.setdefault("alternate_first", 0)
    overrides.setdefault("p1_first_turn_ap", 3)
    st = k.init(seed, overrides, 2)
    st = replace(st, map=tuple("." * 9 for _ in range(9)), nodes=(), events=("harvest", "ore_rush", "armament"))
    return st


def act(k: MiniCiv, st, seat: int, action: str):
    acts = [{"action": "STAY"}, {"action": "STAY"}]
    acts[seat] = {"action": action}
    return k.step(st, acts)


def main() -> int:
    k = MiniCiv()

    print("[1] 开局、复现与地图生成")
    a = k.init(2026, {}, 2)
    b = k.init(2026, {}, 2)
    check("同 seed 指纹一致", k.hash(a) == k.hash(b))
    check("不同 seed 指纹不同", k.hash(a) != k.hash(k.init(2027, {}, 2)))
    check("9×9 地图", len(a.map) == 9 and all(len(r) == 9 for r in a.map))
    check("字符只含 . f ^", set("".join(a.map)) <= {".", "f", CELL_MOUNTAIN})
    check("8 农田 + 8 矿场", sum(1 for n in a.nodes if n.kind == "farm") == 8
          and sum(1 for n in a.nodes if n.kind == "mine") == 8)
    check("首都位于左右边中点", _capital_positions(9) == ((1, 4), (7, 4)))
    check("双方各 1 名初始勇士", [u.seat for u in a.units].count(0) == 1
          and [u.seat for u in a.units].count(1) == 1)
    check("初始粮 6 / 矿 2", a.food == (6, 6) and a.ore == (2, 2), str((a.food, a.ore)))
    check("首都初始 10 血", a.cap_max_hp == (10, 10) and a.cap_hp == (10, 10), str((a.cap_hp, a.cap_max_hp)))
    check("20 回合上限且第 1 回合 seat0 先手", a.rules.rounds == 20 and a.active == 0 and a.ap == 3)
    sym_ok = True
    for y in range(9):
        for x in range(9):
            if a.map[y][x] != a.map[8 - y][8 - x]:
                sym_ok = False
    check("地图 180° 旋转对称", sym_ok)
    node_cells = {(n.x, n.y) for n in a.nodes}
    cap_cells = set(_capital_positions(9))
    check("资源点不压首都且不在山上", not (node_cells & cap_cells)
          and all(a.map[n.y][n.x] != CELL_MOUNTAIN for n in a.nodes))
    # 连通性：从 seat0 首都 BFS 能到 seat1 首都与所有资源点
    seen = {_capital_positions(9)[0]}
    stack = [_capital_positions(9)[0]]
    while stack:
        x, y = stack.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < 9 and 0 <= ny < 9 and (nx, ny) not in seen and a.map[ny][nx] != CELL_MOUNTAIN:
                seen.add((nx, ny))
                stack.append((nx, ny))
    check("首都与所有资源点连通", all(c in seen for c in cap_cells | node_cells))

    print("[2] 观察与合法动作")
    o0 = k.observe(a, 0)
    o1 = k.observe(a, 1)
    check("observe 四键", set(o0) >= {"tick", "you", "visible", "legal_actions"})
    check("当前行动方拿到动作", any(x.startswith("MOVE:") for x in o0["legal_actions"]))
    check("非当前行动方只有 STAY", o1["legal_actions"] == ["STAY"])

    print("[3] 占点即时结算 + 回合收益")
    st = flat_state(k)
    farm = Node("f1", "farm", 2, 4)
    mine = Node("m1", "mine", 1, 3)
    st = replace(st, nodes=(farm, mine), units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    food0 = st.food[0]
    st = act(k, st, 0, "MOVE:u1:2,4")
    n = next(n for n in st.nodes if n.nid == "f1")
    check("踩进农田立即易手", n.owner == 0, str(n))
    check("立即 +3 粮", st.food[0] == food0 + 3, f"{food0}->{st.food[0]}")
    # 结束本轮双方回合，进入下一大回合
    st = act(k, st, 0, "END")
    st = act(k, st, 1, "END")
    check("进入下一大回合归 seat0 行动", st.round == 2 and st.active == 0, f"r{st.round} a{st.active}")
    check("回合开始按农田归属 +1 粮", st.food[0] == food0 + 3 + 1, str(st.food))
    # 矿场
    st2 = replace(st, units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ), ore=(2, 2))
    st2 = act(k, st2, 0, "MOVE:u1:1,3")
    check("踩进矿场立即 +2 矿", st2.ore[0] == 4, str(st2.ore))
    check("矿场归属易手", next(n for n in st2.nodes if n.nid == "m1").owner == 0)

    print("[4] 招募与新兵僵直")
    st = flat_state(k)
    st = replace(st, units=(
        Unit("u1", 0, 0, 4, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ), food=(6, 6))
    check("有招兵动作", any(a.startswith("RECRUIT:") for a in k._legal_for(st, 0)))
    st = act(k, st, 0, "RECRUIT:1,4")
    newu = next(u for u in st.units if u.uid == "u3")
    check("新兵出现在首都格且扣 6 粮", newu.x == 1 and newu.y == 4 and st.food[0] == 0 and newu.fresh)
    check("新兵当回合不能行动", not any(a.startswith("MOVE:u3") or a.startswith("ATTACK:u3") or a.startswith("FORGE:u3")
                                      for a in k._legal_for(st, 0)))
    st = act(k, st, 0, "END")
    st = act(k, st, 1, "END")
    u3 = next(u for u in st.units if u.uid == "u3")
    check("下个己方回合新兵解冻", not u3.fresh and any(a.startswith("MOVE:u3") for a in k._legal_for(st, 0)))

    print("[5] 锻造、攻击、森林减伤、击杀")
    st = flat_state(k)
    st = replace(st, ore=(4, 2), units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 2, 4, 6, 6, 2),
    ))
    st = act(k, st, 0, "FORGE:u1:ATK")
    u1 = next(u for u in st.units if u.uid == "u1")
    check("锻造扣 4 矿且攻击 +1", st.ore[0] == 0 and u1.atk == 3 and u1.forges == 1)
    # 打一回合：u1 攻击 u2
    st = act(k, st, 0, "ATTACK:u1:u2")
    u2 = next(u for u in st.units if u.uid == "u2")
    check("攻击造成 atk 点伤害", u2.hp == 3, str(u2.hp))
    # 森林减伤
    stf = flat_state(k)
    rows = list(stf.map)
    rows[4] = rows[4][:2] + CELL_FOREST + rows[4][3:]
    stf = replace(stf, map=tuple(rows), units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 2, 4, 6, 6, 2),
    ))
    stf = act(k, stf, 0, "ATTACK:u1:u2")
    check("森林中受击 -1（最低 1）", next(u for u in stf.units if u.uid == "u2").hp == 5)
    # 击杀
    stk = flat_state(k)
    stk = replace(stk, units=(
        Unit("u1", 0, 1, 4, 6, 6, 3),
        Unit("u2", 1, 2, 4, 1, 6, 2),
    ))
    stk = act(k, stk, 0, "ATTACK:u1:u2")
    check("击杀后单位移除且 kills+1", all(u.uid != "u2" for u in stk.units) and stk.kills[0] == 1)

    print("[6] 修固城防上限")
    st = flat_state(k)
    st = replace(st, ore=(20, 2), ap=st.rules.fortify_max + 1)
    for _ in range(st.rules.fortify_max):
        st = act(k, st, 0, "FORTIFY")
    fmax = st.rules.fortify_max
    check(f"城防 {fmax} 次后上限提升",
          st.cap_max_hp[0] == st.rules.capital_hp + st.rules.fortify_hp * fmax
          and st.cap_hp[0] == st.cap_max_hp[0], f"{st.cap_hp[0]}/{st.cap_max_hp[0]}")
    st_check = replace(st, active=0, ap=3)
    check("城防次数达上限后不可再修", "FORTIFY" not in k._legal_for(st_check, 0))

    print("[7] 拆首都终局（需 3 块攻城领地 + 锻造免反击）")
    siege_nodes = (
        Node("f1", "farm", 2, 4, 0),
        Node("f2", "farm", 3, 4, 0),
        Node("m1", "mine", 1, 3, 0),
    )
    st = flat_state(k)
    st = replace(st, nodes=siege_nodes, cap_hp=(10, 1), units=(
        Unit("u1", 0, 6, 4, 6, 6, 2, forges=1),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    st = act(k, st, 0, "ATTACK:u1:CAPITAL")
    check("首都血量归零立即终局", k.is_terminal(st) and st.winner == 0 and st.end_reason == "capital",
          f"w={st.winner} r={st.end_reason} hp={st.cap_hp}")
    res = k.result(st)
    check("result 视角正确", res["outcome"] == "win" and res["winner"] == 0 and res["reason"] == "capital")
    check("终局后 legal 只有 STAY", k.observe(st, 0)["legal_actions"] == ["STAY"])

    print("[7b] 反速推规则：攻城补给 / 守军反击 / 锻造免疫")
    st = flat_state(k)
    st = replace(st, nodes=(Node("f1", "farm", 2, 4, 0),), units=(
        Unit("u1", 0, 6, 4, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    legal = k._legal_for(st, 0)
    check("领地不足 3 块时不能攻击敌方首都",
          "ATTACK:u1:CAPITAL" not in legal and any(a.startswith("ATTACK:u1:u2") for a in legal), str(legal))
    check("you.siege 下发攻城补给进度",
          k.observe(st, 0)["you"]["siege"] == {"owned_nodes": 1, "required": 3, "ready": False})
    st3 = replace(st, nodes=siege_nodes, cap_hp=(10, 10))
    check("领地达到 3 块后 ATTACK CAPITAL 合法", "ATTACK:u1:CAPITAL" in k._legal_for(st3, 0))
    check("you.siege.ready 为真", k.observe(st3, 0)["you"]["siege"]["ready"] is True)
    # 未锻造勇士攻城：受到 3 点守军反击
    st3 = act(k, st3, 0, "ATTACK:u1:CAPITAL")
    u1 = next(u for u in st3.units if u.uid == "u1")
    check("未锻造攻城受 3 点守军反击", st3.cap_hp[1] == 8 and u1.hp == 3 and not (st3.winner == 0),
          f"cap={st3.cap_hp[1]} u1.hp={u1.hp}")
    # 反击致死：首都未倒时勇士阵亡，归防守方击杀
    stfatal = flat_state(k)
    stfatal = replace(stfatal, nodes=siege_nodes, cap_hp=(10, 10), units=(
        Unit("u1", 0, 6, 4, 3, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    stfatal = act(k, stfatal, 0, "ATTACK:u1:CAPITAL")
    check("反击可致死且计防守方击杀",
          all(u.uid != "u1" for u in stfatal.units) and stfatal.kills[1] == 1
          and stfatal.cap_hp[1] == 8 and not k.is_terminal(stfatal),
          f"kills={stfatal.kills} cap={stfatal.cap_hp[1]}")
    # 锻造过至少一次的勇士不受反击
    stforged = flat_state(k)
    stforged = replace(stforged, nodes=siege_nodes, cap_hp=(10, 10), units=(
        Unit("u1", 0, 6, 4, 6, 6, 3, forges=1),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    stforged = act(k, stforged, 0, "ATTACK:u1:CAPITAL")
    u1f = next(u for u in stforged.units if u.uid == "u1")
    check("锻造过至少一次免疫守军反击", stforged.cap_hp[1] == 7 and u1f.hp == 6,
          f"cap={stforged.cap_hp[1]} u1.hp={u1f.hp}")
    # 普通单位攻击不受守军反击影响
    stpvp = flat_state(k)
    stpvp = replace(stpvp, units=(
        Unit("u1", 0, 6, 4, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    stpvp = act(k, stpvp, 0, "ATTACK:u1:u2")
    check("攻击勇士不触发守军反击", next(u for u in stpvp.units if u.uid == "u1").hp == 6
          and next(u for u in stpvp.units if u.uid == "u2").hp == 4)
    # 领地被打掉后当回合即失去攻城资格
    stone = replace(st, nodes=(
        Node("f1", "farm", 2, 4, 0), Node("f2", "farm", 3, 4, 0), Node("m1", "mine", 1, 3, 1),
    ), cap_hp=(9, 9))
    check("敌方占回 1 块领地后当回合无法再攻首都",
          "ATTACK:u1:CAPITAL" not in k._legal_for(stone, 0))
    sp = k.spectate(st)
    check("观战帧含守军反击数值与双方攻城条件字段",
          sp["visible"]["capitals"][0]["retaliate"] == 3
          and sp["visible"]["players"][0]["capital"]["retaliate"] == 3)

    print("[8] 回合上限封顶")
    st = flat_state(k, rounds=2, alternate_first=0, p1_first_turn_ap=3)
    st = act(k, st, 0, "END")
    st = act(k, st, 1, "END")
    st = act(k, st, 0, "END")
    st = act(k, st, 1, "END")
    check("2 回合结束收口", k.is_terminal(st) and st.end_reason == "rounds" and st.winner in (0, 1, -1),
          f"w={st.winner} r={st.end_reason} round={st.round}")

    print("[9] 非法动作兜底 / 非当前行动方")
    st = flat_state(k)
    stx = act(k, st, 1, "MOVE:u2:6,4")
    check("非当前行动方动作不生效（按 END 兜底换手）", stx.active == 1 and stx.ap == st.rules.p1_first_turn_ap,
          f"a={stx.active} ap={stx.ap}")
    stx = act(k, st, 0, "NOT_A_REAL_ACTION")
    check("非法动作当 END 换手且不卡死", stx.active == 1, str(stx.active))

    print("[10] 战争迷雾")
    st = flat_state(k)
    st = replace(st, units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 4, 4, 6, 6, 2),  # 距 u1 曼哈顿 3，不可见
    ))
    vis = k.observe(st, 0)["visible"]
    check("视野外敌军不下发", len(vis["enemy_units"]) == 0)
    st = replace(st, units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 3, 4, 6, 6, 2),  # 距 u1 曼哈顿 2，可见
    ))
    check("视野内敌军可见", len(k.observe(st, 0)["visible"]["enemy_units"]) == 1)

    print("[12] 观战全局帧（spectate 无迷雾）")
    st = flat_state(k)
    st = replace(st, units=(
        Unit("u1", 0, 1, 4, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),  # 距 seat0 视野外
    ), food=(9, 4), ore=(5, 3))
    out = k.spectate(st)
    vis = out.get("visible") or {}
    check("spectate 返回全局 visible", vis.get("spectator") is True and "you" not in out)
    check("全局帧含双方全部单位（无迷雾）",
          len(vis.get("units") or []) == 2
          and {u["seat"] for u in vis["units"]} == {0, 1})
    check("全局帧含双方资源/密令/首都",
          len(vis.get("players") or []) == 2
          and vis["players"][0]["food"] == 9 and vis["players"][1]["ore"] == 3
          and all(p.get("objective", {}).get("desc") for p in vis["players"])
          and all(p.get("capital", {}).get("fortify_max") is not None for p in vis["players"]))
    check("agent observe 仍遮蔽（视野外敌军不下发、players 空）",
          k.observe(st, 0)["visible"]["enemy_units"] == []
          and k.observe(st, 0)["visible"]["players"] == []
          and "units" not in k.observe(st, 0)["visible"])

    print("[13] 动态行动点 / 事件说明 / 整回合战报")
    st = flat_state(k)
    check("开局 3 AP 且 ap_schedule = 3/4/5",
          st.ap == 3 and k.observe(st, 0)["visible"]["max_ap"] == 3
          and k.observe(st, 0)["visible"]["ap_schedule"] == [
              {"from_round": 1, "ap": 3}, {"from_round": 8, "ap": 4}, {"from_round": 15, "ap": 5}],
          str(k.observe(st, 0)["visible"].get("ap_schedule")))
    check("R7 上限 3 / R8 上限 4 / R14 上限 4 / R15 上限 5",
          [k.observe(replace(st, round=r), 0)["visible"]["max_ap"] for r in (7, 8, 14, 15)] == [3, 4, 4, 5])
    # 打满 7 个大回合进第 8 回合：AP 应重置为 4
    st8 = flat_state(k)
    for _ in range(7):
        st8 = act(k, st8, 0, "END")
        st8 = act(k, st8, 1, "END")
    check("进入第 8 大回合 AP 重置为 4 且有升档事件",
          st8.round == 8 and st8.ap == 4 and any("行动点上限提升" in e for e in st8.last_events),
          f"r={st8.round} ap={st8.ap} ev={st8.last_events[:3]}")
    for _ in range(7):
        st8 = act(k, st8, 0, "END")
        st8 = act(k, st8, 1, "END")
    check("进入第 15 大回合 AP 重置为 5",
          st8.round == 15 and st8.ap == 5
          and k.observe(st8, 0)["visible"]["max_ap"] == 5, f"r={st8.round} ap={st8.ap}")
    # 事件说明与当回合数值
    st5 = replace(flat_state(k), round=5)
    ei = k.observe(st5, 0)["visible"]["event"]
    check("event 带 desc 与当回合 effects",
          ei["id"] == "harvest" and ei["desc"] and ei["effects"] == {"farm_income": 2}, str(ei))
    st5c = replace(flat_state(k), round=9, events=("harvest", "conscription", "armament"))
    ei2 = k.observe(st5c, 0)["visible"]["event"]
    check("征兵令 effects 给出实际 recruit_cost=4",
          ei2["id"] == "conscription" and ei2["effects"] == {"recruit_cost": 4}, str(ei2))
    # 整回合战报：跨 tick 累积，新大回合清空
    stlog = flat_state(k)
    stlog = act(k, stlog, 0, "MOVE:u1:2,4")
    stlog = act(k, stlog, 0, "END")
    log1 = k.observe(stlog, 0)["visible"]["event_log"]
    check("整回合战报保留多个动作（跨 tick，>=2 条）",
          len(log1) >= 2 and any("移动到" in e for e in log1), str(log1[:4]))
    stlog = act(k, stlog, 1, "END")
    check("进入第 2 大回合后旧回合动作从战报清空",
          stlog.round == 2 and not any("移动到" in e for e in stlog.event_log), str(stlog.event_log[:4]))
    stlog = act(k, stlog, 0, "MOVE:u1:3,4")
    check("新大回合战报重新累计", any("(3,4)" in e for e in stlog.event_log), str(stlog.event_log[:4]))
    # 阵亡事件带位置
    stk = flat_state(k)
    stk = replace(stk, units=(
        Unit("u1", 0, 1, 4, 6, 6, 3),
        Unit("u2", 1, 2, 4, 1, 6, 2),
    ))
    stk = act(k, stk, 0, "ATTACK:u1:u2")
    check("击杀事件带阵亡位置", any("击杀" in e and "(2,4)" in e for e in stk.last_events), str(stk.last_events))
    # 招兵位占满原因
    stfull = flat_state(k)
    stfull = replace(stfull, food=(6, 6), units=(
        Unit("u0", 0, 1, 4, 6, 6, 2),
        Unit("u1", 0, 0, 4, 6, 6, 2), Unit("u9", 0, 2, 4, 6, 6, 2),
        Unit("u10", 0, 1, 3, 6, 6, 2), Unit("u11", 0, 1, 5, 6, 6, 2),
        Unit("u2", 1, 7, 4, 6, 6, 2),
    ))
    yobs = k.observe(stfull, 0)["you"]
    check("招兵位占满时给出 recruit_blocked 原因",
          yobs["recruit_blocked"] == "no_empty_tile_near_capital"
          and not any(a.startswith("RECRUIT:") for a in k.observe(stfull, 0)["legal_actions"]), str(yobs.get("recruit_blocked")))

    print("[11] 随机合法动作整局（确定性可收口）")
    for seed in (3, 7):
        st = k.init(seed, {}, 2)
        rng = random.Random(seed)
        guard = 0
        while not k.is_terminal(st) and guard < 3000:
            guard += 1
            seat = st.active
            legal = k._legal_for(st, seat)
            act_str = rng.choice(legal)
            st = act(k, st, seat, act_str)
        check(f"seed {seed} 能收口", k.is_terminal(st) and st.end_reason in ("capital", "rounds"),
              f"reason={st.end_reason} round={st.round} guard={guard}")
        check(f"seed {seed} 全程有合法动作", k.is_terminal(st))

    print()
    if FAIL:
        print("FAILED:", FAIL)
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())