"""裂谷推塔（lane-clash）：2v2 单路推塔 MOBA 内核。

规则一句话：一条 21 格的路上，两队各两人，从自家基地出发，先拆掉对面基地的队赢；
超时按「基地血量 > 塔血量 > 总伤害」判，仍平则平局。

每 tick 每座一个动作（全同时结算）：
  ADVANCE  朝敌方方向走一格（结构格、活人占的格走不进去）
  RETREAT  朝自家方向退一格
  ATTACK   打相邻（距离 1）的敌人：优先英雄，其次建筑
  STAY     不动

结算顺序：先按移动后的位置结算攻击（所以撤退能拉开距离、躲掉这一下），再还手、
再脱战回血（身边 3 格无敌人才回）。

建筑：每队 1 塔 + 1 基地。塔没倒基地无敌；塔/基地每 tick 会对相邻敌方英雄还手。
英雄死亡后回出生点，冷却 respawn_ticks 个 tick 满血复活。

纯标准库、无随机（seed 只为契约保留）、状态不可变。
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

ACTIONS = ("ADVANCE", "RETREAT", "ATTACK", "STAY")

DEFAULTS = {
    "length": 21,
    "max_ticks": 160,
    "hero_hp": 100,
    "hero_atk": 20,
    "respawn_ticks": 6,
    "tower_hp": 160,
    "tower_atk": 12,
    "base_hp": 360,
    "base_atk": 16,
    "hero_regen": 6,
}

TEAM_NAMES = ("蓝队", "红队")


@dataclass(frozen=True)
class Hero:
    seat: int
    team: int
    pos: int
    hp: int
    respawn: int
    damage: int


@dataclass(frozen=True)
class Structure:
    team: int
    kind: str  # "tower" | "base"
    pos: int
    hp: int
    max_hp: int


@dataclass(frozen=True)
class LaneState:
    tick: int
    length: int
    max_ticks: int
    hero_hp: int
    hero_atk: int
    respawn_ticks: int
    heroes: tuple[Hero, ...]
    structures: tuple[Structure, ...]
    events: tuple[str, ...] = ()


def _int_cfg(config: dict, key: str) -> int:
    try:
        val = int(config.get(key, DEFAULTS[key]))
    except (TypeError, ValueError):
        return int(DEFAULTS[key])
    return val if val > 0 else int(DEFAULTS[key])


def _team_ids(config: dict, seats: int) -> list[int]:
    """把 config["teams"]（字符串标签）归一成 0/1；缺省按前后半场分队。"""
    raw = config.get("teams")
    if not raw:
        if seats < 2 or seats % 2:
            raise ValueError("lane-clash 需要偶数个座位（两队人数相同）")
        return [0] * (seats // 2) + [1] * (seats // 2)
    if len(raw) != seats:
        raise ValueError(f"teams 长度 {len(raw)} 与座位数 {seats} 不一致")
    order: list[str] = []
    for label in raw:
        key = str(label)
        if key not in order:
            order.append(key)
    if len(order) != 2:
        raise ValueError(f"lane-clash 是 2 队局，收到 {len(order)} 队")
    ids = [order.index(str(label)) for label in raw]
    if ids.count(0) != ids.count(1):
        raise ValueError("两队人数必须相同")
    return ids


class LaneClash:
    """GameKernel 六方法实现。"""

    def init(self, seed: int, config: dict, seats: int) -> LaneState:
        length = max(11, _int_cfg(config, "length"))
        max_ticks = _int_cfg(config, "max_ticks")
        hero_hp = _int_cfg(config, "hero_hp")
        teams = _team_ids(config or {}, seats)
        per_team = seats // 2
        towers = {0: length // 3, 1: length - 1 - length // 3}

        structures = []
        for team in (0, 1):
            structures.append(Structure(team, "base", 0 if team == 0 else length - 1,
                                        _int_cfg(config, "base_hp"), _int_cfg(config, "base_hp")))
            structures.append(Structure(team, "tower", towers[team],
                                        _int_cfg(config, "tower_hp"), _int_cfg(config, "tower_hp")))

        heroes = []
        seen = {0: 0, 1: 0}
        for seat, team in enumerate(teams):
            idx = seen[team]
            seen[team] += 1
            pos = 2 + idx if team == 0 else length - 3 - idx
            pos = min(max(pos, 1), length - 2)
            heroes.append(Hero(seat, team, pos, hero_hp, 0, 0))

        return LaneState(
            tick=0,
            length=length,
            max_ticks=max_ticks,
            hero_hp=hero_hp,
            hero_atk=_int_cfg(config, "hero_atk"),
            respawn_ticks=_int_cfg(config, "respawn_ticks"),
            heroes=tuple(heroes),
            structures=tuple(structures),
            events=(f"开局：{per_team}v{per_team}，推掉对面基地者胜",),
        )

    # ---- 查询 ----

    def _spawn(self, state: LaneState, hero: Hero) -> int:
        idx = sum(1 for h in state.heroes if h.team == hero.team and h.seat < hero.seat)
        pos = 2 + idx if hero.team == 0 else state.length - 3 - idx
        return min(max(pos, 1), state.length - 2)

    def _blocked(self, state: LaneState, team: int) -> set[int]:
        """某队视角的不可进入格：活人 + 敌方建筑（自家塔/基地可穿行）。"""
        out = {s.pos for s in state.structures if s.hp > 0 and s.team != team}
        out |= {h.pos for h in state.heroes if h.hp > 0}
        return out

    def _step_options(self, state: LaneState, seat: int) -> list[str]:
        hero = state.heroes[seat]
        if hero.hp <= 0:
            return ["STAY"]
        block = self._blocked(state, hero.team)
        block.discard(hero.pos)
        step = 1 if hero.team == 0 else -1
        legal = []
        for name, delta in (("ADVANCE", step), ("RETREAT", -step)):
            tgt = hero.pos + delta
            if 0 <= tgt < state.length and tgt not in block:
                legal.append(name)
        legal.append("ATTACK")
        legal.append("STAY")
        return legal

    def observe(self, state: LaneState, seat: int) -> dict:
        hero = state.heroes[seat]
        legal = self._step_options(state, seat)
        if "ATTACK" in legal and not self._has_target(state, hero):
            legal = [a for a in legal if a != "ATTACK"]
        base = {s.team: s for s in state.structures if s.kind == "base"}
        winner = self.winner_team(state)
        visible = {
            "length": state.length,
            "tick": state.tick,
            "max_ticks": state.max_ticks,
            "teams": [str(h.team) for h in state.heroes],
            "heroes": [
                {
                    "seat": h.seat,
                    "team": h.team,
                    "pos": h.pos,
                    "hp": h.hp,
                    "max_hp": state.hero_hp,
                    "respawn_in": h.respawn,
                    "alive": h.hp > 0,
                    "damage": h.damage,
                }
                for h in state.heroes
            ],
            "structures": [
                {"team": s.team, "kind": s.kind, "pos": s.pos, "hp": s.hp, "max_hp": s.max_hp}
                for s in state.structures
            ],
            "base_hp": {str(t): base[t].hp for t in sorted(base)},
            "winner_team": None if winner is None else str(winner),
            "events": list(state.events),
        }
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "team": hero.team,
                "pos": hero.pos,
                "hp": hero.hp,
                "max_hp": state.hero_hp,
                "respawn_in": hero.respawn,
                "damage": hero.damage,
            },
            "visible": visible,
            "legal_actions": legal,
        }

    def _has_target(self, state: LaneState, hero: Hero) -> bool:
        for other in state.heroes:
            if other.team != hero.team and other.hp > 0 and abs(other.pos - hero.pos) == 1:
                return True
        tower_up = {s.team: s.hp > 0 for s in state.structures if s.kind == "tower"}
        for s in state.structures:
            if s.team == hero.team or s.hp <= 0 or abs(s.pos - hero.pos) != 1:
                continue
            if s.kind == "base" and tower_up.get(s.team, False):
                continue
            return True
        return False

    # ---- 推进 ----

    def step(self, state: LaneState, actions: list[dict]) -> LaneState:
        if self.is_terminal(state):
            return state
        n = len(state.heroes)
        acts = []
        for i in range(n):
            item = actions[i] if i < len(actions) else {}
            name = item.get("action") if isinstance(item, dict) else item
            acts.append(name if name in ACTIONS else "STAY")

        alive_before = [h.hp > 0 for h in state.heroes]
        dirs = [1 if h.team == 0 else -1 for h in state.heroes]

        moves = list(h.pos for h in state.heroes)
        for i, hero in enumerate(state.heroes):
            if not alive_before[i]:
                continue
            delta = 0
            if acts[i] == "ADVANCE":
                delta = dirs[i]
            elif acts[i] == "RETREAT":
                delta = -dirs[i]
            if not delta:
                continue
            tgt = hero.pos + delta
            block = self._blocked(state, hero.team)
            if 0 <= tgt < state.length and tgt not in block:
                moves[i] = tgt

        hero_dmg = [0] * n
        struct_dmg = [0] * len(state.structures)
        tower_up = {s.team: s.hp > 0 for s in state.structures if s.kind == "tower"}

        for i, hero in enumerate(state.heroes):
            if not alive_before[i] or acts[i] != "ATTACK":
                continue
            enemies = [
                j for j, other in enumerate(state.heroes)
                if other.team != hero.team and other.hp > 0 and abs(moves[j] - moves[i]) == 1
            ]
            if enemies:
                j = min(enemies, key=lambda k: (state.heroes[k].hp, state.heroes[k].seat))
                hero_dmg[j] += state.hero_atk
                continue
            cands = []
            for k, s in enumerate(state.structures):
                if s.team == hero.team or s.hp <= 0 or abs(s.pos - moves[i]) != 1:
                    continue
                if s.kind == "base" and tower_up.get(s.team, False):
                    continue
                cands.append(k)
            if cands:
                k = min(cands, key=lambda x: (state.structures[x].kind != "tower", state.structures[x].kind))
                struct_dmg[k] += state.hero_atk

        # 塔/基地还手：打相邻血量最低的敌方英雄
        struct_atk = {"tower": DEFAULTS["tower_atk"], "base": DEFAULTS["base_atk"]}
        for k, s in enumerate(state.structures):
            if s.hp - struct_dmg[k] <= 0:
                continue
            targets = [
                j for j, hero in enumerate(state.heroes)
                if hero.team != s.team and hero.hp > 0 and abs(moves[j] - s.pos) == 1
            ]
            if targets:
                j = min(targets, key=lambda x: (state.heroes[x].hp, state.heroes[x].seat))
                hero_dmg[j] += struct_atk[s.kind]

        events: list[str] = []
        credit = [0] * n
        for i, hero in enumerate(state.heroes):
            if not alive_before[i] or acts[i] != "ATTACK":
                continue
            enemies = [
                j for j, other in enumerate(state.heroes)
                if other.team != hero.team and other.hp > 0 and abs(moves[j] - moves[i]) == 1
            ]
            hit_struct = any(
                s.team != hero.team and s.hp > 0 and abs(s.pos - moves[i]) == 1
                and not (s.kind == "base" and tower_up.get(s.team, False))
                for s in state.structures
            )
            if enemies or hit_struct:
                credit[i] += state.hero_atk

        heroes = [
            Hero(hero.seat, hero.team, moves[i], max(0, hero.hp - hero_dmg[i]),
                 hero.respawn, hero.damage + credit[i])
            for i, hero in enumerate(state.heroes)
        ]

        # 脱战回血：身边 3 格内没有敌人、也没贴着敌方建筑，每 tick 回一点
        regen = DEFAULTS["hero_regen"]
        healed = []
        for i, hero in enumerate(heroes):
            if hero.hp <= 0:
                healed.append(hero)
                continue
            danger = any(
                other.team != hero.team and other.hp > 0 and abs(other.pos - hero.pos) <= 3
                for other in state.heroes
            ) or any(
                s.team != hero.team and s.hp > 0 and abs(s.pos - hero.pos) <= 1
                for s in state.structures
            )
            if danger:
                healed.append(hero)
            else:
                healed.append(Hero(hero.seat, hero.team, hero.pos,
                                   min(state.hero_hp, hero.hp + regen), hero.respawn, hero.damage))
        heroes = healed

        structures = []
        for k, s in enumerate(state.structures):
            hp = max(0, s.hp - struct_dmg[k])
            structures.append(Structure(s.team, s.kind, s.pos, hp, s.max_hp))
            if s.hp > 0 and hp <= 0:
                events.append(f"{TEAM_NAMES[s.team]}的{'塔' if s.kind == 'tower' else '基地'}被摧毁")

        # 伤害记账：把上面收集的目标伤害按攻击者记
        # 死亡与复活
        out = []
        for i, hero in enumerate(heroes):
            if hero.hp <= 0:
                if alive_before[i]:
                    events.append(f"{hero.seat + 1} 号阵亡")
                    out.append(Hero(hero.seat, hero.team, self._spawn(state, hero), 0,
                                    state.respawn_ticks, hero.damage))
                else:
                    left = hero.respawn - 1
                    if left <= 0:
                        events.append(f"{hero.seat + 1} 号复活")
                        out.append(Hero(hero.seat, hero.team, self._spawn(state, hero),
                                        state.hero_hp, 0, hero.damage))
                    else:
                        out.append(Hero(hero.seat, hero.team, hero.pos, 0, left, hero.damage))
            else:
                out.append(hero)

        return LaneState(
            tick=state.tick + 1,
            length=state.length,
            max_ticks=state.max_ticks,
            hero_hp=state.hero_hp,
            hero_atk=state.hero_atk,
            respawn_ticks=state.respawn_ticks,
            heroes=tuple(out),
            structures=tuple(structures),
            events=tuple(events),
        )

    # ---- 结算 ----

    def winner_team(self, state: LaneState) -> int | None:
        bases = {s.team: s for s in state.structures if s.kind == "base"}
        dead = [t for t in (0, 1) if bases.get(t) is None or bases[t].hp <= 0]
        if dead:
            return None if len(dead) == 2 else 1 - dead[0]
        if state.tick < state.max_ticks:
            return None
        key = {}
        for t in (0, 1):
            base = bases[t].hp
            tower = sum(s.hp for s in state.structures if s.team == t and s.kind == "tower")
            dmg = sum(h.damage for h in state.heroes if h.team == t)
            key[t] = (base, tower, dmg)
        if key[0] == key[1]:
            return None
        return 0 if key[0] > key[1] else 1

    def is_terminal(self, state: LaneState) -> bool:
        bases = [s for s in state.structures if s.kind == "base"]
        if any(s.hp <= 0 for s in bases):
            return True
        return state.tick >= state.max_ticks

    def result(self, state: LaneState) -> dict:
        winner = self.winner_team(state)
        seat0_team = state.heroes[0].team if state.heroes else 0
        outcome = "draw" if winner is None else ("win" if winner == seat0_team else "loss")
        return {
            "scores": [h.damage for h in state.heroes],
            "outcome": outcome,
            "winner_team": None if winner is None else str(winner),
            "winner": None,
            "detail": {
                "tick": state.tick,
                "base_hp": {str(s.team): s.hp for s in state.structures if s.kind == "base"},
                "tower_hp": {str(s.team): s.hp for s in state.structures if s.kind == "tower"},
            },
        }

    def hash(self, state: LaneState) -> str:
        parts = [f"t{state.tick}", f"L{state.length}"]
        for h in state.heroes:
            parts.append(f"h{h.seat}.{h.team}.{h.pos}.{h.hp}.{h.respawn}.{h.damage}")
        for s in state.structures:
            parts.append(f"s{s.team}.{s.kind}.{s.pos}.{s.hp}")
        return hashlib.sha256("|".join(parts).encode()).hexdigest()
