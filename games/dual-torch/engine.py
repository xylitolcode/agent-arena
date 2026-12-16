"""双炬（dual-torch）内核：双人合作守夜。

两名火炬手在同一张 7×7 棋盘上合作：点亮全部灯塔，别让影兽把两人都扑倒。
合作局（manifest backend.coop=true）：两座同一阵营，result.outcome 是整队视角，
scores 两座同分；没有对手，也没有隐藏信息。

契约：arena_engine.GameKernel 六方法；纯标准库；状态 frozen；随机只从
(seed, tick, salt) 派生，同 seed 同动作序列逐拍可复现。
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, replace

from arena_engine.kernel import GameKernel

DIRS = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}
DIR_ORDER = ("N", "S", "W", "E")
SHARD_HP = 2      # 影仆
BRUTE_HP = 5      # 影卫
SPAWN_FIRST = 3   # 第一次刷怪的 tick
SPAWN_EVERY = 4   # 之后每 4 tick 一只；每 3 只里第 3 只是影卫
MAX_MONSTERS = 6
COMBO_EACH = 2    # 同 tick 两人打同一只：每击 2 伤（合计 4）
SOLO_DMG = 1      # 单人一击 1 伤


@dataclass(frozen=True)
class Hero:
    seat: int
    x: int
    y: int
    hp: int
    alive: bool = True


@dataclass(frozen=True)
class Beacon:
    bid: str
    x: int
    y: int
    lit: bool = False


@dataclass(frozen=True)
class Monster:
    mid: str
    x: int
    y: int
    hp: int
    kind: str  # shard | brute


@dataclass(frozen=True)
class DualTorchState:
    seed: int
    size: int
    tick: int
    max_ticks: int
    hero_hp: int
    rocks: tuple[tuple[int, int], ...]
    heroes: tuple[Hero, ...]
    beacons: tuple[Beacon, ...]
    monsters: tuple[Monster, ...]
    kills: int
    next_mid: int
    next_spawn: int
    extra_spawns: int
    events: tuple[str, ...] = ()


def _rng(seed: int, *parts) -> random.Random:
    """按 (seed, *parts) 派生独立的随机源：状态里不存 RNG，回放才能逐拍对上。"""
    key = ":".join([str(seed), *(str(p) for p in parts)])
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _manh(x1: int, y1: int, x2: int, y2: int) -> int:
    return abs(x1 - x2) + abs(y1 - y2)


class DualTorch(GameKernel):
    """双人合作：移动 / 攻击 / 点灯 / 挡刀。"""

    # -- 1. 开局 ------------------------------------------------------------
    def init(self, seed: int, config: dict, seats: int) -> DualTorchState:
        if seats != 2:
            raise ValueError(f"双炬是双人合作局，需要 2 座，收到 {seats}")
        size = int(config.get("size", 7))
        max_ticks = int(config.get("max_ticks", 36))
        hero_hp = int(config.get("hero_hp", 5))
        beacon_n = int(config.get("beacons", 3))
        rock_n = int(config.get("rocks", 4))
        if size < 5:
            raise ValueError(f"棋盘至少要 5×5，收到 {size}")

        rng = random.Random(seed)
        mid = size // 2
        starts = ((mid - 1, size - 2), (mid + 1, size - 2))
        beacon_cands = [
            (1, 1), (size - 2, 1), (mid, 1),
            (1, mid - 1), (size - 2, mid - 1), (mid, 0),
        ]
        beacon_pts = rng.sample(beacon_cands, min(beacon_n, len(beacon_cands)))
        beacons = tuple(Beacon(f"b{i + 1}", x, y) for i, (x, y) in enumerate(beacon_pts))

        reserved = set(starts) | set(beacon_pts)
        rock_cands = [
            (x, y) for y in range(0, size - 2) for x in range(size) if (x, y) not in reserved
        ]
        rocks = tuple(sorted(rng.sample(rock_cands, min(rock_n, len(rock_cands)))))

        heroes = tuple(Hero(seat=i, x=x, y=y, hp=hero_hp) for i, (x, y) in enumerate(starts))
        return DualTorchState(
            seed=seed, size=size, tick=0, max_ticks=max_ticks, hero_hp=hero_hp,
            rocks=rocks, heroes=heroes, beacons=beacons, monsters=(),
            kills=0, next_mid=1, next_spawn=SPAWN_FIRST, extra_spawns=0, events=(),
        )

    # -- 2. 观察（按座位，双层都队友，无隐藏信息）----------------------------
    def observe(self, state: DualTorchState, seat: int) -> dict:
        hero = state.heroes[seat]
        over = self.is_terminal(state)
        return {
            "tick": state.tick,
            "you": {"seat": seat, "pos": [hero.x, hero.y], "hp": hero.hp, "alive": hero.alive},
            "visible": {
                "size": state.size,
                "max_ticks": state.max_ticks,
                "heroes": [
                    {"seat": h.seat, "pos": [h.x, h.y], "hp": h.hp,
                     "max_hp": state.hero_hp, "alive": h.alive}
                    for h in state.heroes
                ],
                "beacons": [
                    {"id": b.bid, "pos": [b.x, b.y], "lit": b.lit} for b in state.beacons
                ],
                "monsters": [
                    {"id": m.mid, "kind": m.kind, "pos": [m.x, m.y],
                     "hp": m.hp, "max_hp": BRUTE_HP if m.kind == "brute" else SHARD_HP}
                    for m in state.monsters
                ],
                "rocks": [[x, y] for (x, y) in state.rocks],
                "events": list(state.events),
                "over": over,
                "outcome": self._outcome(state) if over else "",
            },
            "legal_actions": self._legal_actions(state, seat),
        }

    # -- 3. 推进一回合 -------------------------------------------------------
    def step(self, state: DualTorchState, actions: list[dict]) -> DualTorchState:
        tick = state.tick + 1
        size = state.size
        rocks = set(state.rocks)
        heroes = list(state.heroes)
        beacons = list(state.beacons)
        monsters = list(state.monsters)
        events: list[str] = []

        def act_of(seat: int) -> str:
            if seat >= len(actions) or not isinstance(actions[seat], dict):
                return "WAIT"
            return str(actions[seat].get("action") or "WAIT")

        acts = [act_of(i) for i in range(len(heroes))]

        # ---- 英雄阶段：先同时解析动作意图 -----------------------------------
        moves: dict[int, tuple[int, int]] = {}
        attacks: dict[int, str] = {}
        guards: set[int] = set()
        lights: list[int] = []

        for i, a in enumerate(acts):
            h = heroes[i]
            if not h.alive:
                continue
            if a.startswith("MOVE:"):
                d = a.split(":", 1)[1]
                if d in DIRS:
                    dx, dy = DIRS[d]
                    nx, ny = h.x + dx, h.y + dy
                    if self._can_enter(state, nx, ny, heroes, monsters, rocks, mover=i):
                        moves[i] = (nx, ny)
            elif a.startswith("ATTACK:"):
                mid_ = a.split(":", 1)[1]
                if any(m.mid == mid_ and _manh(m.x, m.y, h.x, h.y) == 1 for m in monsters):
                    attacks[i] = mid_
            elif a == "LIGHT":
                b = self._beacon_at(beacons, h.x, h.y)
                if b is not None and not b.lit:
                    lights.append(i)
            elif a == "GUARD":
                guards.add(i)

        # 两人同时想挤进同一格：都没动
        if len(moves) == 2 and len(set(moves.values())) == 1:
            moves = {}
            events.append(f"t{tick} · 两人撞在一起，原地不动")
        for i, (nx, ny) in moves.items():
            heroes[i] = replace(heroes[i], x=nx, y=ny)

        # 点灯：站在未点亮的灯塔上，一回合点亮；动静会多引一只影仆
        extra_spawns = state.extra_spawns
        for i in lights:
            h = heroes[i]
            idx = next((k for k, b in enumerate(beacons)
                        if (b.x, b.y) == (h.x, h.y) and not b.lit), None)
            if idx is None:
                continue
            beacons[idx] = replace(beacons[idx], lit=True)
            lit_n = sum(1 for b in beacons if b.lit)
            extra_spawns += 1
            events.append(
                f"t{tick} · {i + 1} 号点亮灯塔 {beacons[idx].bid}（{lit_n}/{len(beacons)}），"
                "火光惊动了暗处"
            )

        # 攻击结算：两人同 tick 打同一只 = 合击，每击 2 伤
        kills = state.kills
        hit_by: dict[str, list[int]] = {}
        for i, mid_ in attacks.items():
            if heroes[i].alive:
                hit_by.setdefault(mid_, []).append(i)
        for mid_, seats in hit_by.items():
            idx = next((k for k, m in enumerate(monsters) if m.mid == mid_), None)
            if idx is None:
                continue
            combo = len(seats) == 2
            dmg = (COMBO_EACH if combo else SOLO_DMG) * len(seats)
            m = replace(monsters[idx], hp=monsters[idx].hp - dmg)
            who = "、".join(f"{s + 1} 号" for s in sorted(seats))
            if m.hp <= 0:
                monsters.pop(idx)
                kills += 1
                tag = "合击！" if combo else ""
                events.append(f"t{tick} · {tag}{who} 击碎 {mid_}（共 {dmg} 伤）")
            else:
                monsters[idx] = m
                tag = "合击！" if combo else ""
                events.append(f"t{tick} · {tag}{who} 打中 {mid_} {dmg} 伤（余 {m.hp}）")

        # ---- 影兽阶段：刷怪 → 逐只行动 ---------------------------------------
        scheduled = tick >= state.next_spawn and tick <= state.max_ticks
        next_spawn = state.next_spawn + SPAWN_EVERY if scheduled else state.next_spawn
        spawn_count = (1 if scheduled else 0) + extra_spawns
        extra_spawns = 0
        next_mid = state.next_mid
        spawn_idx = (tick - SPAWN_FIRST) // SPAWN_EVERY

        for j in range(spawn_count):
            if len(monsters) >= MAX_MONSTERS:
                break
            pos = self._spawn_pos(state, tick, j, heroes, monsters, beacons, rocks)
            if pos is None:
                break
            is_brute = j == 0 and scheduled and spawn_idx % 3 == 2
            kind = "brute" if is_brute else "shard"
            hp = BRUTE_HP if is_brute else SHARD_HP
            m = Monster(f"m{next_mid}", pos[0], pos[1], hp, kind)
            monsters.append(m)
            next_mid += 1
            events.append(f"t{tick} · 暗处涌出{'影卫' if is_brute else '影仆'} {m.mid}")

        for m in list(monsters):
            if m not in monsters:
                continue
            adj = [
                h.seat for h in heroes
                if h.alive and _manh(h.x, h.y, m.x, m.y) == 1
            ]
            if adj:
                target = min(adj, key=lambda s: (heroes[s].hp, s))
                other = 1 - target
                blocked = (
                    other in guards
                    and heroes[other].alive
                    and _manh(heroes[other].x, heroes[other].y,
                              heroes[target].x, heroes[target].y) == 1
                )
                victim = other if blocked else target
                vh = heroes[victim]
                new_hp = max(vh.hp - 1, 0)
                alive = new_hp > 0
                heroes[victim] = replace(vh, hp=new_hp, alive=alive)
                if blocked:
                    events.append(
                        f"t{tick} · {victim + 1} 号替 {target + 1} 号挡下 {m.mid} 的扑咬"
                        f"（余 {new_hp}）"
                    )
                else:
                    events.append(f"t{tick} · {m.mid} 咬中 {victim + 1} 号（余 {new_hp}）")
                if not alive:
                    events.append(f"t{tick} · ✖ {victim + 1} 号倒下了")
            else:
                step_xy = self._monster_step(m, heroes, monsters, rocks, size)
                if step_xy is not None:
                    monsters[monsters.index(m)] = replace(m, x=step_xy[0], y=step_xy[1])

        return DualTorchState(
            seed=state.seed, size=state.size, tick=tick, max_ticks=state.max_ticks,
            hero_hp=state.hero_hp, rocks=state.rocks, heroes=tuple(heroes),
            beacons=tuple(beacons), monsters=tuple(monsters), kills=kills,
            next_mid=next_mid, next_spawn=next_spawn, extra_spawns=extra_spawns,
            events=tuple(events),
        )

    # -- 4. 结算 ------------------------------------------------------------
    def result(self, state: DualTorchState) -> dict:
        lit = sum(1 for b in state.beacons if b.lit)
        alive_hp = sum(h.hp for h in state.heroes if h.alive)
        score = 100 * lit + 30 * state.kills + 10 * alive_hp
        outcome = self._outcome(state) or "draw"
        if outcome == "win":
            score += 15
        return {
            "scores": [score, score],  # 两座同分：全队一份成绩
            "outcome": outcome,        # 整队视角 win / loss
            "lit": lit,
            "kills": state.kills,
            "alive_hp": alive_hp,
        }

    # -- 5. 终局 ------------------------------------------------------------
    def is_terminal(self, state: DualTorchState) -> bool:
        if all(b.lit for b in state.beacons):
            return True
        if not any(h.alive for h in state.heroes):
            return True
        return state.tick >= state.max_ticks

    # -- 6. 指纹 ------------------------------------------------------------
    def hash(self, state: DualTorchState) -> str:
        payload = (
            state.seed, state.size, state.tick, state.max_ticks, state.hero_hp,
            tuple(sorted(state.rocks)),
            tuple((h.seat, h.x, h.y, h.hp, h.alive) for h in state.heroes),
            tuple((b.bid, b.x, b.y, b.lit) for b in state.beacons),
            tuple(sorted((m.mid, m.x, m.y, m.hp, m.kind) for m in state.monsters)),
            state.kills, state.next_mid, state.next_spawn, state.extra_spawns,
            state.events,
        )
        return hashlib.sha256(repr(payload).encode("utf-8")).hexdigest()

    # -- 内部工具 ------------------------------------------------------------
    def _outcome(self, state: DualTorchState) -> str:
        if all(b.lit for b in state.beacons):
            return "win"
        if not any(h.alive for h in state.heroes):
            return "loss"
        if state.tick >= state.max_ticks:
            return "loss"
        return ""

    def _legal_actions(self, state: DualTorchState, seat: int) -> list[str]:
        h = state.heroes[seat]
        if not h.alive:
            # 倒下后只剩 STAY：平台把 STAY 视作「不用问」，不会再空等这一座
            return ["STAY"]
        rocks = set(state.rocks)
        out: list[str] = []
        for d in ("N", "S", "E", "W"):
            dx, dy = DIRS[d]
            nx, ny = h.x + dx, h.y + dy
            if self._can_enter(state, nx, ny, state.heroes, state.monsters, rocks, mover=seat):
                out.append(f"MOVE:{d}")
        for m in state.monsters:
            if _manh(m.x, m.y, h.x, h.y) == 1:
                out.append(f"ATTACK:{m.mid}")
        b = self._beacon_at(state.beacons, h.x, h.y)
        if b is not None and not b.lit:
            out.append("LIGHT")
        out.append("GUARD")
        out.append("WAIT")
        return out

    def _can_enter(self, state, nx, ny, heroes, monsters, rocks, mover: int) -> bool:
        if not (0 <= nx < state.size and 0 <= ny < state.size):
            return False
        if (nx, ny) in rocks:
            return False
        if any(h.alive and h.seat != mover and (h.x, h.y) == (nx, ny) for h in heroes):
            return False
        if any((m.x, m.y) == (nx, ny) for m in monsters):
            return False
        return True

    @staticmethod
    def _beacon_at(beacons, x: int, y: int):
        return next((b for b in beacons if (b.x, b.y) == (x, y)), None)

    def _spawn_pos(self, state, tick, j, heroes, monsters, beacons, rocks):
        size = state.size
        mid = size // 2
        cands = [(x, 0) for x in range(size)]
        cands += [(0, y) for y in range(1, mid + 1)]
        cands += [(size - 1, y) for y in range(1, mid + 1)]
        rng = _rng(state.seed, tick, "spawn", j)
        rng.shuffle(cands)
        taken_hero = {(h.x, h.y) for h in heroes}
        taken_mon = {(m.x, m.y) for m in monsters}
        taken_beacon = {(b.x, b.y) for b in beacons}
        for c in cands:
            if c in rocks or c in taken_hero or c in taken_mon or c in taken_beacon:
                continue
            return c
        return None

    def _monster_step(self, m, heroes, monsters, rocks, size):
        living = [h for h in heroes if h.alive]
        if not living:
            return None
        goal = min(living, key=lambda h: (_manh(h.x, h.y, m.x, m.y), h.seat))
        cur = _manh(goal.x, goal.y, m.x, m.y)
        best = None
        for d in DIR_ORDER:
            dx, dy = DIRS[d]
            nx, ny = m.x + dx, m.y + dy
            if not (0 <= nx < size and 0 <= ny < size):
                continue
            if (nx, ny) in rocks:
                continue
            if any(o.x == nx and o.y == ny for o in monsters if o is not m):
                continue
            if any(h.alive and (h.x, h.y) == (nx, ny) for h in heroes):
                continue
            dist = _manh(goal.x, goal.y, nx, ny)
            if dist < cur and (best is None or dist < best[0]):
                best = (dist, (nx, ny))
        return best[1] if best else None