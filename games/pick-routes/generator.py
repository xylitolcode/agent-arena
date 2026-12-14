"""pick-routes 实例生成器（确定性、纯标准库）。

同一 `gen` 参数在任何机器上产出逐字节相同的输入文本，所以 `tests/*.json` 只存
`{name, gen, limit}`，仓库里不塞明文地图。判题侧 import 本模块重建输入，
出题侧用它算期望与标定阈值（见 build_cases.py）。

布局约定（生成的仓库长这样）：

    ......................   第 0 行：外围通道
    ......................   奇数行：横向通道
    #####.#####.#####.....   偶数行：货架带，只在竖向通道处留口
    ......................   奇数行：横向通道
    #####.#####.#####.....
    ......................   末行：外围通道 / 打包区所在行

取货位是「贴着货架的通道格」，所以取货员永远站在通道上，货架格本身不可走。
"""
from __future__ import annotations

import random

_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def layout(rows: int, cols: int, cross_every: int = 6) -> list[list[str]]:
    """确定性的货架带布局：外围通道 + 横向通道 + 等距竖向通道。"""
    if rows < 4 or cols < 4:
        raise ValueError("仓库至少 4×4")
    grid = [["#"] * cols for _ in range(rows)]
    for c in range(cols):
        grid[0][c] = "."
        grid[rows - 1][c] = "."
    for r in range(rows):
        grid[r][0] = "."
        grid[r][cols - 1] = "."
    cross = [c for c in range(1, cols - 1) if (c - 2) % max(1, cross_every) == 0]
    for r in range(1, rows - 1):
        if r % 2 == 1:
            for c in range(1, cols - 1):
                grid[r][c] = "."
        else:
            for c in cross:
                grid[r][c] = "."
    return grid


def stands_of(grid: list[list[str]]) -> list[tuple[int, int]]:
    """所有取货位：紧贴货架格的通道格，按 (r, c) 排序，保证可复现。"""
    rows, cols = len(grid), len(grid[0])
    out: list[tuple[int, int]] = []
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] != ".":
                continue
            for dr, dc in _DIRS:
                rr, cc = r + dr, c + dc
                if 0 <= rr < rows and 0 <= cc < cols and grid[rr][cc] == "#":
                    out.append((r, c))
                    break
    return out


def build_case(gen: dict) -> str:
    """按参数重建一份输入文本。"""
    rng = random.Random(int(gen["seed"]))
    rows = int(gen["rows"])
    cols = int(gen["cols"])
    pickers = int(gen["pickers"])
    n_lines = int(gen["lines"])
    n_orders = int(gen["orders"])
    qmin, qmax = (gen.get("qty") or [1, 3])[:2]
    qmin, qmax = int(qmin), int(qmax)

    if n_orders < 1 or n_lines < n_orders or n_lines > 3 * n_orders:
        raise ValueError("需要 orders <= lines <= 3*orders")
    if pickers < 1:
        raise ValueError("pickers 至少 1")

    grid = layout(rows, cols, int(gen.get("cross_every", 6)))
    spots = stands_of(grid)
    if len(spots) < 2:
        raise ValueError("仓库里没有可用取货位")

    depot = tuple(gen.get("depot") or (rows - 1, 0))
    if not (0 <= depot[0] < rows and 0 <= depot[1] < cols) or grid[depot[0]][depot[1]] != ".":
        raise ValueError(f"打包区 {depot} 不在通道上")

    # 每个订单 1..3 行，先摊平再切
    sizes = [1] * n_orders
    for _ in range(n_lines - n_orders):
        while True:
            i = rng.randrange(n_orders)
            if sizes[i] < 3:
                sizes[i] += 1
                break

    hot = gen.get("hot_box")
    hot_p = float(gen.get("hot_p", 0.7))
    distinct = bool(gen.get("distinct"))
    deck: list[tuple[int, int]] = []

    def _pick() -> tuple[int, int]:
        nonlocal deck
        if hot and rng.random() < hot_p:
            r0, c0, r1, c1 = hot
            pool = [p for p in spots if r0 <= p[0] <= r1 and c0 <= p[1] <= c1]
            if pool:
                return pool[rng.randrange(len(pool))]
        if distinct:
            if not deck:
                deck = list(spots)
                rng.shuffle(deck)
            return deck.pop()
        return spots[rng.randrange(len(spots))]

    if distinct and n_lines > len(spots):
        raise ValueError("distinct 模式下取货位不够")

    lines: list[tuple[int, int, int, int]] = []
    for oid, k in enumerate(sizes):
        for _ in range(k):
            r, c = _pick()
            lines.append((oid, r, c, rng.randint(qmin, qmax)))
    rng.shuffle(lines)

    total = sum(x[3] for x in lines)
    if "capacity" in gen:
        cap = int(gen["capacity"])
    else:
        slack = float(gen.get("capacity_slack", 1.35))
        cap = max(1, -(-int(total * slack) // pickers))
    if cap * pickers < total:
        raise ValueError("容量装不下全部货")

    head = f"WAREHOUSE {rows} {cols} {pickers} {cap}\n"
    grid_txt = "\n".join("".join(row) for row in grid)
    body = "\n".join(f"{o} {r} {c} {q}" for o, r, c, q in lines)
    return f"{head}{grid_txt}\nDEPOT {depot[0]} {depot[1]}\nLINES {len(lines)}\n{body}\n"
