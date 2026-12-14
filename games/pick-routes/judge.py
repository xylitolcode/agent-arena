"""pick-routes 判题（可信包内代码，只跑在 control-plane 进程，不进评测沙箱）。

这题没有唯一答案：任何**合法**路线都算对，能不能过看总行走距离是否压到阈值以内。
所以 `expected` 存的不是答案文本，而是判题载荷 `{"gen": ..., "limit": ...}`：

  1. 用 generator 按 gen 确定性重建同一份输入（判题侧带缓存）；
  2. 解析提交的路线，做四项硬校验：拣货员行数、行号覆盖、容量、订单完整性；
  3. 用 BFS 通行距离算总行走距离，`<= limit` 即通过。

harness 契约（平台侧固定）：
  load_tests(tests_dir) -> [{name, input, expected}]
  is_correct(actual, expected) -> bool
"""
from __future__ import annotations

import json
import sys
from collections import deque
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import generator  # noqa: E402

_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
BIG = 10 ** 9

_CACHE: dict[str, dict] = {}


# ---------------------------------------------------------------- 实例

def _parse(data: str):
    rows_txt = data.strip().splitlines()
    head = rows_txt[0].split()
    if len(head) != 5 or head[0] != "WAREHOUSE":
        raise ValueError("bad header")
    rows, cols, pickers, cap = (int(x) for x in head[1:])
    grid = [rows_txt[1 + i].strip() for i in range(rows)]
    depot_txt = rows_txt[1 + rows].split()
    depot = (int(depot_txt[1]), int(depot_txt[2]))
    n_lines = int(rows_txt[2 + rows].split()[1])
    lines = []
    for i in range(n_lines):
        oid, r, c, q = (int(x) for x in rows_txt[3 + rows + i].split())
        lines.append((oid, r, c, q))
    return rows, cols, pickers, cap, grid, depot, lines


def _dist_matrix(grid, depot, coords):
    rows, cols = len(grid), len(grid[0])
    idx = {}
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] == ".":
                idx[(r, c)] = len(idx)
    n = len(idx)
    adj = [[] for _ in range(n)]
    for (r, c), i in idx.items():
        for dr, dc in _DIRS:
            j = idx.get((r + dr, c + dc))
            if j is not None:
                adj[i].append(j)

    nodes = [depot] + list(coords)
    if any(p not in idx for p in nodes):
        raise ValueError("打包区或取货位不在通道上")
    src = [idx[p] for p in nodes]
    k = len(nodes)
    D = [[0] * k for _ in range(k)]
    for a, s in enumerate(src):
        dist = [-1] * n
        dist[s] = 0
        q = deque((s,))
        while q:
            u = q.popleft()
            du = dist[u] + 1
            for v in adj[u]:
                if dist[v] < 0:
                    dist[v] = du
                    q.append(v)
        row = D[a]
        for b, t in enumerate(src):
            if b != a:
                dv = dist[t]
                row[b] = dv if dv >= 0 else BIG
    return D


def _build(gen: dict) -> dict:
    text = generator.build_case(gen)
    rows, cols, pickers, cap, grid, depot, lines = _parse(text)
    coords = sorted({(r, c) for _, r, c, _ in lines})
    index = {p: i + 1 for i, p in enumerate(coords)}
    return {
        "pickers": pickers,
        "cap": cap,
        "n_lines": len(lines),
        "oid": [x[0] for x in lines],
        "qty": [x[3] for x in lines],
        "pos": [index[(x[1], x[2])] for x in lines],
        "D": _dist_matrix(grid, depot, coords),
        "text": text,
    }


def _instance(gen: dict) -> dict:
    key = json.dumps(gen, sort_keys=True, ensure_ascii=False)
    inst = _CACHE.get(key)
    if inst is None:
        inst = _build(gen)
        _CACHE[key] = inst
    return inst


# ---------------------------------------------------------------- 校验与计分

def _route_cost(seq, D):
    if not seq:
        return 0
    t = D[0][seq[0]]
    p = seq[0]
    for x in seq[1:]:
        t += D[p][x]
        p = x
    return t + D[p][0]


def evaluate(answer: object, inst: dict) -> int | None:
    """合法则返回总行走距离，不合法返回 None。"""
    text = str(answer).replace("\r\n", "\n")
    routes = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if len(routes) != inst["pickers"]:
        return None

    n = inst["n_lines"]
    seen = bytearray(n)
    plan: list[list[int]] = []
    for ln in routes:
        toks = ln.split()
        if toks == ["-"]:
            plan.append([])
            continue
        idxs: list[int] = []
        for t in toks:
            if not (t.isascii() and t.isdigit()):
                return None
            i = int(t)
            if i >= n or seen[i]:
                return None
            seen[i] = 1
            idxs.append(i)
        if not idxs:
            return None
        plan.append(idxs)
    if sum(seen) != n:
        return None

    owner: dict[int, int] = {}
    for p, idxs in enumerate(plan):
        load = 0
        for i in idxs:
            load += inst["qty"][i]
            oid = inst["oid"][i]
            prev = owner.get(oid)
            if prev is None:
                owner[oid] = p
            elif prev != p:
                return None  # 订单被拆给多个拣货员
        if load > inst["cap"]:
            return None

    D = inst["D"]
    total = 0
    for idxs in plan:
        seq: list[int] = []
        last = -1
        for i in idxs:
            pos = inst["pos"][i]
            if pos != last:
                seq.append(pos)
                last = pos
        total += _route_cost(seq, D)
    return total


# ---------------------------------------------------------------- harness 入口

def load_tests(tests_dir: str) -> list[dict]:
    root = Path(tests_dir)
    cases: list[dict] = []
    for p in sorted(root.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        if "gen" not in data or "limit" not in data:
            raise RuntimeError(f"用例缺 gen/limit: {p.name}")
        inst = _instance(data["gen"])
        cases.append({
            "name": data.get("name") or p.stem,
            "input": inst["text"],
            "expected": json.dumps({"gen": data["gen"], "limit": int(data["limit"])},
                                   ensure_ascii=False),
        })
    if not cases:
        raise RuntimeError("empty hidden test set")
    return cases


def is_correct(actual: object, expected: str) -> bool:
    try:
        spec = json.loads(expected)
        limit = int(spec["limit"])
        inst = _instance(spec["gen"])
    except Exception:  # noqa: BLE001
        return False
    got = evaluate(actual, inst)
    return got is not None and got <= limit
