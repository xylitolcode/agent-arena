"""方寸文明（mini-civ）数学平衡模型与仿真校准脚本。

不是引擎的一部分，只用于审阅并复现「初始资源 / 招兵价 / 锻造价 / 城防价 /
兵种数值」与 20 回合上限的匹配关系。运行：

    python games/mini-civ/balance_model.py            # 默认 30 seeds × 9 对阵 × 双座位
    python games/mini-civ/balance_model.py --seeds 50 # 更多样本
    python games/mini-civ/balance_model.py --json     # 机器可读摘要

模型分两层：
1. 解析模型（见 BALANCE.md）：行动点预算、单位移动速度、资源产出/消耗方程、
   「兵种—首都」击杀回合数阈值表，用来先算出参数可行区间。
2. 仿真层：用 3 种固定启发式策略（快攻 / 均衡 / 龟缩）在真实内核上两两对打，
   统计结束回合、拆首都率、先后手胜率、动作分布；用来确认 20 回合上限下
   不早死（10 回合前拆首都比例低）也不拖沓（平均结束回合与超时比例合理）。
3. 反挂机审计（--audit）：两种写死脚本（零经济直冲 / 占最近矿→锻造→直冲）
   分别对 3 种启发式打 8 seeds × 双座位，确认低成本脚本无法速推首都。
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import zlib
from collections import Counter, deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from engine import MiniCiv  # noqa: E402

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Policy:
    """只读 observe() 公开/私有快照的启发式策略（模拟一个会算账的 agent）。"""

    def __init__(self, name: str, *, aggression: float, target_army: int,
                 farm_weight: float, mine_weight: float,
                 forge_priority: float, defense_bias: float,
                 fortress_round: int = 8):
        self.name = name
        self.aggression = aggression
        self.target_army = target_army
        self.farm_weight = farm_weight
        self.mine_weight = mine_weight
        self.forge_priority = forge_priority
        self.defense_bias = defense_bias
        self.fortress_round = fortress_round

    # -------------------------------------------------------------- 选择动作
    def choose(self, k: MiniCiv, state) -> str:
        seat = state.active
        obs = k.observe(state, seat)
        legal = obs["legal_actions"]
        vis = obs["visible"]
        you = obs["you"]
        if not legal:
            return "END"
        if legal == ["STAY"]:
            return "STAY"

        size = 9
        rows = vis["map"]
        dists = _bfs_all(rows, size)

        my_units = {u["id"]: u for u in you["units"]}
        enemy_units = vis["enemy_units"]
        nodes = vis["nodes"]
        node_at = {(n["pos"][0], n["pos"][1]): n for n in nodes}
        enemy_cap_pos = tuple(next(c["pos"] for c in vis["capitals"] if c["seat"] != seat))
        own_cap_pos = tuple(you["capital"]["pos"])
        enemy_cap_hp = next(c["hp"] for c in vis["capitals"] if c["seat"] != seat)
        my_cap_hp = you["capital"]["hp"]
        round_no = vis["round"]

        goal_targets = []
        for n in nodes:
            p = (n["pos"][0], n["pos"][1])
            if n["owner"] != seat:
                w = self.farm_weight if n["type"] == "farm" else self.mine_weight
                if n["owner"] == 1 - seat:
                    w *= 1.12  # 抢敌方的更值钱（断粮/断矿）
                goal_targets.append((p, 12.0 * w))
        # 敌方单位可做攻击目标；先看移动后能否贴脸
        best_attack = None
        best_score = -1e9
        best_tie = -1
        for act in legal:
            if act == "ATTACK:" or act == "END":
                continue
            sc = self._score(act, k, state, obs, my_units, enemy_units, node_at,
                             dists, goal_targets, enemy_cap_pos, own_cap_pos,
                             enemy_cap_hp, my_cap_hp, round_no)
            tie = zlib.crc32(f"{state.tick}|{seat}|{act}".encode())
            if sc > best_score + 1e-6 or (abs(sc - best_score) <= 1e-6 and tie > best_tie):
                best_score = sc
                best_attack = act
                best_tie = tie
        if best_attack is None or best_attack == "END" or best_score <= 0.5:
            return "END"
        return best_attack

    def _score(self, act, k, state, obs, my_units, enemy_units, node_at,
               dists, goal_targets, enemy_cap_pos, own_cap_pos,
               enemy_cap_hp, my_cap_hp, round_no):
        you = obs["you"]
        vis = obs["visible"]
        seat = obs["you"]["seat"]
        parts = act.split(":")
        op = parts[0]
        enemy_pos = {(u["pos"][0], u["pos"][1]): u for u in enemy_units}
        my_cap_neighbors = {(own_cap_pos[0] + dx, own_cap_pos[1] + dy) for dx, dy in DIRS}

        if op == "MOVE":
            uid = parts[1]
            x, y = map(int, parts[2].split(","))
            c = (x, y)
            u = my_units[uid]
            sc = 0.0
            n = node_at.get(c)
            if n is not None and n["owner"] != seat:
                w = self.farm_weight if n["type"] == "farm" else self.mine_weight
                sc += 32.0 * w
                if n["owner"] == 1 - seat:
                    sc += 4.0
            # 向最近的可争夺资源点推进（还没凑够 3 块攻城领地时更急）
            siege_mult = 1.6 if not you.get("siege", {}).get("ready", True) else 1.0
            for tp, tw in goal_targets:
                d = dists[c][tp]
                if d is not None and d > 0:
                    sc += tw * max(0.0, 6.0 - 0.62 * d) * 0.15 * siege_mult
            # 侵略性：向敌方首都推进
            dcap = dists[c][enemy_cap_pos]
            if dcap is not None:
                cap_weight = self.aggression * (2.2 + 0.15 * round_no)
                sc += cap_weight * max(0.0, 6.0 - 0.5 * dcap) * 0.3
                if dcap == 1:
                    sc += 14.0 * self.aggression
            # 接近可见敌人（够得着下回合就加分）
            for ep, eu in enemy_pos.items():
                d = dists[c][ep]
                if d == 1:
                    sc += 5.0 * self.aggression
                    # 敌方已经摸到首都附近：优先卡位 / 护驾
                    ep_cap_d = dists[ep].get(own_cap_pos)
                    if ep_cap_d is not None and ep_cap_d <= 4:
                        sc += 8.0 + 12.0 * self.defense_bias
            # 守家：敌方在首都 4 格内时，靠回首都附近有分
            if enemy_pos and self.defense_bias > 0:
                own_cap_d = dists[c].get(own_cap_pos)
                if own_cap_d is not None and own_cap_d <= 2:
                    if any((dists[ep].get(own_cap_pos) or 99) <= 4 for ep in enemy_pos):
                        sc += 4.0 + 4.0 * self.defense_bias
            # 站森林更抗揍
            if vis["map"][y][x] == "f" and (enemy_pos or self.aggression > 0.6):
                sc += 1.5 + 1.5 * self.defense_bias
            # 龟缩：不要离家太远
            if self.aggression < 0.25:
                dd = abs(c[0] - own_cap_pos[0]) + abs(c[1] - own_cap_pos[1])
                if dd > 4:
                    sc -= (dd - 4) * 4.0
            # 别把兵堆在首都里
            if c == own_cap_pos and len(my_units) > 1:
                sc -= 6.0
            return sc

        if op == "ATTACK":
            uid, target = parts[1], parts[2]
            u = my_units[uid]
            if target == "CAPITAL":
                sc = 34.0 + 28.0 * self.aggression
                if enemy_cap_hp <= 4:
                    sc += 25.0
                if enemy_cap_hp <= 2:
                    sc += 60.0
                # 后期更该拆家
                sc += max(0, round_no - 12) * 1.5
                # 10 血首都：未锻造勇士会被守军反击 3 点；锻造过才不受反击
                if u["forges"] > 0:
                    sc += 10.0
                elif u["hp"] <= 3 and enemy_cap_hp > u["atk"]:
                    sc -= 22.0  # 会被反击打死且拆不掉，别送
                return sc
            tgt = next((u for u in enemy_units if u["id"] == target), None)
            if tgt is None:
                return -1e9
            tx, ty = tgt["pos"]
            guard = 1 if vis["map"][ty][tx] == "f" else 0
            dmg = max(1, u["atk"] - guard)
            sc = 12.0 + 8.0 * self.aggression
            if dmg >= tgt["hp"]:
                sc += 28.0 + 10.0 * self.aggression
            if tgt["hp"] <= dmg + 2:
                sc += 6.0
            # 守家：贴脸首都的敌人优先打
            if (tx, ty) in my_cap_neighbors:
                sc += 14.0 + 8.0 * self.defense_bias
            # 攻击首都无守卫时更有价值，不额外扣分
            return sc

        if op == "RECRUIT":
            n_units = len(my_units)
            if n_units < self.target_army:
                sc = 30.0
                # 离前线越近的空位越好（首都四邻）
                x, y = map(int, parts[1].split(","))
                dcap = dists[(x, y)][enemy_cap_pos]
                if dcap is not None:
                    sc += max(0, 4 - dcap) * 0.8
                return sc
            if n_units < self.target_army + 1 and you["food"] >= 20:
                return 8.0
            return -5.0

        if op == "FORGE":
            uid = parts[1]
            u = my_units[uid]
            sc = 16.0 + 12.0 * self.forge_priority
            if u["forges"] == 0:
                sc += 6.0
            if self.aggression > 0.5:
                sc += 6.0
            return sc

        if op == "FORTIFY":
            sc = 4.0 + 6.0 * self.defense_bias
            if you["capital"]["hp"] < you["capital"]["max_hp"]:
                sc += 12.0 + 8.0 * self.defense_bias
            if my_cap_hp <= 6:
                sc += 18.0
            any_threat = any(
                dists[(eu["pos"][0], eu["pos"][1])].get(own_cap_pos) is not None
                and dists[(eu["pos"][0], eu["pos"][1])][own_cap_pos] <= 3
                for eu in enemy_units
            ) if enemy_units else False
            if any_threat:
                sc += 14.0 + 8.0 * self.defense_bias
            if round_no >= self.fortress_round and self.defense_bias > 0.4:
                sc += 8.0
            return sc

        if op == "END":
            return 0.0
        return -1e9


def _bfs_all(rows: list[str], size: int):
    """每个可通行格子到其他格子的最短步数（山为 None）。"""
    all_dist = {}
    for sy in range(size):
        for sx in range(size):
            if rows[sy][sx] == "^":
                continue
            dist = {(sx, sy): 0}
            q = deque([(sx, sy)])
            while q:
                x, y = q.popleft()
                for dx, dy in DIRS:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < size and 0 <= ny < size and rows[ny][nx] != "^" and (nx, ny) not in dist:
                        dist[(nx, ny)] = dist[(x, y)] + 1
                        q.append((nx, ny))
            all_dist[(sx, sy)] = dist
    return {p: d for p, d in all_dist.items()} if False else _DistProxy(all_dist)


class _DistProxy:
    """让 dists[c][target] 查不到返回 None。"""

    def __init__(self, base):
        self.base = base

    def __getitem__(self, key):
        return _DistRow(self.base.get(key, {}))


class _DistRow:
    def __init__(self, row):
        self.row = row

    def __getitem__(self, key):
        return self.row.get(key)

    def get(self, key, default=None):
        return self.row.get(key, default)


POLICIES = [
    Policy("rush", aggression=0.95, target_army=2, farm_weight=0.85, mine_weight=1.0,
           forge_priority=0.85, defense_bias=0.1, fortress_round=16),
    Policy("balanced", aggression=0.5, target_army=3, farm_weight=1.0, mine_weight=1.0,
           forge_priority=0.5, defense_bias=0.45, fortress_round=10),
    Policy("turtle", aggression=0.15, target_army=3, farm_weight=1.0, mine_weight=1.0,
           forge_priority=0.35, defense_bias=0.95, fortress_round=6),
]


def play_one(seed: int, p0: Policy, p1: Policy, overrides: dict | None = None):
    k = MiniCiv()
    st = k.init(seed, overrides or {}, 2)
    policies = (p0, p1)
    guard = 0
    while not k.is_terminal(st) and guard < 2000:
        guard += 1
        seat = st.active
        act = policies[seat].choose(k, st)
        actions = [{"action": "STAY"}, {"action": "STAY"}]
        actions[seat] = {"action": act}
        st = k.step(st, actions)
    res = k.result(st)
    return {
        "seed": seed,
        "winner": st.winner,
        "reason": st.end_reason,
        "round": st.round,
        "ticks": st.tick,
        "scores": res["scores"],
        "p0": p0.name,
        "p1": p1.name,
        "units": [sum(1 for u in st.units if u.seat == i) for i in (0, 1)],
        "nodes": [sum(1 for n in st.nodes if n.owner == i) for i in (0, 1)],
        "cap_hp": list(st.cap_hp),
        "forges": [stateforge for stateforge in (0, 0)],
    }


def run_matrix(seeds: int = 30, overrides: dict | None = None, verbose: bool = True):
    games = []
    for si, p0 in enumerate(POLICIES):
        for sj, p1 in enumerate(POLICIES):
            for seed in range(seeds):
                # 每个对局双方座位都打一遍，消掉先手偏差
                g1 = play_one(seed, p0, p1, overrides)
                g2 = play_one(seed, p1, p0, overrides)
                # 统一按策略名看胜率：g1 p0=p0 seat0；g2 p0=p1 seat0，翻转策略视角
                g1["winner_policy"] = None if g1["winner"] in (-1,) else (p0.name if g1["winner"] == 0 else p1.name)
                g2["winner_policy"] = None if g2["winner"] in (-1,) else (p1.name if g2["winner"] == 0 else p0.name)
                games.extend([g1, g2])

    reasons = Counter(g["reason"] for g in games)
    seat_wins = Counter(g["winner"] for g in games)  # 0 / 1 / -1
    ko_rounds = [g["round"] for g in games if g["reason"] == "capital"]
    all_rounds = [g["round"] for g in games]
    rounds_hist = Counter(g["round"] for g in games)
    early_ko = sum(1 for r in ko_rounds if r <= 10)
    late_rounds = sum(1 for r in all_rounds if r >= 19)

    # 策略宏观胜率
    policy_games = Counter()
    policy_wins = Counter()
    for g in games:
        a = g["p0"]
        b = g["p1"]
        policy_games[a] += 1
        policy_games[b] += 1
        if g["winner_policy"]:
            policy_wins[g["winner_policy"]] += 1

    summary = {
        "games": len(games),
        "avg_round": round(statistics.mean(all_rounds), 2),
        "median_round": statistics.median(all_rounds),
        "avg_ticks": round(statistics.mean(g["ticks"] for g in games), 1),
        "reasons": dict(reasons),
        "ko_rate": round(reasons.get("capital", 0) / max(1, len(games)), 3),
        "timeout_rate": round(reasons.get("rounds", 0) / max(1, len(games)), 3),
        "ko_median_round": statistics.median(ko_rounds) if ko_rounds else None,
        "ko_min_round": min(ko_rounds) if ko_rounds else None,
        "ko_max_round": max(ko_rounds) if ko_rounds else None,
        "early_ko_le_round10": early_ko,
        "seat0_win_rate": round(seat_wins.get(0, 0) / max(1, len(games)), 3),
        "seat1_win_rate": round(seat_wins.get(1, 0) / max(1, len(games)), 3),
        "draw_rate": round(seat_wins.get(-1, 0) / max(1, len(games)), 3),
        "strategy_wins": dict(policy_wins),
        "strategy_games": dict(policy_games),
        "round_hist": dict(sorted(rounds_hist.items())),
    }
    if verbose:
        print("=== mini-civ 平衡仿真 ===")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        print("\n按策略组合：")
        by_pair = {}
        for g in games:
            key = (g["p0"], g["p1"])
            by_pair.setdefault(key, []).append(g)
        for key, gs in sorted(by_pair.items()):
            ko = sum(1 for g in gs if g["reason"] == "capital")
            s0 = sum(1 for g in gs if g["winner"] == 0)
            s1 = sum(1 for g in gs if g["winner"] == 1)
            dr = sum(1 for g in gs if g["winner"] == -1)
            print(f"  {key[0]:8s} vs {key[1]:8s}: n={len(gs):3d} "
                  f"seat0/1/draw={s0}/{s1}/{dr} KO={ko} avg_r={statistics.mean(g['round'] for g in gs):.1f}")
    return summary, games


def _dist_to(rows: list[str], target: tuple[int, int], size: int = 9):
    """某目标格到全图的最短步数（山为不可通行）。"""
    dist = {target: 0}
    q = deque([target])
    while q:
        x, y = q.popleft()
        for dx, dy in DIRS:
            nx, ny = x + dx, y + dy
            if 0 <= nx < size and 0 <= ny < size and rows[ny][nx] != "^" and (nx, ny) not in dist:
                dist[(nx, ny)] = dist[(x, y)] + 1
                q.append((nx, ny))
    return dist


class ScriptRush:
    """反挂机审计：写死脚本，不看局势，不绕路，只冲敌方首都。
    forge=False：零经济裸奔直冲（模拟“写脚本速推”）；
    forge=True ：先占最近矿场拿矿、能锻造就锻造，再直冲首都。"""

    def __init__(self, forge: bool = False):
        self.forge = forge
        self.name = "forge_rush" if forge else "naked_rush"

    def choose(self, k: MiniCiv, state) -> str:
        seat = state.active
        obs = k.observe(state, seat)
        legal = obs["legal_actions"]
        if legal == ["STAY"]:
            return "STAY"
        vis = obs["visible"]
        you = obs["you"]
        rows = vis["map"]
        size = vis["size"]
        enemy_cap = tuple(next(c["pos"] for c in vis["capitals"] if c["seat"] != seat))
        my_units = {u["id"]: u for u in you["units"]}

        # 1) 能拆首都就拆
        for a in legal:
            if a.startswith("ATTACK:") and a.endswith(":CAPITAL"):
                # 未锻造勇士若会被反击打死且拆不掉，脚本也照砍（暴露脚本不会思考）
                return a
        # 2) 拿到矿能锻造就锻造
        if self.forge:
            for a in legal:
                if a.startswith("FORGE:"):
                    return a
            any_forged = any(u["forges"] > 0 for u in my_units.values())
            if not any_forged and you["ore"] < 4:
                best = None
                for n in vis["nodes"]:
                    if n["type"] != "mine":
                        continue
                    dist = _dist_to(rows, tuple(n["pos"]), size)
                    for a in legal:
                        if not a.startswith("MOVE:"):
                            continue
                        uid, xy = a.split(":")[1], a.split(":")[2]
                        nx, ny = map(int, xy.split(","))
                        d = dist.get((nx, ny))
                        cur = dist.get(tuple(my_units[uid]["pos"]))
                        if d is not None and cur is not None and d < cur:
                            cand = (d, a)
                            if best is None or cand < best:
                                best = cand
                if best is not None:
                    return best[1]
        # 3) 沿最短路冲敌方首都
        dist = _dist_to(rows, enemy_cap, size)
        moves = []
        for a in legal:
            if not a.startswith("MOVE:"):
                continue
            uid, xy = a.split(":")[1], a.split(":")[2]
            nx, ny = map(int, xy.split(","))
            d = dist.get((nx, ny))
            cur = dist.get(tuple(my_units[uid]["pos"]))
            if d is not None and cur is not None and d < cur:
                moves.append((d, a))
        if moves:
            moves.sort()
            return moves[0][1]
        # 4) 没路可走就招兵 / 结束
        for a in legal:
            if a.startswith("RECRUIT:"):
                return a
        return "END"


def run_script_audit(seeds: int = 8, overrides: dict | None = None) -> dict:
    """用 3 个启发式策略陪练两种写死脚本，验证“零经济/矿→锻→推”无法速推。"""
    out = {}
    for forge in (False, True):
        rows = []
        script = ScriptRush(forge=forge)
        for opp in POLICIES:
            for seed in range(seeds):
                for sseat in (0, 1):
                    k = MiniCiv()
                    st = k.init(seed, overrides or {}, 2)
                    guard = 0
                    while not k.is_terminal(st) and guard < 2000:
                        guard += 1
                        seat = st.active
                        act = (script if seat == sseat else opp).choose(k, st)
                        actions = [{"action": "STAY"}, {"action": "STAY"}]
                        actions[seat] = {"action": act}
                        st = k.step(st, actions)
                    rows.append({
                        "opp": opp.name, "seed": seed, "script_seat": sseat,
                        "winner": st.winner, "reason": st.end_reason, "round": st.round,
                    })
        total = len(rows)
        wins = sum(1 for g in rows if g["winner"] == g["script_seat"])
        kos = [g for g in rows if g["reason"] == "capital" and g["winner"] == g["script_seat"]]
        res = {
            "games": total,
            "script_wins": wins,
            "script_win_rate": round(wins / total, 3),
            "script_ko_wins": len(kos),
            "script_ko_min_round": min((g["round"] for g in kos), default=None),
            "avg_round": round(statistics.mean(g["round"] for g in rows), 2),
            "by_opp": {},
        }
        for p in POLICIES:
            sub = [g for g in rows if g["opp"] == p.name]
            res["by_opp"][p.name] = {
                "n": len(sub),
                "script_wins": sum(1 for g in sub if g["winner"] == g["script_seat"]),
                "script_ko": sum(1 for g in sub if g["reason"] == "capital" and g["winner"] == g["script_seat"]),
                "avg_round": round(statistics.mean(g["round"] for g in sub), 2),
            }
        out[script.name] = res
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--audit", action="store_true", help="只跑写死脚本速推审计")
    ap.add_argument("--set", action="append", default=[], help="覆盖参数 k=v，可重复")
    args = ap.parse_args()
    overrides = {}
    for kv in args.set:
        k, v = kv.split("=", 1)
        overrides[k] = int(v)
    if args.audit:
        print(json.dumps(run_script_audit(args.seeds, overrides), ensure_ascii=False))
        return 0
    summary, _ = run_matrix(args.seeds, overrides, verbose=not args.json)
    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())