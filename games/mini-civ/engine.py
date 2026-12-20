"""方寸文明（mini-civ）内核：9×9 迷雾回合制 1v1 文明微缩对战。

首版规则要点：
- 固定 2 座；内置 1 档基线「耕战蓄势」（manifest builtins）；20 个大回合，行动点按大回合动态上涨（默认 R1-7 3 AP / R8-14 4 AP / R15-20 5 AP）；
  先后手轮换（奇数回合 seat0 先、偶数回合 seat1 先）。
- 地图按 seed 生成 180° 旋转对称：平原 / 森林（受击减 1）/ 山（阻挡）；
  8 块农田 + 8 块矿场：踩进非己方资源点立即易手并结算占领奖励，之后每回合开始按归属产出。
- 粮食招募勇士（新兵当回合不能行动）；矿石可用于「锻造攻击」或「修城防」。
- 战争迷雾（视野曼哈顿 2）、私密目标密令、第 5/9/13 大回合公共事件、拆首都直接胜，
  打满 20 回合按文明分 + 密令判定。
- 一次平台动作 = 一个原子操作（MOVE / ATTACK / RECRUIT / FORGE / FORTIFY / END）；
  AP 归零自动换手。纯标准库、无随机结算，同 seed 同动作序列逐拍可复现。

契约：arena_engine.GameKernel 六方法；状态 frozen dataclass。
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import asdict, dataclass, replace

from arena_engine.kernel import GameKernel

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
CELL_FOREST = "f"
CELL_MOUNTAIN = "^"

EVENT_NAMES = {
    "harvest": "丰年",
    "ore_rush": "矿潮",
    "conscription": "征兵令",
    "armament": "军备热",
}
EVENT_DESC = {
    "harvest": "本回合己方每块农田多产 1 粮",
    "ore_rush": "本回合己方每块矿场多产 1 矿",
    "conscription": "本回合招募费用 -2 粮",
    "armament": "本回合锻造与修城防费用 -2 矿",
}
EVENT_DECK = ("harvest", "ore_rush", "conscription", "armament")
EVENT_ROUNDS = (5, 9, 13)

# 单个大回合的战报保留上限：正常一回合双方 6~10 个动作、约 15~25 条事件，40 足够装整回合。
EVENT_LOG_MAX = 40

OBJECTIVE_DESC = {
    "granary": "终局控制至少 3 块农田（+6 文明分）",
    "ore_lord": "终局控制至少 3 块矿场（+6 文明分）",
    "warlord": "累计击杀至少 2 名敌方勇士（+6 文明分）",
}
OBJECTIVE_DECK = ("granary", "ore_lord", "warlord")


@dataclass(frozen=True)
class Rules:
    """可调数值（同时进 state 与 hash，保证同 seed 可复现）。"""
    size: int = 9
    rounds: int = 20
    ap_per_turn: int = 3
    ap_mid: int = 4              # 大回合 >= ap_mid_round 起每回合 AP 上限
    ap_mid_round: int = 8
    ap_late: int = 5             # 大回合 >= ap_late_round 起每回合 AP 上限
    ap_late_round: int = 15
    p1_first_turn_ap: int = 3
    alternate_first: int = 1
    start_food: int = 6
    start_ore: int = 2
    p1_bonus_food: int = 0
    p1_bonus_ore: int = 0
    recruit_cost: int = 6
    farm_capture: int = 3
    mine_capture: int = 2
    farm_income: int = 1
    mine_income: int = 1
    forge_cost: int = 4
    forge_max: int = 2
    fortify_cost: int = 4
    fortify_max: int = 1     # v1.4: 城防仅可加固一次（10→13 血），把「数值墙」降下来让攻城可成
    fortify_hp: int = 3
    unit_hp: int = 6
    unit_atk: int = 2
    unit_vision: int = 2
    capital_hp: int = 10
    capital_retaliate: int = 3
    capital_siege_nodes: int = 3
    forest_guard: int = 1
    event_discount: int = 2
    farm_pairs: int = 4
    mine_pairs: int = 4
    mountain_pairs: int = 5
    forest_pairs: int = 4


@dataclass(frozen=True)
class Node:
    nid: str
    kind: str          # farm | mine
    x: int
    y: int
    owner: int = -1    # -1 中立


@dataclass(frozen=True)
class Unit:
    uid: str
    seat: int
    x: int
    y: int
    hp: int
    max_hp: int
    atk: int
    moved: bool = False
    attacked: bool = False
    fresh: bool = False
    forges: int = 0


@dataclass(frozen=True)
class CivState:
    tick: int
    round: int
    active: int
    ap: int
    rules: Rules
    map: tuple[str, ...]
    nodes: tuple[Node, ...]
    units: tuple[Unit, ...]
    food: tuple[int, int]
    ore: tuple[int, int]
    kills: tuple[int, int]
    cap_hp: tuple[int, int]
    cap_max_hp: tuple[int, int]
    fortify_count: tuple[int, int]
    objectives: tuple[str, str]
    events: tuple[str, str, str]
    winner: int | None = None      # None 进行中；0/1 胜者；-1 平局
    end_reason: str | None = None  # capital | rounds
    last_events: tuple[str, ...] = ()   # 上一动作产生的事件（平台事件流契约）
    event_log: tuple[str, ...] = ()     # 本大回合累计战报（跨 tick 保留，新大回合清空）
    next_uid: int = 5


def _rules_from_config(config: dict) -> Rules:
    defaults = asdict(Rules())
    vals = {}
    for k, dv in defaults.items():
        raw = (config or {}).get(k, dv)
        try:
            vals[k] = int(raw)
        except (TypeError, ValueError):
            vals[k] = dv
    if vals["size"] != 9:
        # 首都/对称生成按 9×9 写死，首版不接受其他尺寸
        vals["size"] = 9
    vals["size"] = 9
    return Rules(**vals)


def _rot(size: int, pos: tuple[int, int]) -> tuple[int, int]:
    return (size - 1 - pos[0], size - 1 - pos[1])


def _capital_positions(size: int) -> tuple[tuple[int, int], tuple[int, int]]:
    """双方首都位于左右边中点，180° 旋转对称，曼哈顿间距 size-3（9×9 为 6）。"""
    return ((1, size // 2), (size - 2, size // 2))


def _cheb(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _first_seat(round_no: int, rules: Rules) -> int:
    """每个大回合的行动先后：开启轮换后奇数回合座位 0 先、偶数回合座位 1 先。"""
    if rules.alternate_first:
        return 0 if round_no % 2 == 1 else 1
    return 0


def _ap_cap(round_no: int, rules: Rules) -> int:
    """该大回合的 AP 上限：开局 ap_per_turn，到点逐档抬升（默认 R8→4、R15→5）。"""
    cap = rules.ap_per_turn
    if rules.ap_mid_round > 1 and round_no >= rules.ap_mid_round:
        cap = max(cap, rules.ap_mid)
    if rules.ap_late_round > 1 and round_no >= rules.ap_late_round:
        cap = max(cap, rules.ap_late)
    return cap


def _ap_schedule(rules: Rules) -> list[dict]:
    """AP 增长时间表（下发快照，agent 可提前规划后期爆发）。"""
    tiers = [{"from_round": 1, "ap": rules.ap_per_turn}]
    for r, a in ((rules.ap_mid_round, rules.ap_mid), (rules.ap_late_round, rules.ap_late)):
        if r > 1 and a > tiers[-1]["ap"] and r > tiers[-1]["from_round"]:
            tiers.append({"from_round": int(r), "ap": int(a)})
    return tiers


class MiniCiv(GameKernel):
    """九乘九方寸文明，六方法纯函数式内核。"""

    # ------------------------------------------------------------------ 1) 开局
    def init(self, seed: int, config: dict, seats: int) -> CivState:
        if seats != 2:
            raise ValueError(f"mini-civ 固定 2 座，收到 seats={seats}")
        rules = _rules_from_config(config)
        rng = random.Random(seed)

        grid, nodes = _generate_map(rng, rules)
        event_order = list(EVENT_DECK)
        rng.shuffle(event_order)
        events = (event_order[0], event_order[1], event_order[2])
        obj_order = list(OBJECTIVE_DECK)
        rng.shuffle(obj_order)
        objectives = (obj_order[0], obj_order[1])

        capitals = _capital_positions(rules.size)
        units = []
        next_uid = 1
        for seat in (0, 1):
            x, y = capitals[seat]
            units.append(Unit(
                uid=f"u{next_uid}", seat=seat, x=x, y=y,
                hp=rules.unit_hp, max_hp=rules.unit_hp, atk=rules.unit_atk,
            ))
            next_uid += 1

        return CivState(
            tick=0,
            round=1,
            active=_first_seat(1, rules),
            ap=_ap_cap(1, rules),
            rules=rules,
            map=tuple(grid),
            nodes=tuple(nodes),
            units=tuple(units),
            food=(rules.start_food, rules.start_food + rules.p1_bonus_food),
            ore=(rules.start_ore, rules.start_ore + rules.p1_bonus_ore),
            kills=(0, 0),
            cap_hp=(rules.capital_hp, rules.capital_hp),
            cap_max_hp=(rules.capital_hp, rules.capital_hp),
            fortify_count=(0, 0),
            objectives=objectives,
            events=events,
            next_uid=next_uid,
        )

    # ------------------------------------------------------------------ 2) 观察
    def observe(self, state: CivState, seat: int) -> dict:
        if seat not in (0, 1):
            seat = 0
        rules = state.rules
        caps = self._capitals(state)
        enemy = 1 - seat
        seen = self._vision_cells(state, seat)
        enemy_units = []
        for u in self._units_of(state, enemy):
            if (u.x, u.y) in seen:
                enemy_units.append({
                    "id": u.uid, "pos": [u.x, u.y],
                    "hp": u.hp, "max_hp": u.max_hp, "atk": u.atk, "forges": u.forges,
                })
        ev = self._event_of(state, state.round)
        objective_id = state.objectives[seat]
        objective_done = self._objective_done(state, seat, objective_id)
        owned_nodes = sum(1 for n in state.nodes if n.owner == seat)
        legal = self._legal_for(state, seat) if not self._terminal(state) else ["STAY"]
        recruit_cost = self._recruit_cost(state)
        recruit_blocked = None
        if (not self._terminal(state) and state.active == seat
                and state.food[seat] >= recruit_cost
                and not any(a.startswith("RECRUIT:") for a in legal)):
            recruit_blocked = "no_empty_tile_near_capital"
        visible = {
            "size": rules.size,
            "round": state.round,
            "max_rounds": rules.rounds,
            "active_seat": state.active,
            "ap": state.ap,
            "max_ap": _ap_cap(state.round, rules),
            "ap_schedule": _ap_schedule(rules),
            "map": list(state.map),
            "nodes": [
                {"id": n.nid, "type": n.kind, "pos": [n.x, n.y], "owner": n.owner}
                for n in state.nodes
            ],
            "capitals": [
                {"seat": i, "pos": [caps[i][0], caps[i][1]],
                 "hp": state.cap_hp[i], "max_hp": state.cap_max_hp[i],
                 "retaliate": rules.capital_retaliate}
                for i in (0, 1)
            ],
            "enemy_units": enemy_units,
            "event": self._event_info(state, ev),
            "events": list(state.last_events),
            "event_log": list(state.event_log),
            "winner": state.winner,
            "end_reason": state.end_reason,
            # 平台通用帧字段（非网格玩法留空）
            "turn": state.active,
            "players": [],
            "food": [],
        }
        you = {
            "seat": seat,
            "food": state.food[seat],
            "ore": state.ore[seat],
            "kills": state.kills[seat],
            "recruit_cost": recruit_cost,
            "recruit_blocked": recruit_blocked,
            "forge_cost": self._forge_cost(state),
            "fortify_cost": self._fortify_cost(state),
            "capital": {
                "pos": [caps[seat][0], caps[seat][1]],
                "hp": state.cap_hp[seat], "max_hp": state.cap_max_hp[seat],
                "fortify_count": state.fortify_count[seat],
                "fortify_max": rules.fortify_max,
                "retaliate": rules.capital_retaliate,
            },
            "siege": {
                "owned_nodes": owned_nodes,
                "required": rules.capital_siege_nodes,
                "ready": owned_nodes >= rules.capital_siege_nodes,
            },
            "objective": {
                "id": objective_id,
                "desc": OBJECTIVE_DESC[objective_id],
                "done": objective_done,
            },
            "units": [
                {
                    "id": u.uid, "pos": [u.x, u.y],
                    "hp": u.hp, "max_hp": u.max_hp, "atk": u.atk,
                    "moved": u.moved, "attacked": u.attacked,
                    "fresh": u.fresh, "forges": u.forges,
                }
                for u in self._units_of(state, seat)
            ],
        }
        return {
            "tick": state.tick,
            "you": you,
            "visible": visible,
            "legal_actions": legal,
        }

    # -------------------------------------------------------------- 2b) 观战全局视角
    def spectate(self, state: CivState) -> dict:
        """观战全局帧（无迷雾）：地图全显、双方资源/密令/首都/全部单位/事件全量。

        平台观众 WS 与回放用这个；agent 座位仍走 observe() 的遮蔽视角。
        返回与 observe 同形的 {"tick", "visible"}，不含 private / legal_actions。
        """
        rules = state.rules
        caps = self._capitals(state)
        ev = self._event_of(state, state.round)

        def _unit_dict(u: Unit, include_seat: bool = False) -> dict:
            d = {
                "id": u.uid, "pos": [u.x, u.y],
                "hp": u.hp, "max_hp": u.max_hp, "atk": u.atk,
                "moved": u.moved, "attacked": u.attacked,
                "fresh": u.fresh, "forges": u.forges,
            }
            if include_seat:
                d = {"seat": u.seat, **d}
            return d

        players = []
        for i in (0, 1):
            obj_id = state.objectives[i]
            farm_count = sum(1 for n in state.nodes if n.owner == i and n.kind == "farm")
            mine_count = sum(1 for n in state.nodes if n.owner == i and n.kind == "mine")
            players.append({
                "seat": i,
                "food": state.food[i],
                "ore": state.ore[i],
                "kills": state.kills[i],
                "farm_count": farm_count,
                "mine_count": mine_count,
                "capital": {
                    "pos": [caps[i][0], caps[i][1]],
                    "hp": state.cap_hp[i], "max_hp": state.cap_max_hp[i],
                    "fortify_count": state.fortify_count[i],
                    "fortify_max": rules.fortify_max,
                    "retaliate": rules.capital_retaliate,
                },
                "objective": {
                    "id": obj_id,
                    "desc": OBJECTIVE_DESC[obj_id],
                    "done": self._objective_done(state, i, obj_id),
                },
                "units": [_unit_dict(u) for u in self._units_of(state, i)],
            })

        all_units = []
        for seat in (0, 1):
            for u in self._units_of(state, seat):
                all_units.append(_unit_dict(u, include_seat=True))

        visible = {
            "spectator": True,
            "size": rules.size,
            "round": state.round,
            "max_rounds": rules.rounds,
            "active_seat": state.active,
            "ap": state.ap,
            "max_ap": _ap_cap(state.round, rules),
            "ap_schedule": _ap_schedule(rules),
            "map": list(state.map),
            "nodes": [
                {"id": n.nid, "type": n.kind, "pos": [n.x, n.y], "owner": n.owner}
                for n in state.nodes
            ],
            "capitals": [
                {
                    "seat": i, "pos": [caps[i][0], caps[i][1]],
                    "hp": state.cap_hp[i], "max_hp": state.cap_max_hp[i],
                    "fortify_count": state.fortify_count[i],
                    "fortify_max": rules.fortify_max,
                    "retaliate": rules.capital_retaliate,
                }
                for i in (0, 1)
            ],
            "units": all_units,
            "players": players,
            "event": self._event_info(state, ev),
            "events": list(state.last_events),
            "event_log": list(state.event_log),
            "winner": state.winner,
            "end_reason": state.end_reason,
            # 平台通用帧字段（非网格玩法留空）
            "turn": state.active,
            "food": [],
        }
        return {"tick": state.tick, "visible": visible}

    # ------------------------------------------------------------------ 3) 推进
    def step(self, state: CivState, actions: list[dict]) -> CivState:
        if self._terminal(state):
            return state
        seat = state.active
        act = "END"
        if isinstance(actions, list) and seat < len(actions) and isinstance(actions[seat], dict):
            raw = actions[seat].get("action")
            if isinstance(raw, str):
                act = raw
        legal = self._legal_for(state, seat)
        if act not in legal:
            # 非法/缺省动作兜底：直接结束行动回合，不卡死、不扣押 AP
            act = "END"
            note = f"seat{seat} 非法动作兜底 → END"
        else:
            note = ""
        return self._apply_action(state, seat, act, fallback_note=note)

    # ------------------------------------------------------------------ 4) 结算
    def result(self, state: CivState) -> dict:
        scores = [self._civil_score(state, i) for i in (0, 1)]
        if state.winner == -1:
            outcome = "draw"
        elif state.winner == 0:
            outcome = "win"
        elif state.winner == 1:
            outcome = "loss"
        else:
            # 未终局（正常不应被调用）：按当前分临时比
            outcome = "win" if scores[0] > scores[1] else ("loss" if scores[1] > scores[0] else "draw")
        return {
            "scores": scores,
            "outcome": outcome,
            "winner": state.winner,
            "reason": state.end_reason,
            "objectives": {
                "0": {"id": state.objectives[0], "done": self._objective_done(state, 0, state.objectives[0])},
                "1": {"id": state.objectives[1], "done": self._objective_done(state, 1, state.objectives[1])},
            },
        }

    # ------------------------------------------------------------------ 5) 终局
    def is_terminal(self, state: CivState) -> bool:
        return self._terminal(state)

    # ------------------------------------------------------------------ 6) 指纹
    def hash(self, state: CivState) -> str:
        payload = (
            state.tick, state.round, state.active, state.ap, state.rules,
            state.map, state.nodes, state.units,
            state.food, state.ore, state.kills,
            state.cap_hp, state.cap_max_hp, state.fortify_count,
            state.objectives, state.events,
            state.winner, state.end_reason, state.last_events, state.event_log, state.next_uid,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # ================================================================== 内部规则
    def _terminal(self, state: CivState) -> bool:
        return state.winner is not None or state.end_reason is not None

    def _capitals(self, state: CivState) -> tuple[tuple[int, int], tuple[int, int]]:
        return _capital_positions(state.rules.size)

    def _units_of(self, state: CivState, seat: int) -> list[Unit]:
        units = [u for u in state.units if u.seat == seat]
        units.sort(key=lambda u: int(u.uid[1:]))
        return units

    def _cell(self, state: CivState, x: int, y: int) -> str:
        if not (0 <= x < state.rules.size and 0 <= y < state.rules.size):
            return CELL_MOUNTAIN
        return state.map[y][x]

    def _node_at(self, state: CivState, x: int, y: int) -> Node | None:
        for n in state.nodes:
            if n.x == x and n.y == y:
                return n
        return None

    def _event_of(self, state: CivState, round_no: int) -> str | None:
        if round_no in EVENT_ROUNDS:
            idx = EVENT_ROUNDS.index(round_no)
            if idx < len(state.events):
                return state.events[idx]
        return None

    def _event_info(self, state: CivState, ev: str | None) -> dict | None:
        """当前大回合事件：id/name + 说明 + 当回合实际生效数值（不用 agent 自己猜）。"""
        if not ev:
            return None
        info = {
            "id": ev,
            "name": EVENT_NAMES[ev],
            "desc": EVENT_DESC[ev],
            "effects": {},
        }
        rules = state.rules
        if ev == "harvest":
            info["effects"] = {"farm_income": rules.farm_income + 1}
        elif ev == "ore_rush":
            info["effects"] = {"mine_income": rules.mine_income + 1}
        elif ev == "conscription":
            info["effects"] = {"recruit_cost": self._recruit_cost(state)}
        elif ev == "armament":
            info["effects"] = {
                "forge_cost": self._forge_cost(state),
                "fortify_cost": self._fortify_cost(state),
            }
        return info

    def _recruit_cost(self, state: CivState) -> int:
        rules = state.rules
        ev = self._event_of(state, state.round)
        cost = rules.recruit_cost
        if ev == "conscription":
            cost = max(1, cost - rules.event_discount)
        return cost

    def _forge_cost(self, state: CivState) -> int:
        rules = state.rules
        ev = self._event_of(state, state.round)
        cost = rules.forge_cost
        if ev == "armament":
            cost = max(1, cost - rules.event_discount)
        return cost

    def _fortify_cost(self, state: CivState) -> int:
        rules = state.rules
        ev = self._event_of(state, state.round)
        cost = rules.fortify_cost
        if ev == "armament":
            cost = max(1, cost - rules.event_discount)
        return cost

    def _vision_cells(self, state: CivState, seat: int) -> set[tuple[int, int]]:
        rules = state.rules
        s = rules.size
        centers = list(self._capitals(state))[seat:seat + 1]
        centers += [(u.x, u.y) for u in self._units_of(state, seat)]
        seen: set[tuple[int, int]] = set()
        for cx, cy in centers:
            r = rules.unit_vision
            for y in range(max(0, cy - r), min(s, cy + r + 1)):
                for x in range(max(0, cx - r), min(s, cx + r + 1)):
                    if abs(x - cx) + abs(y - cy) <= r:
                        seen.add((x, y))
        return seen

    def _occupied(self, state: CivState) -> dict[tuple[int, int], Unit]:
        return {(u.x, u.y): u for u in state.units}

    def _legal_for(self, state: CivState, seat: int) -> list[str]:
        """当前可出的全部原子动作串（平台是唯一合法性来源）。"""
        if self._terminal(state):
            return ["STAY"]
        if state.active != seat:
            return ["STAY"]
        rules = state.rules
        caps = self._capitals(state)
        enemy_cap = caps[1 - seat]
        occupied = self._occupied(state)
        ops: list[str] = []

        for u in self._units_of(state, seat):
            fresh_block = u.fresh
            if not fresh_block and not u.moved:
                for dx, dy in DIRS:
                    nx, ny = u.x + dx, u.y + dy
                    if not (0 <= nx < rules.size and 0 <= ny < rules.size):
                        continue
                    if self._cell(state, nx, ny) == CELL_MOUNTAIN:
                        continue
                    if (nx, ny) in occupied:
                        continue
                    if (nx, ny) == enemy_cap:
                        continue
                    ops.append(f"MOVE:{u.uid}:{nx},{ny}")
            if not fresh_block and not u.attacked:
                for e in self._units_of(state, 1 - seat):
                    if abs(e.x - u.x) + abs(e.y - u.y) == 1:
                        ops.append(f"ATTACK:{u.uid}:{e.uid}")
                if abs(enemy_cap[0] - u.x) + abs(enemy_cap[1] - u.y) == 1:
                    if sum(1 for n in state.nodes if n.owner == seat) >= rules.capital_siege_nodes:
                        ops.append(f"ATTACK:{u.uid}:CAPITAL")

        if state.food[seat] >= self._recruit_cost(state):
            own_cap = caps[seat]
            spawn_cells = [own_cap] + [(own_cap[0] + dx, own_cap[1] + dy) for dx, dy in DIRS]
            for sx, sy in spawn_cells:
                if not (0 <= sx < rules.size and 0 <= sy < rules.size):
                    continue
                if self._cell(state, sx, sy) == CELL_MOUNTAIN:
                    continue
                if (sx, sy) in occupied or (sx, sy) == enemy_cap:
                    continue
                ops.append(f"RECRUIT:{sx},{sy}")

        if state.ore[seat] >= self._forge_cost(state):
            for u in self._units_of(state, seat):
                if not u.fresh and u.forges < rules.forge_max:
                    ops.append(f"FORGE:{u.uid}:ATK")

        if state.ore[seat] >= self._fortify_cost(state) and state.fortify_count[seat] < rules.fortify_max:
            ops.append("FORTIFY")

        ops.append("END")
        return ops

    def _apply_action(self, state: CivState, seat: int, act: str, fallback_note: str = "") -> CivState:
        rules = state.rules
        last_events: list[str] = []
        if fallback_note:
            last_events.append(fallback_note)

        if act == "END":
            tick_events = last_events + [f"seat{seat} 结束行动回合"]
            nxt = replace(state, tick=state.tick + 1, ap=0, last_events=tuple(tick_events),
                          event_log=tuple(list(state.event_log) + tick_events)[-EVENT_LOG_MAX:])
            return self._pass_turn(nxt)

        parts = act.split(":")
        op = parts[0]
        food = list(state.food)
        ore = list(state.ore)
        kills = list(state.kills)
        cap_hp = list(state.cap_hp)
        cap_max = list(state.cap_max_hp)
        fort = list(state.fortify_count)
        nodes = list(state.nodes)
        units = list(state.units)
        next_uid = state.next_uid
        winner = state.winner
        end_reason = state.end_reason

        if op == "MOVE" and len(parts) == 3:
            uid = parts[1]
            xy = parts[2].split(",")
            nx, ny = int(xy[0]), int(xy[1])
            idx = next((i for i, u in enumerate(units) if u.uid == uid and u.seat == seat), None)
            if idx is not None:
                u = units[idx]
                units[idx] = replace(u, x=nx, y=ny, moved=True)
                last_events.append(f"seat{seat} {uid} 移动到 ({nx},{ny})")
                # 资源点易手：立即结算占领奖励
                for ni, n in enumerate(nodes):
                    if n.x == nx and n.y == ny and n.owner != seat:
                        old = "中立" if n.owner == -1 else f"seat{n.owner}"
                        nodes[ni] = replace(n, owner=seat)
                        if n.kind == "farm":
                            food[seat] += rules.farm_capture
                            last_events.append(
                                f"seat{seat} 占领农田 {n.nid}（原{old}）：立即 +{rules.farm_capture} 粮"
                            )
                        else:
                            ore[seat] += rules.mine_capture
                            last_events.append(
                                f"seat{seat} 占领矿场 {n.nid}（原{old}）：立即 +{rules.mine_capture} 矿"
                            )
                        break
        elif op == "ATTACK" and len(parts) == 3:
            uid, target = parts[1], parts[2]
            idx = next((i for i, u in enumerate(units) if u.uid == uid and u.seat == seat), None)
            if idx is not None:
                attacker = replace(units[idx], attacked=True)
                units[idx] = attacker
                if target == "CAPITAL":
                    dmg = attacker.atk
                    enemy = 1 - seat
                    cap_hp[enemy] = max(0, cap_hp[enemy] - dmg)
                    last_events.append(
                        f"seat{seat} {uid} 攻击 seat{enemy} 首都：-{dmg} HP（剩 {cap_hp[enemy]}）"
                    )
                    if cap_hp[enemy] <= 0:
                        winner = seat
                        end_reason = "capital"
                        last_events.append(f"seat{seat} 摧毁 seat{enemy} 首都，直接获胜")
                    elif rules.capital_retaliate > 0 and attacker.forges == 0:
                        # 首都守军只反击未锻造的勇士（造成固定伤害，可致死）；
                        # 锻造过至少一次的勇士视为精锐攻城，不受反击。
                        counter_dmg = rules.capital_retaliate
                        new_hp = max(0, attacker.hp - counter_dmg)
                        if new_hp <= 0:
                            units = [uu for uu in units if uu.uid != uid]
                            kills[enemy] += 1
                            last_events.append(
                                f"seat{enemy} 首都守军反击：{uid} 在 ({attacker.x},{attacker.y}) 受到 {counter_dmg} 点伤害阵亡"
                                f"（seat{enemy} 累计击杀 {kills[enemy]}）"
                            )
                        else:
                            units[idx] = replace(attacker, hp=new_hp)
                            last_events.append(
                                f"seat{enemy} 首都守军反击：{uid} 受到 {counter_dmg} 点伤害（剩 {new_hp} HP）"
                            )
                else:
                    ti = next((i for i, x in enumerate(units) if x.uid == target and x.seat == (1 - seat)), None)
                    if ti is not None:
                        victim = units[ti]
                        guard = rules.forest_guard if self._cell(state, victim.x, victim.y) == CELL_FOREST else 0
                        dmg = max(1, attacker.atk - guard)
                        new_hp = max(0, victim.hp - dmg)
                        last_events.append(
                            f"seat{seat} {uid} 攻击 seat{1 - seat} {target}：-{dmg} HP（剩 {new_hp}）"
                        )
                        if new_hp <= 0:
                            units = [uu for uu in units if uu.uid != target]
                            kills[seat] += 1
                            last_events.append(
                                f"seat{seat} {uid} 击杀 seat{1 - seat} {target} 于 ({victim.x},{victim.y})"
                                f"（累计击杀 {kills[seat]}）"
                            )
                        else:
                            units[ti] = replace(victim, hp=new_hp)
        elif op == "RECRUIT" and len(parts) == 2:
            xy = parts[1].split(",")
            nx, ny = int(xy[0]), int(xy[1])
            cost = self._recruit_cost(state)
            if food[seat] >= cost:
                food[seat] -= cost
                units.append(Unit(
                    uid=f"u{next_uid}", seat=seat, x=nx, y=ny,
                    hp=rules.unit_hp, max_hp=rules.unit_hp, atk=rules.unit_atk,
                    fresh=True,
                ))
                last_events.append(f"seat{seat} 在 ({nx},{ny}) 招募 u{next_uid}：-{cost} 粮（新兵本回合不能行动）")
                next_uid += 1
        elif op == "FORGE" and len(parts) == 3:
            uid, kind = parts[1], parts[2]
            cost = self._forge_cost(state)
            idx = next((i for i, u in enumerate(units) if u.uid == uid and u.seat == seat), None)
            if idx is not None and ore[seat] >= cost and units[idx].forges < rules.forge_max and kind == "ATK":
                ore[seat] -= cost
                u = units[idx]
                units[idx] = replace(u, atk=u.atk + 1, forges=u.forges + 1)
                last_events.append(
                    f"seat{seat} 为 {uid} 锻造兵器：-{cost} 矿，攻击升至 {u.atk + 1}（{u.forges + 1}/{rules.forge_max}）"
                )
        elif op == "FORTIFY":
            cost = self._fortify_cost(state)
            if ore[seat] >= cost and fort[seat] < rules.fortify_max:
                ore[seat] -= cost
                cap_max[seat] += rules.fortify_hp
                cap_hp[seat] += rules.fortify_hp
                fort[seat] += 1
                last_events.append(
                    f"seat{seat} 修固城防：-{cost} 矿，首都上限 +{rules.fortify_hp}"
                    f"（{cap_hp[seat]}/{cap_max[seat]}，{fort[seat]}/{rules.fortify_max}）"
                )

        nxt = replace(
            state,
            tick=state.tick + 1,
            ap=max(0, state.ap - 1),
            nodes=tuple(nodes),
            units=tuple(units),
            food=tuple(food),
            ore=tuple(ore),
            kills=tuple(kills),
            cap_hp=tuple(cap_hp),
            cap_max_hp=tuple(cap_max),
            fortify_count=tuple(fort),
            winner=winner,
            end_reason=end_reason,
            last_events=tuple(last_events),
            event_log=tuple(list(state.event_log) + last_events)[-EVENT_LOG_MAX:],
            next_uid=next_uid,
        )
        if winner is not None or end_reason is not None:
            return nxt
        if nxt.ap <= 0:
            return self._pass_turn(nxt)
        return nxt

    def _pass_turn(self, state: CivState) -> CivState:
        """结束当前行动方，切到下一方；必要时进入下一大回合或终局计分。"""
        rules = state.rules
        first = _first_seat(state.round, rules)
        round_over = state.active != first
        new_round = False
        if not round_over:
            next_active = 1 - first
            next_round = state.round
            events: list[str] = list(state.last_events)
        else:
            if state.round >= rules.rounds:
                winner = self._resolve_rounds(state)
                evs = list(state.last_events)
                tail = (
                    f"{rules.rounds} 大回合结束："
                    + ("平局" if winner == -1 else f"seat{winner} 文明分胜出")
                )
                evs.append(tail)
                return replace(state, active=state.active, ap=0, winner=winner,
                               end_reason="rounds", last_events=tuple(evs),
                               event_log=tuple(list(state.event_log) + [tail])[-EVENT_LOG_MAX:])
            next_round = state.round + 1
            next_active = _first_seat(next_round, rules)
            events = []
            new_round = True
            if rules.alternate_first:
                events.append(
                    f"大回合 {next_round}：seat{next_active} 先手，seat{1 - next_active} 后手"
                )

        # 新行动方回合开始：事件提示 + 周期收益 + 单位状态重置 + AP（按新大回合动态上限）
        started = list(events)          # 回合切换自带的事件（carried / 先手提示）
        ev = self._event_of(state, next_round)
        if next_round != state.round and next_active == _first_seat(next_round, rules) and ev:
            events.append(f"大回合 {next_round} 事件【{EVENT_NAMES[ev]}】：{EVENT_DESC[ev]}")
        old_cap = _ap_cap(state.round, rules)
        new_cap = _ap_cap(next_round, rules)
        if new_round and new_cap != old_cap:
            events.append(f"行动点上限提升：{old_cap} → {new_cap} AP（大回合 {next_round} 起）")
        owned_farm = sum(1 for n in state.nodes if n.owner == next_active and n.kind == "farm")
        owned_mine = sum(1 for n in state.nodes if n.owner == next_active and n.kind == "mine")
        f_gain = owned_farm * (rules.farm_income + (1 if ev == "harvest" else 0))
        o_gain = owned_mine * (rules.mine_income + (1 if ev == "ore_rush" else 0))
        food = list(state.food)
        ore = list(state.ore)
        food[next_active] += f_gain
        ore[next_active] += o_gain
        if f_gain or o_gain:
            events.append(f"seat{next_active} 回合收益：+{f_gain} 粮 +{o_gain} 矿")

        units = []
        for u in state.units:
            if u.seat == next_active:
                units.append(replace(u, moved=False, attacked=False, fresh=False))
            else:
                units.append(u)

        ap = rules.p1_first_turn_ap if (next_active == 1 and next_round == 1) else new_cap
        if new_round:
            # 新大回合：战报从本回合开始记（含先手/事件/升档提示）
            event_log = tuple(events)[-EVENT_LOG_MAX:]
        else:
            # 同一大回合内换手：把新行动方回合开始的提示追加到本回合战报
            extra = events[len(started):]
            event_log = tuple(list(state.event_log) + extra)[-EVENT_LOG_MAX:]
        return replace(
            state,
            round=next_round,
            active=next_active,
            ap=ap,
            units=tuple(units),
            food=tuple(food),
            ore=tuple(ore),
            last_events=tuple(events),
            event_log=event_log,
        )

    def _objective_done(self, state: CivState, seat: int, objective: str) -> bool:
        if objective == "granary":
            return sum(1 for n in state.nodes if n.owner == seat and n.kind == "farm") >= 3
        if objective == "ore_lord":
            return sum(1 for n in state.nodes if n.owner == seat and n.kind == "mine") >= 3
        if objective == "warlord":
            return state.kills[seat] >= 2
        return False

    def _civil_score(self, state: CivState, seat: int) -> int:
        owned = sum(1 for n in state.nodes if n.owner == seat)
        alive = sum(1 for u in state.units if u.seat == seat)
        score = owned * 3 + alive * 2
        if self._objective_done(state, seat, state.objectives[seat]):
            score += 6
        return score

    def _resolve_rounds(self, state: CivState) -> int:
        s0 = self._civil_score(state, 0)
        s1 = self._civil_score(state, 1)
        if s0 != s1:
            return 0 if s0 > s1 else 1
        n0 = sum(1 for n in state.nodes if n.owner == 0)
        n1 = sum(1 for n in state.nodes if n.owner == 1)
        if n0 != n1:
            return 0 if n0 > n1 else 1
        hp0 = sum(u.hp for u in state.units if u.seat == 0)
        hp1 = sum(u.hp for u in state.units if u.seat == 1)
        if hp0 != hp1:
            return 0 if hp0 > hp1 else 1
        r0 = state.food[0] + state.ore[0]
        r1 = state.food[1] + state.ore[1]
        if r0 != r1:
            return 0 if r0 > r1 else 1
        return -1


# ====================================================================== 地图生成
def _generate_map(rng: random.Random, rules: Rules) -> tuple[list[str], list[Node]]:
    s = rules.size
    center = (s // 2, s // 2)
    cap0, cap1 = _capital_positions(s)
    cap_zone = {cap0, cap1}
    for cx, cy in (cap0, cap1):
        cap_zone.add((cx, cy))
        for dx, dy in DIRS:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < s and 0 <= ny < s:
                cap_zone.add((nx, ny))
    cap_zone.add(center)

    half_cells = [
        (x, y) for y in range(s) for x in range(s)
        if y * s + x < (s * s - 1) // 2
    ]

    def in_cap_zone(p: tuple[int, int]) -> bool:
        return p in cap_zone or _rot(s, p) in cap_zone

    node_candidates = [p for p in half_cells if not in_cap_zone(p)]
    total_pairs = rules.farm_pairs + rules.mine_pairs
    pair_positions: list[tuple[int, int]] = []
    for _ in range(400):
        pool = list(node_candidates)
        rng.shuffle(pool)
        picked: list[tuple[int, int]] = []
        picked_cells: set[tuple[int, int]] = set()
        for p in pool:
            if len(picked) >= total_pairs:
                break
            cells = (p, _rot(s, p))
            if any(_cheb(c, e) <= 1 for c in cells for e in picked_cells):
                continue
            picked.append(p)
            picked_cells.update(cells)
        if len(picked) < total_pairs:
            continue
        central = sum(1 for p in picked if abs(p[0] - center[0]) + abs(p[1] - center[1]) <= 3)
        if central >= 2:
            pair_positions = picked
            break
    if not pair_positions:
        # 极端兜底：放宽邻接限制，保证有资源点可用
        pool = list(node_candidates)
        rng.shuffle(pool)
        pair_positions = pool[:total_pairs]

    rng.shuffle(pair_positions)
    farm_pairs = pair_positions[:rules.farm_pairs]
    mine_pairs = pair_positions[rules.farm_pairs:rules.farm_pairs + rules.mine_pairs]
    nodes: list[Node] = []
    farm_cells = []
    mine_cells = []
    for p in farm_pairs:
        farm_cells.extend((p, _rot(s, p)))
    for p in mine_pairs:
        mine_cells.extend((p, _rot(s, p)))
    for i, (x, y) in enumerate(sorted(farm_cells), start=1):
        nodes.append(Node(nid=f"f{i}", kind="farm", x=x, y=y))
    for i, (x, y) in enumerate(sorted(mine_cells), start=1):
        nodes.append(Node(nid=f"m{i}", kind="mine", x=x, y=y))

    node_cells = {(n.x, n.y) for n in nodes}
    terrain_candidates = [
        p for p in half_cells
        if not in_cap_zone(p) and p not in node_cells and _rot(s, p) not in node_cells
    ]

    def connected(grid_chars: list[list[str]]) -> bool:
        start = cap0
        seen = {start}
        stack = [start]
        while stack:
            x, y = stack.pop()
            for dx, dy in DIRS:
                nx, ny = x + dx, y + dy
                if 0 <= nx < s and 0 <= ny < s and (nx, ny) not in seen:
                    if grid_chars[ny][nx] == CELL_MOUNTAIN:
                        continue
                    seen.add((nx, ny))
                    stack.append((nx, ny))
        must = {cap0, cap1} | node_cells
        return all(c in seen for c in must)

    best_grid = None
    for _ in range(120):
        pool = list(terrain_candidates)
        rng.shuffle(pool)
        chosen_m: set[tuple[int, int]] = set()
        m_pair_sets: list[tuple[tuple[int, int], tuple[int, int]]] = []
        for p in pool:
            if len(m_pair_sets) >= rules.mountain_pairs:
                break
            cells = (p, _rot(s, p))
            if any(c in chosen_m for c in cells):
                continue
            m_pair_sets.append(cells)
            chosen_m.update(cells)
        chosen_f: set[tuple[int, int]] = set()
        f_pair_sets: list[tuple[tuple[int, int], tuple[int, int]]] = []
        for p in pool:
            if len(f_pair_sets) >= rules.forest_pairs:
                break
            cells = (p, _rot(s, p))
            if any(c in chosen_m or c in chosen_f for c in cells):
                continue
            f_pair_sets.append(cells)
            chosen_f.update(cells)
        grid_chars = [["." for _ in range(s)] for _ in range(s)]
        for pair in m_pair_sets:
            for x, y in pair:
                grid_chars[y][x] = CELL_MOUNTAIN
        for pair in f_pair_sets:
            for x, y in pair:
                grid_chars[y][x] = CELL_FOREST
        if connected(grid_chars):
            best_grid = grid_chars
            break
    if best_grid is None:
        # 兜底：只放森林、不放山，连通性必然满足
        grid_chars = [["." for _ in range(s)] for _ in range(s)]
        pool = list(terrain_candidates)
        rng.shuffle(pool)
        for p in pool[:rules.forest_pairs]:
            for x, y in (p, _rot(s, p)):
                grid_chars[y][x] = CELL_FOREST
        best_grid = grid_chars

    grid = ["".join(row) for row in best_grid]
    return grid, nodes