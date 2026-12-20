"""坦克大战内置基线 bot：signature handler(obs: dict, rng=None) -> {"action": str}。

obs 来自引擎 observe：
  {tick, you:{seat, tank:{x,y,dir,hp,lives,...}, base:{x,y,hp,...}, kills, lives},
   visible:{size, beat, map[13 行字符], bases[], you_tank, enemy_tank|null,
            enemy_seen, enemy_ghost|null, bullets[], last_events[]},
   legal_actions}

两个档位：
  tb_easy   随机挑一条合法计划（验证接入与补位）。
  tb_medium 老兵：能瞄敌方坦克/基地，走位绕墙、对齐就开火，看不见就朝残影/敌基地推进。
"""
from __future__ import annotations

import random

WALL = {"B", "#", "~"}  # 坦克不可进入
DIRS = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}


def _pick(legal: list[str], rng) -> str:
    if not legal:
        return ".."
    choice = rng.choice if rng is not None else random.choice
    return choice(legal)


def tb_easy(obs: dict, rng=None) -> dict:
    """随机合法计划：验证接入不崩。rng 由 runner 按 seed 注入，保证可复现。"""
    return {"action": _pick(obs.get("legal_actions") or [".."], rng)}


def _passable(grid, bases, x, y) -> bool:
    n = len(grid)
    if not (0 <= x < n and 0 <= y < n):
        return False
    if any(b["x"] == x and b["y"] == y for b in bases):
        return False
    return grid[y][x] not in WALL


def _clear_line(grid, ax, ay, bx, by) -> bool:
    """粗略判断同行/同列之间（不含两点）有无墙。"""
    if ax == bx:
        step = 1 if by > ay else -1
        for y in range(ay + step, by, step):
            if grid[y][ax] in WALL:
                return False
        return True
    if ay == by:
        step = 1 if bx > ax else -1
        for x in range(ax + step, bx, step):
            if grid[ay][x] in WALL:
                return False
        return True
    return False


def _dir_to(ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return None
    if abs(dx) >= abs(dy):
        return "E" if dx > 0 else "W"
    return "S" if dy > 0 else "N"


def tb_medium(obs: dict, rng=None) -> dict:
    """老兵：偏向瞄敌坦克/敌基地，走位绕墙，稳但不神。"""
    legal = obs.get("legal_actions") or [".."]
    legal_set = set(legal)
    you = obs.get("you") or {}
    me = you.get("tank") or {}
    vis = obs.get("visible") or {}
    grid = vis.get("map") or []
    bases = vis.get("bases") or []
    if not me or not grid or not legal_set:
        return {"action": _pick(legal, rng)}

    mx, my, mdir = me.get("x", 0), me.get("y", 0), me.get("dir", "N")
    foe = vis.get("enemy_tank")
    ghost = vis.get("enemy_ghost")
    my_seat = you.get("seat", 0)
    enemy_base = next((b for b in bases if b.get("seat") != my_seat), None)
    fire_ready = "F" in legal_set

    def shoot_or_move(d):
        """优先『移动并朝该向开火』，否则单纯移动。"""
        if d is None:
            return None
        if fire_ready and (d + "F") in legal_set:
            return d + "F"
        if fire_ready and mdir == d and "F" in legal_set:
            return "F"
        if (d + d) in legal_set:
            return d + d
        if d in legal_set:
            return d
        return None

    # 1) 看得见敌坦克：对齐且通视 → 直接压制
    if foe:
        fx, fy = foe["x"], foe["y"]
        aligned = fx == mx or fy == my
        if aligned and _clear_line(grid, mx, my, fx, fy):
            d = _dir_to(mx, my, fx, fy)
            if fire_ready and mdir == d and "F" in legal_set:
                return {"action": "F"}
            if fire_ready and d and (d + "F") in legal_set:
                return {"action": d + "F"}
        # 不在轴线上：朝它靠拢，边走边打
        plan = shoot_or_move(_dir_to(mx, my, fx, fy))
        if plan:
            return {"action": plan}

    # 2) 朝敌方基地施压：对齐且通视就点基地
    if enemy_base:
        bx, by = enemy_base["x"], enemy_base["y"]
        aligned = bx == mx or by == my
        if aligned and _clear_line(grid, mx, my, bx, by):
            d = _dir_to(mx, my, bx, by)
            if fire_ready and mdir == d and "F" in legal_set:
                return {"action": "F"}
            if fire_ready and d and (d + "F") in legal_set:
                return {"action": d + "F"}
        target = enemy_base
    elif ghost:
        target = ghost
    else:
        target = None

    # 3) 朝目标推进；砖墙挡路就开火打穿，钢/水则绕行
    if target:
        tx, ty = target["x"], target["y"]
        d = _dir_to(mx, my, tx, ty)
        if d is not None:
            dx, dy = DIRS[d]
            nx, ny = mx + dx, my + dy
            if _passable(grid, bases, nx, ny):
                plan = shoot_or_move(d)
                if plan:
                    return {"action": plan}
            elif 0 <= ny < len(grid) and grid[ny][nx] == "B":
                # 砖墙：打穿（开火即可，移动被挡也没关系，面向已转好）
                if fire_ready and (d + "F") in legal_set:
                    return {"action": d + "F"}
                if fire_ready and mdir == d and "F" in legal_set:
                    return {"action": "F"}
        # 首选方向被墙/水挡：按接近方向试其它方向
        order = sorted(("N", "E", "S", "W"), key=lambda dd: abs(mx + DIRS[dd][0] - tx) + abs(my + DIRS[dd][1] - ty))
        for dd in order:
            dx, dy = DIRS[dd]
            if _passable(grid, bases, mx + dx, my + dy):
                plan = shoot_or_move(dd)
                if plan:
                    return {"action": plan}
            elif fire_ready and 0 <= my + dy < len(grid) and grid[my + dy][mx + dx] == "B" and (dd + "F") in legal_set:
                return {"action": dd + "F"}

    # 4) 兜底：随便挑一条合法计划（避免卡死）
    return {"action": _pick(legal, rng)}
