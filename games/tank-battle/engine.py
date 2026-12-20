"""坦克大战（tank-battle）内核：13×13 同步决策节拍的准实时坦克对轰。

设计取舍（对应「实时射击 = Realtime+Adversarial，写引擎 step」）：
- 一「拍」（beat）双方**同时**提交一条计划，1–2 个微动作（N/S/E/W 移动、F 开火、`.` 等待）。
  引擎把两人的计划**逐微步交错**结算——子弹每微步推进 1 格（每拍 2 格），结算移动、
  子弹对撞、命中、爆炸；这样既有「子弹会飞、能预判、能侧闪」的实时张力，
  又把 LLM 的决策频率压到每拍一次（整局 <= max_beats 拍）。
- 地图按 seed 180° 旋转对称生成：平原 / 砖（可破）/ 钢（不可破）/ 水（坦克不可过）/ 林（藏身、挡视线）。
- 战争迷雾：视野曼哈顿半径 vision，钢/砖阻断视线，林中不显形；看不到就是看不到，但保留
  **残影**（最后目击位置，随时间淡化）。地图本身公开——迷雾只藏敌方坦克。
- 每家 1 辆坦克（3 HP / 3 命，撞毁后 2 拍在基地重生）+ 1 座基地（鹰，6 HP，外围一圈砖）。
  拆敌基地即时胜；3 命耗尽判负；打满按「基地血 > 命数 > 击毁数」评分。
- 确定性：地图/出生点只吃 random.Random(seed)，战斗结算零随机；同 seed 同动作序列逐拍可复现。
- 纯标准库、无外部副作用；状态 frozen dataclass。契约：arena_engine.GameKernel 六方法。
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, fields, replace

# 方向：N 上 / E 右 / S 下 / W 左（字符方向同时是面向）
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
SEATN = {0: "红方", 1: "蓝方"}

# 地块字符
PLAIN, BRICK, STEEL, WATER, FOREST = ".", "B", "#", "~", "T"
SOLID_VISION = {BRICK, STEEL}  # 阻断视线
WALK_BLOCK = {BRICK, STEEL, WATER}  # 坦克不可进入（砖可被打穿后可进）

WAIT = "."       # 计划里的等待记号（单字符，避免与方向 W 混淆）
FIRE = "F"
MOVES = "NESW"


# --------------------------------------------------------------------------- 规则
@dataclass(frozen=True)
class Rules:
    """可调数值（同时进 state 与 hash，保证同 seed 可复现）。"""

    size: int = 13
    max_beats: int = 90
    micro_per_beat: int = 2       # 每拍最多微动作数（计划长度上限）
    tank_hp: int = 3
    tank_lives: int = 3
    vision: int = 4               # 曼哈顿视野半径
    fire_cd_beats: int = 1        # 开火后需等待的拍数（0 = 隔 1 拍可再发）
    bullet_step: int = 1          # 每微步子弹推进格数
    base_hp: int = 6
    respawn_beats: int = 2        # 阵亡到重生的拍数
    sudden_death_beat: int = 60   # 该拍起钢墙风化为砖，逼决战


# --------------------------------------------------------------------------- 实体
@dataclass(frozen=True)
class Bullet:
    bid: int
    seat: int
    x: int
    y: int
    dir: str


@dataclass(frozen=True)
class Tank:
    seat: int
    x: int
    y: int
    dir: str
    hp: int
    lives: int
    alive: bool
    respawn: int = 0          # 剩余重生等待拍数（>0 时不可动）
    next_fire_beat: int = 0   # 该拍及以后才可开火


@dataclass(frozen=True)
class Base:
    seat: int
    x: int
    y: int
    hp: int
    max_hp: int
    alive: bool


@dataclass(frozen=True)
class Ghost:
    x: int
    y: int
    dir: str
    beat: int


@dataclass(frozen=True)
class TState:
    tick: int
    rules: Rules
    grid: tuple[str, ...]
    tanks: tuple[Tank, ...]
    bases: tuple[Base, ...]
    bullets: tuple[Bullet, ...]
    ghosts: tuple[Ghost | None, ...]
    kills: tuple[int, ...]
    winner: int | None
    end_reason: str | None
    sudden_death: bool
    last_events: tuple[str, ...]
    next_bid: int


# --------------------------------------------------------------------------- 工具
def _rules_from(config: dict) -> Rules:
    names = {f.name for f in fields(Rules)}
    kw = {k: v for k, v in (config or {}).items() if k in names}
    return Rules(**kw)


def _base_spawn(size: int):
    bx = size // 2
    base0 = (bx, size - 2)
    base1 = (bx, 1)
    spawn0 = (bx, size - 3)
    spawn1 = (bx, 2)
    return base0, base1, spawn0, spawn1


def _los_clear(grid, x0, y0, x1, y1) -> bool:
    """Bresenham 视线：两点之间（不含端点）若有砖/钢则被阻断。"""
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    x, y = x0, y0
    while True:
        if (x, y) != (x0, y0) and (x, y) != (x1, y1):
            if grid[y][x] in SOLID_VISION:
                return False
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy
    return True


class TankBattle:
    """坦克大战内核（六方法 + 可选 spectate）。"""

    # -------------------------------------------------------------- 1) 开局
    def init(self, seed: int, config: dict, seats: int) -> TState:
        if seats != 2:
            raise ValueError(f"坦克大战仅支持 2 座，收到 seats={seats}")
        rules = _rules_from(config)
        if rules.size < 7 or rules.size % 2 == 0:
            raise ValueError(f"size 需为 >=7 的奇数，收到 {rules.size}")
        rng = random.Random(seed)
        grid = self._generate(rng, rules)
        base0, base1, spawn0, spawn1 = _base_spawn(rules.size)
        tanks = (
            Tank(0, spawn0[0], spawn0[1], "N", rules.tank_hp, rules.tank_lives, True),
            Tank(1, spawn1[0], spawn1[1], "S", rules.tank_hp, rules.tank_lives, True),
        )
        bases = (
            Base(0, base0[0], base0[1], rules.base_hp, rules.base_hp, True),
            Base(1, base1[0], base1[1], rules.base_hp, rules.base_hp, True),
        )
        return TState(
            tick=0, rules=rules, grid=tuple(grid), tanks=tanks, bases=bases,
            bullets=(), ghosts=(None, None), kills=(0, 0), winner=None,
            end_reason=None, sudden_death=False,
            last_events=("对局开始，红蓝坦克就位",), next_bid=0,
        )

    # -------------------------------------------------------------- 2) 观察
    def observe(self, state: TState, seat: int) -> dict:
        seat = 0 if seat == 0 else 1
        me = state.tanks[seat]
        foe = state.tanks[1 - seat]
        terminal = self._terminal(state)
        if terminal or not me.alive:
            legal = ["STAY"]
        else:
            legal = self._plan_actions(state, seat)
        seen = self._can_see(state, seat)
        ghost = state.ghosts[seat]
        visible = {
            "size": state.rules.size,
            "beat": state.tick,
            "max_beats": state.rules.max_beats,
            "sudden_death": state.sudden_death,
            "map": list(state.grid),
            "bases": [self._base_view(b) for b in state.bases],
            "you_tank": self._tank_view(me),
            "enemy_tank": self._tank_view(foe) if seen else None,
            "enemy_seen": seen,
            "enemy_ghost": self._ghost_view(ghost) if (not seen and ghost) else None,
            "bullets": [{"x": b.x, "y": b.y, "dir": b.dir, "seat": b.seat} for b in state.bullets],
            "last_events": list(state.last_events),
        }
        you = {
            "seat": seat,
            "tank": self._tank_view(me),
            "base": self._base_view(state.bases[seat]),
            "kills": state.kills[seat],
            "lives": me.lives,
        }
        return {"tick": state.tick, "you": you, "visible": visible, "legal_actions": legal}

    def spectate(self, state: TState) -> dict:
        """观众全局帧：无迷雾，双方坦克/基地/子弹全量。"""
        visible = {
            "spectator": True,
            "size": state.rules.size,
            "beat": state.tick,
            "max_beats": state.rules.max_beats,
            "sudden_death": state.sudden_death,
            "map": list(state.grid),
            "tanks": [self._tank_view(t) for t in state.tanks],
            "bases": [self._base_view(b) for b in state.bases],
            "bullets": [{"x": b.x, "y": b.y, "dir": b.dir, "seat": b.seat} for b in state.bullets],
            "kills": list(state.kills),
            "last_events": list(state.last_events),
        }
        return {"visible": visible}

    # -------------------------------------------------------------- 3) 推进
    def step(self, state: TState, actions: list[dict]) -> TState:
        if self._terminal(state):
            return state
        raw = []
        for seat in (0, 1):
            act = ""
            if isinstance(actions, list) and seat < len(actions) and isinstance(actions[seat], dict):
                a = actions[seat].get("action")
                if isinstance(a, str):
                    act = a
            raw.append(act)
        return self._resolve(state, raw)

    # -------------------------------------------------------------- 4) 结算
    def result(self, state: TState) -> dict:
        scores = [self._score(state, 0), self._score(state, 1)]
        if state.winner == -1:
            outcome = "draw"
        elif state.winner == 0:
            outcome = "win"
        elif state.winner == 1:
            outcome = "loss"
        else:  # 未终局（正常不应被调用）：按当前分临时比
            outcome = "win" if scores[0] > scores[1] else ("loss" if scores[1] > scores[0] else "draw")
        return {"scores": scores, "outcome": outcome, "winner": state.winner, "reason": state.end_reason}

    # -------------------------------------------------------------- 5) 终局
    def is_terminal(self, state: TState) -> bool:
        return self._terminal(state)

    # -------------------------------------------------------------- 6) 指纹
    def hash(self, state: TState) -> str:
        payload = (
            state.tick, state.rules, state.grid, state.tanks, state.bases,
            state.bullets, state.ghosts, state.kills, state.winner,
            state.end_reason, state.sudden_death, state.next_bid,
        )
        return hashlib.sha256(repr(payload).encode()).hexdigest()[:16]

    # ============================================================== 内部：视图
    @staticmethod
    def _tank_view(t: Tank) -> dict:
        return {"seat": t.seat, "x": t.x, "y": t.y, "dir": t.dir, "hp": t.hp,
                "lives": t.lives, "alive": t.alive, "respawn": t.respawn,
                "next_fire_beat": t.next_fire_beat}

    @staticmethod
    def _base_view(b: Base) -> dict:
        return {"seat": b.seat, "x": b.x, "y": b.y, "hp": b.hp,
                "max_hp": b.max_hp, "alive": b.alive}

    @staticmethod
    def _ghost_view(g: Ghost) -> dict:
        return {"x": g.x, "y": g.y, "dir": g.dir, "beat": g.beat}

    # ============================================================== 内部：合法计划
    def _plan_actions(self, state: TState, seat: int) -> list[str]:
        t = state.tanks[seat]
        tokens = [MOVES[0], MOVES[1], MOVES[2], MOVES[3], WAIT]  # N E S W .
        if state.tick >= t.next_fire_beat:
            tokens = [MOVES[0], MOVES[1], MOVES[2], MOVES[3], FIRE, WAIT]
        plans: list[str] = []
        for a in tokens:
            plans.append(a)
        for a in tokens:
            for b in tokens:
                plans.append(a + b)
        return plans

    # ============================================================== 内部：地图生成
    def _generate(self, rng: random.Random, rules: Rules) -> list[str]:
        n = rules.size
        base0, base1, spawn0, spawn1 = _base_spawn(n)
        bx = n // 2
        ring = set()
        for base in (base0, base1):
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    cx, cy = base[0] + dx, base[1] + dy
                    if 0 <= cx < n and 0 <= cy < n:
                        ring.add((cx, cy))
        fixed_plain = {base0, base1, spawn0, spawn1, (bx, n - 4), (bx, 3)}
        protected = ring | fixed_plain

        def mirror(x, y):
            return (n - 1 - x, n - 1 - y)

        grid: list[list[str]] = [[PLAIN] * n for _ in range(n)]
        for _ in range(80):
            grid = [[PLAIN] * n for _ in range(n)]
            assigned: set[tuple[int, int]] = set()
            for y in range(n):
                for x in range(n):
                    if (x, y) in assigned:
                        continue
                    mx, my = mirror(x, y)
                    if (x, y) in protected or (mx, my) in protected:
                        c = PLAIN
                    else:
                        r = rng.random()
                        if r < 0.05:
                            c = STEEL
                        elif r < 0.23:
                            c = BRICK
                        elif r < 0.28:
                            c = WATER
                        elif r < 0.40:
                            c = FOREST
                        else:
                            c = PLAIN
                    grid[y][x] = c
                    grid[my][mx] = c
                    assigned.add((x, y))
                    assigned.add((mx, my))
            # 基地外围一圈砖（留出出生口）
            for c in ring:
                if c in fixed_plain:
                    continue
                grid[c[1]][c[0]] = BRICK
            if self._connected(grid, spawn0, spawn1, n):
                return ["".join(row) for row in grid]
        # 兜底：拆掉钢/水，保证连通（砖仍可打穿）
        for y in range(n):
            for x in range(n):
                if grid[y][x] in (STEEL, WATER):
                    grid[y][x] = PLAIN
        for c in ring:
            if c not in fixed_plain:
                grid[c[1]][c[0]] = BRICK
        return ["".join(row) for row in grid]

    @staticmethod
    def _connected(grid, s, t, n) -> bool:
        # 基地格本身不可站，但连通只需到彼此出生口；出生口已在外围
        seen = {s}
        stack = [s]
        while stack:
            x, y = stack.pop()
            if (x, y) == t:
                return True
            for dx, dy in DIRS.values():
                nx, ny = x + dx, y + dy
                if not (0 <= nx < n and 0 <= ny < n):
                    continue
                if (nx, ny) in seen:
                    continue
                if grid[ny][nx] in WALK_BLOCK:
                    continue
                seen.add((nx, ny))
                stack.append((nx, ny))
        return t in seen

    # ============================================================== 内部：结算一拍
    def _resolve(self, state: TState, raw_plans: list[str]) -> TState:
        rules = state.rules
        n = rules.size
        grid: list[list[str]] = [list(row) for row in state.grid]
        tanks: list[Tank] = [replace(t) for t in state.tanks]
        bases: list[Base] = [replace(b) for b in state.bases]
        bullets: list[Bullet] = list(state.bullets)
        kills: list[int] = list(state.kills)
        beat = state.tick
        next_bid = state.next_bid
        events: list[str] = []
        plans = [self._parse_plan(raw_plans[i], rules.micro_per_beat) for i in (0, 1)]
        base_cells = {(b.x, b.y) for b in bases}

        for s in range(rules.micro_per_beat):
            proposed: dict[int, tuple[int, int]] = {}
            for i in (0, 1):
                t = tanks[i]
                if not t.alive:
                    continue
                mv = plans[i][s]
                if mv in MOVES:
                    tanks[i] = replace(t, dir=mv)
                    dx, dy = DIRS[mv]
                    tx, ty = t.x + dx, t.y + dy
                    if self._walkable(grid, base_cells, tx, ty, n):
                        proposed[i] = (tx, ty)
                elif mv == FIRE:
                    if beat >= t.next_fire_beat:
                        bullets.append(Bullet(next_bid, i, t.x, t.y, t.dir))
                        next_bid += 1
                        tanks[i] = replace(t, next_fire_beat=beat + 1 + rules.fire_cd_beats)
                        events.append(f"{SEATN[i]} 开火")
            self._resolve_moves(tanks, proposed)
            bullets, grid, bases, tanks, kills = self._move_bullets(
                bullets, grid, bases, tanks, kills, events, rules
            )

        new_beat = beat + 1

        # 重生计时
        spawns = {0: _base_spawn(n)[2], 1: _base_spawn(n)[3]}
        for i in (0, 1):
            t = tanks[i]
            if not t.alive and t.lives > 0:
                r = t.respawn - 1
                sx, sy = spawns[i]
                occupied = any(tanks[j].alive and tanks[j].x == sx and tanks[j].y == sy for j in (0, 1) if j != i)
                if r <= 0 and not occupied:
                    tanks[i] = replace(t, alive=True, hp=rules.tank_hp, x=sx, y=sy,
                                       dir=("N" if i == 0 else "S"), respawn=0, next_fire_beat=0)
                    events.append(f"{SEATN[i]} 坦克重生")
                else:
                    tanks[i] = replace(t, respawn=max(r, 0))

        # Sudden Death：钢墙风化
        sudden = state.sudden_death
        if not sudden and new_beat >= rules.sudden_death_beat:
            for y in range(n):
                for x in range(n):
                    if grid[y][x] == STEEL:
                        grid[y][x] = BRICK
            sudden = True
            events.append("Sudden Death：钢墙风化为砖，逼决战")

        # 更新残影（能看见才刷新）
        ghosts = list(state.ghosts)
        for i in (0, 1):
            if self._can_see_parts(i, tanks, bases, grid, rules):
                e = tanks[1 - i]
                ghosts[i] = Ghost(e.x, e.y, e.dir, new_beat)

        winner, reason = self._decide(tanks, bases, new_beat, rules, kills)

        return TState(
            tick=new_beat, rules=rules, grid=tuple("".join(r) for r in grid),
            tanks=tuple(tanks), bases=tuple(bases), bullets=tuple(bullets),
            ghosts=tuple(ghosts), kills=tuple(kills), winner=winner,
            end_reason=reason, sudden_death=sudden,
            last_events=tuple(events), next_bid=next_bid,
        )

    @staticmethod
    def _parse_plan(raw: str, micro: int) -> list[str]:
        if not isinstance(raw, str) or raw.strip() == "" or raw.strip().upper() == "STAY":
            return ["WAIT"] * micro
        res: list[str] = []
        for ch in raw.strip():
            u = ch.upper()
            if u in MOVES:
                res.append(u)
            elif u == FIRE:
                res.append(FIRE)
            else:
                res.append("WAIT")  # '.' 或任何未识别记号 → 等待
        res = res[:micro]
        while len(res) < micro:
            res.append("WAIT")
        return res

    @staticmethod
    def _walkable(grid, base_cells, x, y, n) -> bool:
        if not (0 <= x < n and 0 <= y < n):
            return False
        if (x, y) in base_cells:
            return False
        return grid[y][x] not in WALK_BLOCK

    @staticmethod
    def _resolve_moves(tanks: list[Tank], proposed: dict[int, tuple[int, int]]) -> None:
        cur = [(t.x, t.y) for t in tanks]
        alive = [t.alive for t in tanks]
        movers = [i for i in proposed if alive[i]]
        moved: dict[int, tuple[int, int]] = {}
        if 0 in movers and 1 in movers:
            p0, p1 = proposed[0], proposed[1]
            if p0 == p1:
                pass  # 抢同一格：都不动
            elif p0 == cur[1] and p1 == cur[0]:
                pass  # 对穿：都不动
            else:
                moved[0], moved[1] = p0, p1
        elif len(movers) == 1:
            i = movers[0]
            j = 1 - i
            p = proposed[i]
            if alive[j] and p == cur[j]:
                pass  # 目标被对方占着
            else:
                moved[i] = p
        for i, p in moved.items():
            tanks[i] = replace(tanks[i], x=p[0], y=p[1])

    def _move_bullets(self, bullets, grid, bases, tanks, kills, events, rules):
        n = rules.size
        oldpos = {b.bid: (b.x, b.y) for b in bullets}
        moved: list[Bullet] = []
        for b in bullets:
            dx, dy = DIRS[b.dir]
            nx, ny = b.x + dx * rules.bullet_step, b.y + dy * rules.bullet_step
            if not (0 <= nx < n and 0 <= ny < n):
                continue
            ch = grid[ny][nx]
            if ch == STEEL:
                events.append(f"钢墙弹开子弹 @({nx},{ny})")
                continue
            if ch == BRICK:
                grid[ny][nx] = PLAIN
                events.append(f"砖墙被击碎 @({nx},{ny})")
                continue
            hitbase = next((k for k, ba in enumerate(bases) if ba.alive and ba.x == nx and ba.y == ny), None)
            if hitbase is not None:
                ba = bases[hitbase]
                newhp = ba.hp - 1
                bases[hitbase] = replace(ba, hp=max(0, newhp), alive=newhp > 0)
                events.append(f"{SEATN[hitbase]} 基地受损（{max(0, newhp)}/{ba.max_hp}）")
                continue
            hittank = next((i for i, t in enumerate(tanks)
                            if t.alive and t.x == nx and t.y == ny and i != b.seat), None)
            if hittank is not None:
                t = tanks[hittank]
                newhp = t.hp - 1
                if newhp <= 0:
                    lives = t.lives - 1
                    tanks[hittank] = replace(t, hp=0, alive=False, lives=lives,
                                             respawn=(rules.respawn_beats if lives > 0 else 0))
                    kills[b.seat] += 1
                    events.append(f"{SEATN[b.seat]} 击毁 {SEATN[hittank]} 坦克（{SEATN[hittank]} 剩 {max(0, lives)} 命）")
                else:
                    tanks[hittank] = replace(t, hp=newhp)
                    events.append(f"{SEATN[hittank]} 中弹（{newhp} HP）")
                continue
            moved.append(replace(b, x=nx, y=ny))

        # 子弹对撞：同格 / 对穿 → 双双抵消
        drop: set[int] = set()
        cellmap: dict[tuple[int, int], list[int]] = {}
        for idx, b in enumerate(moved):
            cellmap.setdefault((b.x, b.y), []).append(idx)
        for _, idxs in cellmap.items():
            if len(idxs) >= 2:
                for k in idxs:
                    drop.add(moved[k].bid)
        for a_i in range(len(moved)):
            a = moved[a_i]
            for b_i in range(a_i + 1, len(moved)):
                c = moved[b_i]
                if oldpos.get(a.bid) == (c.x, c.y) and oldpos.get(c.bid) == (a.x, a.y):
                    drop.add(a.bid)
                    drop.add(c.bid)
        if drop:
            events.append("子弹对撞抵消")
        final = [b for b in moved if b.bid not in drop]
        return final, grid, bases, tanks, kills

    # ============================================================== 内部：迷雾
    def _can_see(self, state: TState, seat: int) -> bool:
        grid = [list(r) for r in state.grid]
        return self._can_see_parts(seat, state.tanks, state.bases, grid, state.rules)

    @staticmethod
    def _can_see_parts(seat, tanks, bases, grid, rules) -> bool:
        foe = tanks[1 - seat]
        if not foe.alive:
            return False
        me = tanks[seat]
        ox, oy = (me.x, me.y) if me.alive else (bases[seat].x, bases[seat].y)
        dist = abs(ox - foe.x) + abs(oy - foe.y)
        if dist > rules.vision:
            return False
        if grid[foe.y][foe.x] == FOREST and dist > 1:
            return False
        return _los_clear(grid, ox, oy, foe.x, foe.y)

    # ============================================================== 内部：结算判定
    def _terminal(self, state: TState) -> bool:
        return state.winner is not None

    def _decide(self, tanks, bases, new_beat, rules, kills) -> tuple[int | None, str | None]:
        losers: set[int] = set()
        base_loss: set[int] = set()
        for k, ba in enumerate(bases):
            if not ba.alive:
                losers.add(k)
                base_loss.add(k)
        for i, t in enumerate(tanks):
            if t.lives <= 0:
                losers.add(i)
        if losers:
            if len(losers) >= 2:
                return -1, "mutual"
            l = next(iter(losers))
            return 1 - l, ("base" if l in base_loss else "lives")
        if new_beat >= rules.max_beats:
            s0 = self._score_parts(0, tanks, bases, kills)
            s1 = self._score_parts(1, tanks, bases, kills)
            if s0 > s1:
                return 0, "beats"
            if s1 > s0:
                return 1, "beats"
            return -1, "beats"
        return None, None

    def _score(self, state: TState, seat: int) -> int:
        return self._score_parts(seat, state.tanks, state.bases, state.kills)

    @staticmethod
    def _score_parts(seat, tanks, bases, kills) -> int:
        own_hp = bases[seat].hp if bases[seat].alive else 0
        lives = max(0, tanks[seat].lives)
        return own_hp * 10000 + lives * 100 + kills[seat]
