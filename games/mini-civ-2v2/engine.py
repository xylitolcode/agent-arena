"""方寸文明 2v2（mini-civ-2v2）内核：18×9 四象限镜像・4 座 2 队・迷雾回合制文明微缩对战。

规则基线 = games/mini-civ（1v1 v1.3），改动点：
- 固定 4 座 2 队（config["teams"]，缺省 ["0","0","1","1"]）；seat0/1 一队，seat2/3 一队。
- 18×9 地图（w=18, h=9）：左右镜像（x↔17-x）+ 上下镜像（y↔8-y），即四象限镜像。
  两个 9×9 半区并排：同半区首都曼哈顿距 6（与 1v1 一致），中轴行 y=4 恒为平原界河。
- 首都：seat0 (4,1)｜seat1 (13,1)｜seat2 (4,7)｜seat3 (13,7)。
- 行动顺位轮转：第 r 大回合顺序 = [(r-1+k) mod 4 for k in 0..3]；20 回合每座每个顺位各 5 次。
- 无友伤：合法动作永不含队友单位 / 队友首都；走进队友名下资源点不易手、不结算奖励；
  队友首都格可通行；FORGE/FORTIFY 只作用自己；守军反击只来自被攻的那座敌方首都。
- 阵营共享视野：自己 + 队友的单位与首都提供视野；队友信息在 you.ally。
- 攻城补给按阵营合计：team_nodes >= capital_siege_nodes(6) 才能 ATTACK:<unit>:CAPITAL:<敌方seat>。
- 拆毁敌方任一首都 → 该队立即胜（winner_team，end_reason=capital）；打满 rounds 比两队文明分总和，
  平分依次比阵营资源点合计 → 存活勇士总血量 → 剩余粮+矿合计 → 平局（winner_team=None）。
- 其余（数值 / 密令 / 公共事件 / 森林减伤 / 守军反击 / 动态 AP）与 1v1 相同。

契约：arena_engine.GameKernel 六方法；状态 frozen dataclass；纯标准库、无随机结算。
"""
from __future__ import annotations

import hashlib
import random
from collections import Counter
from dataclasses import asdict, dataclass, replace

from arena_engine.kernel import GameKernel

DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
CELL_FOREST = "f"
CELL_MOUNTAIN = "^"

WIDTH = 18
HEIGHT = 9
CAPITALS = ((4, 1), (13, 1), (4, 7), (13, 7))  # 下标 = seat
LANE_CENTER = (4, 4)  # 左半区中心（右半区镜像为 (13,4)）
SEAT_COUNT = 4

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

# 单大回合战报上限：4 座每座 3~5 AP，正常一回合 40~60 条事件。
EVENT_LOG_MAX = 80

OBJECTIVE_DESC = {
    "granary": "终局控制至少 3 块农田（+6 文明分）",
    "ore_lord": "终局控制至少 3 块矿场（+6 文明分）",
    "warlord": "累计击杀至少 2 名敌方勇士（+6 文明分）",
}
OBJECTIVE_DECK = ("granary", "ore_lord", "warlord")


@dataclass(frozen=True)
class Rules:
    """可调数值（同时进 state 与 hash，保证同 seed 可复现）。"""
    width: int = 18
    height: int = 9
    rounds: int = 20
    ap_per_turn: int = 3
    ap_mid: int = 4              # 大回合 >= ap_mid_round 起每回合 AP 上限
    ap_mid_round: int = 8
    ap_late: int = 5             # 大回合 >= ap_late_round 起每回合 AP 上限
    ap_late_round: int = 15
    start_food: int = 6
    start_ore: int = 2
    recruit_cost: int = 6
    farm_capture: int = 3
    mine_capture: int = 2
    farm_income: int = 1
    mine_income: int = 1
    forge_cost: int = 4
    forge_max: int = 2
    fortify_cost: int = 4
    fortify_max: int = 3
    fortify_hp: int = 3
    unit_hp: int = 6
    unit_atk: int = 2
    unit_vision: int = 2
    capital_hp: int = 10
    capital_retaliate: int = 3
    capital_siege_nodes: int = 6
    forest_guard: int = 1
    event_discount: int = 2
    farm_quads: int = 4          # 1 quad = 4 格镜像轨道（16 农田）
    mine_quads: int = 4          # 16 矿场
    mountain_quads: int = 5      # 20 山
    forest_quads: int = 4        # 16 森林


@dataclass(frozen=True)
class Node:
    nid: str
    kind: str          # farm | mine
    x: int
    y: int
    owner: int = -1    # -1 中立；0..3 = 座位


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
class Civ2State:
    tick: int
    round: int
    active: int
    ap: int
    rules: Rules
    teams: tuple[str, str, str, str]
    map: tuple[str, ...]
    nodes: tuple[Node, ...]
    units: tuple[Unit, ...]
    food: tuple[int, int, int, int]
    ore: tuple[int, int, int, int]
    kills: tuple[int, int, int, int]
    cap_hp: tuple[int, int, int, int]
    cap_max_hp: tuple[int, int, int, int]
    fortify_count: tuple[int, int, int, int]
    objectives: tuple[str, str, str, str]
    events: tuple[str, str, str]
    winner_team: str | None = None      # None 进行中或平局；否则为 team 标签
    end_reason: str | None = None       # capital | rounds
    last_events: tuple[str, ...] = ()
    event_log: tuple[str, ...] = ()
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
    # 18×9 四象限镜像按常量写死，首版不接受其他尺寸
    vals["width"] = WIDTH
    vals["height"] = HEIGHT
    return Rules(**vals)


def _teams_from_config(config: dict) -> tuple[str, str, str, str]:
    raw = (config or {}).get("teams")
    if raw is None:
        return ("0", "0", "1", "1")
    if not isinstance(raw, (list, tuple)) or len(raw) != SEAT_COUNT:
        raise ValueError(f"mini-civ-2v2 需要 4 个队伍标签（2 队 × 2 人），收到 {raw!r}")
    teams = tuple(str(t) for t in raw)
    counts = Counter(teams)
    if len(counts) != 2 or sorted(counts.values()) != [2, 2]:
        raise ValueError(f"mini-civ-2v2 是 2 队 × 2 人，teams 必须是 2 个标签各 2 座：{list(teams)!r}")
    return teams


def _round_order(round_no: int) -> list[int]:
    """第 r 大回合的行动顺序：从 seat (r-1) mod 4 起按座号循环 4 座。"""
    start = (round_no - 1) % SEAT_COUNT
    return [(start + k) % SEAT_COUNT for k in range(SEAT_COUNT)]


def _first_seat(round_no: int) -> int:
    return (round_no - 1) % SEAT_COUNT


def _ap_cap(round_no: int, rules: Rules) -> int:
    cap = rules.ap_per_turn
    if rules.ap_mid_round > 1 and round_no >= rules.ap_mid_round:
        cap = max(cap, rules.ap_mid)
    if rules.ap_late_round > 1 and round_no >= rules.ap_late_round:
        cap = max(cap, rules.ap_late)
    return cap


def _ap_schedule(rules: Rules) -> list[dict]:
    tiers = [{"from_round": 1, "ap": rules.ap_per_turn}]
    for r, a in ((rules.ap_mid_round, rules.ap_mid), (rules.ap_late_round, rules.ap_late)):
        if r > 1 and a > tiers[-1]["ap"] and r > tiers[-1]["from_round"]:
            tiers.append({"from_round": int(r), "ap": int(a)})
    return tiers


def _cheb(a: tuple[int, int], b: tuple[int, int]) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _manhattan(a: tuple[int, int], b: tuple[int, int]) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class MiniCiv2v2(GameKernel):
    """十八乘九方寸文明 2v2，六方法纯函数式内核。"""

    # ------------------------------------------------------------------ 1) 开局
    def init(self, seed: int, config: dict, seats: int) -> Civ2State:
        if seats != SEAT_COUNT:
            raise ValueError(f"mini-civ-2v2 固定 4 座，收到 seats={seats}")
        rules = _rules_from_config(config)
        teams = _teams_from_config(config)
        rng = random.Random(seed)

        grid, nodes = _generate_map(rng, rules)
        event_order = list(EVENT_DECK)
        rng.shuffle(event_order)
        events = tuple(event_order[:3])
        objectives = tuple(rng.choice(OBJECTIVE_DECK) for _ in range(SEAT_COUNT))

        units = []
        for seat in range(SEAT_COUNT):
            x, y = CAPITALS[seat]
            units.append(Unit(
                uid=f"u{seat + 1}", seat=seat, x=x, y=y,
                hp=rules.unit_hp, max_hp=rules.unit_hp, atk=rules.unit_atk,
            ))
        n = SEAT_COUNT
        return Civ2State(
            tick=0,
            round=1,
            active=_first_seat(1),
            ap=_ap_cap(1, rules),
            rules=rules,
            teams=teams,
            map=tuple(grid),
            nodes=tuple(nodes),
            units=tuple(units),
            food=(rules.start_food,) * n,
            ore=(rules.start_ore,) * n,
            kills=(0,) * n,
            cap_hp=(rules.capital_hp,) * n,
            cap_max_hp=(rules.capital_hp,) * n,
            fortify_count=(0,) * n,
            objectives=objectives,
            events=events,
            next_uid=SEAT_COUNT + 1,
        )

    # ------------------------------------------------------------------ 2) 观察
    def observe(self, state: Civ2State, seat: int) -> dict:
        if seat not in range(SEAT_COUNT):
            seat = 0
        rules = state.rules
        allies = self._allies(state, seat)
        ally = next(s for s in allies if s != seat)
        enemies = self._enemies(state, seat)
        seen = self._vision_cells(state, seat)
        enemy_units = []
        for e in enemies:
            for u in self._units_of(state, e):
                if (u.x, u.y) in seen:
                    enemy_units.append({
                        "id": u.uid, "seat": e, "pos": [u.x, u.y],
                        "hp": u.hp, "max_hp": u.max_hp, "atk": u.atk, "forges": u.forges,
                    })
        ev = self._event_of(state, state.round)
        objective_id = state.objectives[seat]
        objective_done = self._objective_done(state, seat, objective_id)
        team_nodes = self._team_nodes_of(state, seat)
        own_nodes = sum(1 for n in state.nodes if n.owner == seat)
        ally_nodes = sum(1 for n in state.nodes if n.owner == ally)
        legal = self._legal_for(state, seat) if not self._terminal(state) else ["STAY"]
        recruit_cost = self._recruit_cost(state)
        recruit_blocked = None
        if (not self._terminal(state) and state.active == seat
                and state.food[seat] >= recruit_cost
                and not any(a.startswith("RECRUIT:") for a in legal)):
            recruit_blocked = "no_empty_tile_near_capital"
        visible = {
            "width": rules.width,
            "height": rules.height,
            "round": state.round,
            "max_rounds": rules.rounds,
            "active_seat": state.active,
            "turn_order": _round_order(state.round),
            "ap": state.ap,
            "max_ap": _ap_cap(state.round, rules),
            "ap_schedule": _ap_schedule(rules),
            "teams": list(state.teams),
            "map": list(state.map),
            "nodes": [
                {"id": n.nid, "type": n.kind, "pos": [n.x, n.y], "owner": n.owner}
                for n in state.nodes
            ],
            "capitals": [self._capital_dict(state, i) for i in range(SEAT_COUNT)],
            "enemy_units": enemy_units,
            "event": self._event_info(state, ev),
            "events": list(state.last_events),
            "event_log": list(state.event_log),
            "winner": None,
            "winner_team": state.winner_team,
            "end_reason": state.end_reason,
            # 平台通用帧字段（非网格玩法留空）
            "turn": state.active,
            "players": [],
            "food": [],
        }
        you = {
            "seat": seat,
            "team": state.teams[seat],
            "food": state.food[seat],
            "ore": state.ore[seat],
            "kills": state.kills[seat],
            "recruit_cost": recruit_cost,
            "recruit_blocked": recruit_blocked,
            "forge_cost": self._forge_cost(state),
            "fortify_cost": self._fortify_cost(state),
            "capital": self._own_capital_dict(state, seat),
            "siege": {
                "team_nodes": team_nodes,
                "own_nodes": own_nodes,
                "ally_nodes": ally_nodes,
                "required": rules.capital_siege_nodes,
                "ready": team_nodes >= rules.capital_siege_nodes,
            },
            "objective": {
                "id": objective_id,
                "desc": OBJECTIVE_DESC[objective_id],
                "done": objective_done,
            },
            "units": [self._unit_dict(u) for u in self._units_of(state, seat)],
            "ally": {
                "seat": ally,
                "team": state.teams[ally],
                "food": state.food[ally],
                "ore": state.ore[ally],
                "kills": state.kills[ally],
                "capital": self._own_capital_dict(state, ally),
                "units": [self._unit_dict(u) for u in self._units_of(state, ally)],
            },
        }
        return {
            "tick": state.tick,
            "you": you,
            "visible": visible,
            "legal_actions": legal,
        }

    # -------------------------------------------------------------- 2b) 观战全局视角
    def spectate(self, state: Civ2State) -> dict:
        """观战全局帧（无迷雾）：地图全显、4 座资源/密令/首都/全部单位/事件全量。"""
        rules = state.rules
        ev = self._event_of(state, state.round)

        players = []
        for i in range(SEAT_COUNT):
            obj_id = state.objectives[i]
            farm_count = sum(1 for n in state.nodes if n.owner == i and n.kind == "farm")
            mine_count = sum(1 for n in state.nodes if n.owner == i and n.kind == "mine")
            players.append({
                "seat": i,
                "team": state.teams[i],
                "food": state.food[i],
                "ore": state.ore[i],
                "kills": state.kills[i],
                "farm_count": farm_count,
                "mine_count": mine_count,
                "capital": self._own_capital_dict(state, i),
                "objective": {
                    "id": obj_id,
                    "desc": OBJECTIVE_DESC[obj_id],
                    "done": self._objective_done(state, i, obj_id),
                },
                "units": [self._unit_dict(u) for u in self._units_of(state, i)],
            })

        all_units = []
        for seat in range(SEAT_COUNT):
            for u in self._units_of(state, seat):
                all_units.append({"seat": u.seat, **self._unit_dict(u)})

        visible = {
            "spectator": True,
            "width": rules.width,
            "height": rules.height,
            "round": state.round,
            "max_rounds": rules.rounds,
            "active_seat": state.active,
            "turn_order": _round_order(state.round),
            "ap": state.ap,
            "max_ap": _ap_cap(state.round, rules),
            "ap_schedule": _ap_schedule(rules),
            "teams": list(state.teams),
            "map": list(state.map),
            "nodes": [
                {"id": n.nid, "type": n.kind, "pos": [n.x, n.y], "owner": n.owner}
                for n in state.nodes
            ],
            "capitals": [self._capital_dict(state, i) for i in range(SEAT_COUNT)],
            "units": all_units,
            "players": players,
            "event": self._event_info(state, ev),
            "events": list(state.last_events),
            "event_log": list(state.event_log),
            "winner": None,
            "winner_team": state.winner_team,
            "end_reason": state.end_reason,
            # 平台通用帧字段（非网格玩法留空）
            "turn": state.active,
            "food": [],
        }
        return {"tick": state.tick, "visible": visible}

    # ------------------------------------------------------------------ 3) 推进
    def step(self, state: Civ2State, actions: list[dict]) -> Civ2State:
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
            act = "END"
            note = f"seat{seat} 非法动作兜底 → END"
        else:
            note = ""
        return self._apply_action(state, seat, act, fallback_note=note)

    # ------------------------------------------------------------------ 4) 结算
    def result(self, state: Civ2State) -> dict:
        scores = [self._civil_score(state, i) for i in range(SEAT_COUNT)]
        team0 = state.teams[0]
        totals: dict[str, int] = {}
        for s, t in zip(scores, state.teams):
            totals[t] = totals.get(t, 0) + s
        other = next(t for t in totals if t != team0)
        wt = state.winner_team
        if wt is None:
            if state.end_reason is None:
                # 未终局（正常不应被调用）：按当前队总分临时比
                outcome = "win" if totals[team0] > totals[other] else (
                    "loss" if totals[other] > totals[team0] else "draw")
            else:
                outcome = "draw"
        else:
            outcome = "win" if wt == team0 else "loss"
        return {
            "scores": scores,
            "outcome": outcome,
            "winner": None,
            "winner_team": wt,
            "reason": state.end_reason,
            "team_scores": totals,
            "objectives": {
                str(i): {"id": state.objectives[i], "done": self._objective_done(state, i, state.objectives[i])}
                for i in range(SEAT_COUNT)
            },
        }

    # ------------------------------------------------------------------ 5) 终局
    def is_terminal(self, state: Civ2State) -> bool:
        return self._terminal(state)

    # ------------------------------------------------------------------ 6) 指纹
    def hash(self, state: Civ2State) -> str:
        payload = (
            state.tick, state.round, state.active, state.ap, state.rules, state.teams,
            state.map, state.nodes, state.units,
            state.food, state.ore, state.kills,
            state.cap_hp, state.cap_max_hp, state.fortify_count,
            state.objectives, state.events,
            state.winner_team, state.end_reason, state.last_events, state.event_log, state.next_uid,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # ================================================================== 内部规则
    def _terminal(self, state: Civ2State) -> bool:
        return state.winner_team is not None or state.end_reason is not None

    @staticmethod
    def _allies(state: Civ2State, seat: int) -> list[int]:
        return [i for i in range(SEAT_COUNT) if state.teams[i] == state.teams[seat]]

    @staticmethod
    def _enemies(state: Civ2State, seat: int) -> list[int]:
        return [i for i in range(SEAT_COUNT) if state.teams[i] != state.teams[seat]]

    def _team_nodes_of(self, state: Civ2State, seat: int) -> int:
        label = state.teams[seat]
        return sum(1 for n in state.nodes if n.owner >= 0 and state.teams[n.owner] == label)

    def _unit_dict(self, u: Unit) -> dict:
        return {
            "id": u.uid, "pos": [u.x, u.y],
            "hp": u.hp, "max_hp": u.max_hp, "atk": u.atk,
            "moved": u.moved, "attacked": u.attacked,
            "fresh": u.fresh, "forges": u.forges,
        }

    def _capital_dict(self, state: Civ2State, i: int) -> dict:
        cx, cy = CAPITALS[i]
        return {
            "seat": i, "team": state.teams[i], "pos": [cx, cy],
            "hp": state.cap_hp[i], "max_hp": state.cap_max_hp[i],
            "fortify_count": state.fortify_count[i],
            "fortify_max": state.rules.fortify_max,
            "retaliate": state.rules.capital_retaliate,
        }

    def _own_capital_dict(self, state: Civ2State, i: int) -> dict:
        cx, cy = CAPITALS[i]
        return {
            "pos": [cx, cy],
            "hp": state.cap_hp[i], "max_hp": state.cap_max_hp[i],
            "fortify_count": state.fortify_count[i],
            "fortify_max": state.rules.fortify_max,
            "retaliate": state.rules.capital_retaliate,
        }

    def _units_of(self, state: Civ2State, seat: int) -> list[Unit]:
        units = [u for u in state.units if u.seat == seat]
        units.sort(key=lambda u: int(u.uid[1:]))
        return units

    def _cell(self, state: Civ2State, x: int, y: int) -> str:
        if not (0 <= x < state.rules.width and 0 <= y < state.rules.height):
            return CELL_MOUNTAIN
        return state.map[y][x]

    def _event_of(self, state: Civ2State, round_no: int) -> str | None:
        if round_no in EVENT_ROUNDS:
            idx = EVENT_ROUNDS.index(round_no)
            if idx < len(state.events):
                return state.events[idx]
        return None

    def _event_info(self, state: Civ2State, ev: str | None) -> dict | None:
        if not ev:
            return None
        info = {"id": ev, "name": EVENT_NAMES[ev], "desc": EVENT_DESC[ev], "effects": {}}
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

    def _recruit_cost(self, state: Civ2State) -> int:
        rules = state.rules
        ev = self._event_of(state, state.round)
        cost = rules.recruit_cost
        if ev == "conscription":
            cost = max(1, cost - rules.event_discount)
        return cost

    def _forge_cost(self, state: Civ2State) -> int:
        rules = state.rules
        ev = self._event_of(state, state.round)
        cost = rules.forge_cost
        if ev == "armament":
            cost = max(1, cost - rules.event_discount)
        return cost

    def _fortify_cost(self, state: Civ2State) -> int:
        rules = state.rules
        ev = self._event_of(state, state.round)
        cost = rules.fortify_cost
        if ev == "armament":
            cost = max(1, cost - rules.event_discount)
        return cost

    def _vision_cells(self, state: Civ2State, seat: int) -> set[tuple[int, int]]:
        """阵营共享视野：自己 + 队友的首都与单位，曼哈顿半径 unit_vision。"""
        rules = state.rules
        w, h = rules.width, rules.height
        r = rules.unit_vision
        centers = []
        for s in self._allies(state, seat):
            centers.append(CAPITALS[s])
            centers += [(u.x, u.y) for u in self._units_of(state, s)]
        seen: set[tuple[int, int]] = set()
        for cx, cy in centers:
            for y in range(max(0, cy - r), min(h, cy + r + 1)):
                for x in range(max(0, cx - r), min(w, cx + r + 1)):
                    if abs(x - cx) + abs(y - cy) <= r:
                        seen.add((x, y))
        return seen

    def _legal_for(self, state: Civ2State, seat: int) -> list[str]:
        """当前可出的全部原子动作串（平台是唯一合法性来源）。"""
        if self._terminal(state):
            return ["STAY"]
        if state.active != seat:
            return ["STAY"]
        rules = state.rules
        w, h = rules.width, rules.height
        enemies = self._enemies(state, seat)
        enemy_caps = {CAPITALS[e] for e in enemies}
        occupied = {(u.x, u.y): u for u in state.units}
        siege_ready = self._team_nodes_of(state, seat) >= rules.capital_siege_nodes
        ops: list[str] = []

        for u in self._units_of(state, seat):
            fresh_block = u.fresh
            if not fresh_block and not u.moved:
                for dx, dy in DIRS:
                    nx, ny = u.x + dx, u.y + dy
                    if not (0 <= nx < w and 0 <= ny < h):
                        continue
                    if self._cell(state, nx, ny) == CELL_MOUNTAIN:
                        continue
                    if (nx, ny) in occupied:
                        continue
                    if (nx, ny) in enemy_caps:
                        continue
                    ops.append(f"MOVE:{u.uid}:{nx},{ny}")
            if not fresh_block and not u.attacked:
                for e in enemies:
                    for eu in self._units_of(state, e):
                        if abs(eu.x - u.x) + abs(eu.y - u.y) == 1:
                            ops.append(f"ATTACK:{u.uid}:{eu.uid}")
                if siege_ready:
                    for e in enemies:
                        cx, cy = CAPITALS[e]
                        if abs(cx - u.x) + abs(cy - u.y) == 1:
                            ops.append(f"ATTACK:{u.uid}:CAPITAL:{e}")

        if state.food[seat] >= self._recruit_cost(state):
            own_cap = CAPITALS[seat]
            spawn_cells = [own_cap] + [(own_cap[0] + dx, own_cap[1] + dy) for dx, dy in DIRS]
            for sx, sy in spawn_cells:
                if not (0 <= sx < w and 0 <= sy < h):
                    continue
                if self._cell(state, sx, sy) == CELL_MOUNTAIN:
                    continue
                if (sx, sy) in occupied or (sx, sy) in enemy_caps:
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

    def _apply_action(self, state: Civ2State, seat: int, act: str, fallback_note: str = "") -> Civ2State:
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
        winner_team = state.winner_team
        end_reason = state.end_reason
        enemies = self._enemies(state, seat)

        if op == "MOVE" and len(parts) == 3:
            uid = parts[1]
            xy = parts[2].split(",")
            nx, ny = int(xy[0]), int(xy[1])
            idx = next((i for i, u in enumerate(units) if u.uid == uid and u.seat == seat), None)
            if idx is not None:
                u = units[idx]
                units[idx] = replace(u, x=nx, y=ny, moved=True)
                last_events.append(f"seat{seat} {uid} 移动到 ({nx},{ny})")
                # 资源点易手：走过队友名下资源点是无友伤 no-op；中立 / 敌方才易手并立即结算
                for ni, n in enumerate(nodes):
                    if n.x == nx and n.y == ny and n.owner != seat:
                        if n.owner >= 0 and state.teams[n.owner] == state.teams[seat]:
                            break  # 队友领地：不易手、不结算、无事件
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
        elif op == "ATTACK" and len(parts) == 4 and parts[2] == "CAPITAL":
            # 攻击敌方首都：ATTACK:<unit>:CAPITAL:<敌方seat>
            uid = parts[1]
            try:
                target_seat = int(parts[3])
            except ValueError:
                target_seat = -1
            idx = next((i for i, u in enumerate(units) if u.uid == uid and u.seat == seat), None)
            if idx is not None and target_seat in enemies:
                attacker = replace(units[idx], attacked=True)
                units[idx] = attacker
                dmg = attacker.atk
                cap_hp[target_seat] = max(0, cap_hp[target_seat] - dmg)
                last_events.append(
                    f"seat{seat} {uid} 攻击 seat{target_seat} 首都：-{dmg} HP（剩 {cap_hp[target_seat]}）"
                )
                if cap_hp[target_seat] <= 0:
                    winner_team = state.teams[seat]
                    end_reason = "capital"
                    last_events.append(
                        f"seat{seat} 摧毁 seat{target_seat} 首都，队伍 {winner_team} 直接获胜"
                    )
                elif rules.capital_retaliate > 0 and attacker.forges == 0:
                    counter_dmg = rules.capital_retaliate
                    new_hp = max(0, attacker.hp - counter_dmg)
                    if new_hp <= 0:
                        units = [uu for uu in units if uu.uid != uid]
                        kills[target_seat] += 1
                        last_events.append(
                            f"seat{target_seat} 首都守军反击：{uid} 在 ({attacker.x},{attacker.y}) 受到 {counter_dmg} 点伤害阵亡"
                            f"（seat{target_seat} 累计击杀 {kills[target_seat]}）"
                        )
                    else:
                        units[idx] = replace(attacker, hp=new_hp)
                        last_events.append(
                            f"seat{target_seat} 首都守军反击：{uid} 受到 {counter_dmg} 点伤害（剩 {new_hp} HP）"
                        )
        elif op == "ATTACK" and len(parts) == 3:
            uid, target = parts[1], parts[2]
            idx = next((i for i, u in enumerate(units) if u.uid == uid and u.seat == seat), None)
            if idx is not None:
                attacker = replace(units[idx], attacked=True)
                units[idx] = attacker
                # 无友伤：目标必须是敌方座位的单位
                ti = next((i for i, x in enumerate(units)
                           if x.uid == target and x.seat in enemies), None)
                if ti is not None:
                    victim = units[ti]
                    guard = rules.forest_guard if self._cell(state, victim.x, victim.y) == CELL_FOREST else 0
                    dmg = max(1, attacker.atk - guard)
                    new_hp = max(0, victim.hp - dmg)
                    last_events.append(
                        f"seat{seat} {uid} 攻击 seat{victim.seat} {target}：-{dmg} HP（剩 {new_hp}）"
                    )
                    if new_hp <= 0:
                        units = [uu for uu in units if uu.uid != target]
                        kills[seat] += 1
                        last_events.append(
                            f"seat{seat} {uid} 击杀 seat{victim.seat} {target} 于 ({victim.x},{victim.y})"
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
            winner_team=winner_team,
            end_reason=end_reason,
            last_events=tuple(last_events),
            event_log=tuple(list(state.event_log) + last_events)[-EVENT_LOG_MAX:],
            next_uid=next_uid,
        )
        if winner_team is not None or end_reason is not None:
            return nxt
        if nxt.ap <= 0:
            return self._pass_turn(nxt)
        return nxt

    def _pass_turn(self, state: Civ2State) -> Civ2State:
        """结束当前行动方，按本回合顺位切到下一座；最后一座后进下一大回合或终局计分。"""
        rules = state.rules
        order = _round_order(state.round)
        pos = order.index(state.active)
        round_over = pos == len(order) - 1
        new_round = False
        if not round_over:
            next_active = order[pos + 1]
            next_round = state.round
            events: list[str] = list(state.last_events)
        else:
            if state.round >= rules.rounds:
                wt = self._resolve_rounds(state)
                evs = list(state.last_events)
                tail = (
                    f"{rules.rounds} 大回合结束："
                    + ("平局" if wt is None else f"队伍 {wt} 文明分胜出")
                )
                evs.append(tail)
                return replace(state, active=state.active, ap=0, winner_team=wt,
                               end_reason="rounds", last_events=tuple(evs),
                               event_log=tuple(list(state.event_log) + [tail])[-EVENT_LOG_MAX:])
            next_round = state.round + 1
            next_order = _round_order(next_round)
            next_active = next_order[0]
            events = [f"大回合 {next_round}：行动顺序 " + " → ".join(f"seat{s}" for s in next_order)]
            new_round = True

        # 新行动方回合开始：事件提示 + 周期收益 + 单位状态重置 + AP（按当前大回合上限）
        started = list(events)
        ev = self._event_of(state, next_round)
        if next_round != state.round and next_active == _first_seat(next_round) and ev:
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

        ap = new_cap
        if new_round:
            event_log = tuple(events)[-EVENT_LOG_MAX:]
        else:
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

    def _objective_done(self, state: Civ2State, seat: int, objective: str) -> bool:
        if objective == "granary":
            return sum(1 for n in state.nodes if n.owner == seat and n.kind == "farm") >= 3
        if objective == "ore_lord":
            return sum(1 for n in state.nodes if n.owner == seat and n.kind == "mine") >= 3
        if objective == "warlord":
            return state.kills[seat] >= 2
        return False

    def _civil_score(self, state: Civ2State, seat: int) -> int:
        owned = sum(1 for n in state.nodes if n.owner == seat)
        alive = sum(1 for u in state.units if u.seat == seat)
        score = owned * 3 + alive * 2
        if self._objective_done(state, seat, state.objectives[seat]):
            score += 6
        return score

    def _resolve_rounds(self, state: Civ2State) -> str | None:
        """20 回合封顶：比两队总分，依次比阵营资源点合计 → 存活总血量 → 剩余粮+矿 → 平局。"""
        labels: list[str] = []
        for t in state.teams:
            if t not in labels:
                labels.append(t)
        a, b = labels[0], labels[1]

        def team_sum(label: str, fn) -> int:
            return sum(fn(i) for i in range(SEAT_COUNT) if state.teams[i] == label)

        for fn in (
            lambda i: self._civil_score(state, i),
            lambda i: sum(1 for n in state.nodes if n.owner == i),
            lambda i: sum(u.hp for u in state.units if u.seat == i),
            lambda i: state.food[i] + state.ore[i],
        ):
            sa, sb = team_sum(a, fn), team_sum(b, fn)
            if sa != sb:
                return a if sa > sb else b
        return None


# ====================================================================== 地图生成
def _quad_orbit(w: int, h: int, p: tuple[int, int]) -> tuple[tuple[int, int], ...]:
    """四象限镜像轨道：{(x,y), (w-1-x,y), (x,h-1-y), (w-1-x,h-1-y)}。"""
    x, y = p
    return ((x, y), (w - 1 - x, y), (x, h - 1 - y), (w - 1 - x, h - 1 - y))


def _generate_map(rng: random.Random, rules: Rules) -> tuple[list[str], list[Node]]:
    w, h = rules.width, rules.height
    cap_zone = set()
    for cx, cy in CAPITALS:
        cap_zone.add((cx, cy))
        for dx, dy in DIRS:
            nx, ny = cx + dx, cy + dy
            if 0 <= nx < w and 0 <= ny < h:
                cap_zone.add((nx, ny))

    # 基本域：x=0..w/2-1, y=0..h/2-1（36 个 4 格轨道）；中轴行 y=h//2 恒为平原界河
    reps = [(x, y) for y in range(h // 2) for x in range(w // 2)]

    def in_cap_zone(p: tuple[int, int]) -> bool:
        return p in cap_zone or any(c in cap_zone for c in _quad_orbit(w, h, p))

    # 资源点不放接缝列 x=w/2-1：否则镜像到 x=w/2，成对相邻（资源点要求互不相邻）
    node_candidates = [p for p in reps if not in_cap_zone(p) and p[0] != w // 2 - 1]
    total_quads = rules.farm_quads + rules.mine_quads
    quad_positions: list[tuple[int, int]] = []
    for _ in range(400):
        pool = list(node_candidates)
        rng.shuffle(pool)
        picked: list[tuple[int, int]] = []
        picked_cells: set[tuple[int, int]] = set()
        for p in pool:
            if len(picked) >= total_quads:
                break
            cells = _quad_orbit(w, h, p)
            if any(_cheb(c, e) <= 1 for c in cells for e in picked_cells):
                continue
            picked.append(p)
            picked_cells.update(cells)
        if len(picked) < total_quads:
            continue
        central = sum(1 for p in picked if _manhattan(p, LANE_CENTER) <= 3)
        if central >= 2:
            quad_positions = picked
            break
    if not quad_positions:
        pool = list(node_candidates)
        rng.shuffle(pool)
        quad_positions = pool[:total_quads]

    rng.shuffle(quad_positions)
    farm_quads = quad_positions[:rules.farm_quads]
    mine_quads = quad_positions[rules.farm_quads:rules.farm_quads + rules.mine_quads]
    nodes: list[Node] = []
    farm_cells = []
    mine_cells = []
    for p in farm_quads:
        farm_cells.extend(_quad_orbit(w, h, p))
    for p in mine_quads:
        mine_cells.extend(_quad_orbit(w, h, p))
    for i, (x, y) in enumerate(sorted(farm_cells), start=1):
        nodes.append(Node(nid=f"f{i}", kind="farm", x=x, y=y))
    for i, (x, y) in enumerate(sorted(mine_cells), start=1):
        nodes.append(Node(nid=f"m{i}", kind="mine", x=x, y=y))

    node_cells = {(n.x, n.y) for n in nodes}
    terrain_candidates = [
        p for p in reps
        if not in_cap_zone(p) and not any(c in node_cells for c in _quad_orbit(w, h, p))
    ]

    def connected(grid_chars: list[list[str]]) -> bool:
        start = CAPITALS[0]
        seen = {start}
        stack = [start]
        while stack:
            x, y = stack.pop()
            for dx, dy in DIRS:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                    if grid_chars[ny][nx] == CELL_MOUNTAIN:
                        continue
                    seen.add((nx, ny))
                    stack.append((nx, ny))
        must = set(CAPITALS) | node_cells
        return all(c in seen for c in must)

    best_grid = None
    for _ in range(120):
        pool = list(terrain_candidates)
        rng.shuffle(pool)
        chosen_m: set[tuple[int, int]] = set()
        m_quads: list[tuple[tuple[int, int], ...]] = []
        for p in pool:
            if len(m_quads) >= rules.mountain_quads:
                break
            cells = _quad_orbit(w, h, p)
            if any(c in chosen_m for c in cells):
                continue
            m_quads.append(cells)
            chosen_m.update(cells)
        chosen_f: set[tuple[int, int]] = set()
        f_quads: list[tuple[tuple[int, int], ...]] = []
        for p in pool:
            if len(f_quads) >= rules.forest_quads:
                break
            cells = _quad_orbit(w, h, p)
            if any(c in chosen_m or c in chosen_f for c in cells):
                continue
            f_quads.append(cells)
            chosen_f.update(cells)
        grid_chars = [["." for _ in range(w)] for _ in range(h)]
        for quad in m_quads:
            for x, y in quad:
                grid_chars[y][x] = CELL_MOUNTAIN
        for quad in f_quads:
            for x, y in quad:
                grid_chars[y][x] = CELL_FOREST
        if connected(grid_chars):
            best_grid = grid_chars
            break
    if best_grid is None:
        # 兜底：只放森林、不放山，连通性必然满足
        grid_chars = [["." for _ in range(w)] for _ in range(h)]
        pool = list(terrain_candidates)
        rng.shuffle(pool)
        for p in pool[:rules.forest_quads]:
            for x, y in _quad_orbit(w, h, p):
                grid_chars[y][x] = CELL_FOREST
        best_grid = grid_chars

    grid = ["".join(row) for row in best_grid]
    return grid, nodes