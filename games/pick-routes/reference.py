"""pick-routes 参考解（单文件、纯标准库，可直接当提交制品）。

算法梯度（也是给挑战者的路线图）：
  1. 网格 BFS 预计算「取货位 × 取货位」距离矩阵（只算出现过的点 + 打包区）；
  2. 按订单质心绕打包区的角度做 sweep 分单，best-fit 装容量，保证订单不被拆；
  3. 每条路线最近邻起手 → 2-opt → or-opt（1~3 格片段移位）；
  4. 订单在拣货员之间 relocate / swap，估算增益为正才动，动完再局部优化；
  5. 固定次数扰动重启（角度偏移 / 远点优先 / 定种随机），取总距离最好的一版。

不读墙钟、随机只用固定种子，同输入必得同输出；所以 build_cases 用它标定的阈值
在任何机器上都成立。
"""
from __future__ import annotations

import math
import random
from collections import deque

_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
BIG = 10 ** 9
EPS = 1e-9


# ---------------------------------------------------------------- 解析与距离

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
    """BFS 出 depot + 每个取货位到彼此的最短通道距离；D[0] 是打包区。"""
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


# ---------------------------------------------------------------- 单路线优化

def _cost(seq, D):
    if not seq:
        return 0
    t = D[0][seq[0]]
    p = seq[0]
    for x in seq[1:]:
        t += D[p][x]
        p = x
    return t + D[p][0]


def _nearest(nodes, D):
    remain = set(nodes)
    seq = []
    cur = 0
    while remain:
        nxt = min(remain, key=lambda x: (D[cur][x], x))
        seq.append(nxt)
        remain.discard(nxt)
        cur = nxt
    return seq


def _two_opt(seq, D, max_pass=40):
    if len(seq) < 3:
        return seq
    tour = [0] + seq + [0]
    L = len(tour)
    for _ in range(max_pass):
        improved = False
        for i in range(L - 2):
            a, b = tour[i], tour[i + 1]
            for j in range(i + 2, L - 1):
                c, d = tour[j], tour[j + 1]
                if a == c or b == d:
                    continue
                if D[a][c] + D[b][d] < D[a][b] + D[c][d]:
                    tour[i + 1:j + 1] = tour[i + 1:j + 1][::-1]
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break
    return tour[1:-1]


def _or_opt(seq, D, max_pass=16):
    for _ in range(max_pass):
        n = len(seq)
        if n < 4:
            break
        moved = False
        for seg in (1, 2, 3):
            if n <= seg + 2:
                break
            for i in range(n - seg + 1):
                block = seq[i:i + seg]
                prev = seq[i - 1] if i > 0 else 0
                nxt = seq[i + seg] if i + seg < n else 0
                gain = D[prev][block[0]] + D[block[-1]][nxt] - D[prev][nxt]
                if gain <= 0:
                    continue
                rest = seq[:i] + seq[i + seg:]
                m = len(rest)
                best_j, best_ins = -1, gain
                for j in range(m + 1):
                    if j == i:
                        continue
                    x = rest[j - 1] if j > 0 else 0
                    y = rest[j] if j < m else 0
                    ins = D[x][block[0]] + D[block[-1]][y] - D[x][y]
                    if ins < best_ins:
                        best_ins, best_j = ins, j
                if best_j >= 0:
                    seq = rest[:best_j] + block + rest[best_j:]
                    moved = True
                    break
            if moved:
                break
        if not moved:
            break
    return seq


def _improve(seq, D):
    if len(seq) < 4:
        if len(seq) == 3:
            return _two_opt(seq, D)
        return seq
    best = _cost(seq, D)
    for _ in range(6):
        seq = _two_opt(seq, D)
        seq = _or_opt(seq, D)
        cur = _cost(seq, D)
        if cur >= best - EPS:
            break
        best = cur
    return seq


def _insert_best(seq, p, D):
    """把 p 插到代价最小处，返回 (新序列, 插入代价)。已在序列里则代价 0。"""
    n = len(seq)
    for x in seq:
        if x == p:
            return seq, 0
    best_i, best = n, BIG
    for i in range(n + 1):
        a = 0 if i == 0 else seq[i - 1]
        b = 0 if i == n else seq[i]
        d = D[a][p] + D[p][b] - D[a][b]
        if d < best:
            best, best_i = d, i
    return seq[:best_i] + [p] + seq[best_i:], best


# ---------------------------------------------------------------- 分单与局部搜索

class _Solution:
    def __init__(self, D, orders, oids, pickers, cap):
        self.D = D
        self.orders = orders
        self.oids = oids
        self.pickers = pickers
        self.cap = cap
        self.bins: list[list[int]] = [[] for _ in range(pickers)]
        self.routes: list[list[int]] = [[] for _ in range(pickers)]
        self.loads: list[int] = [0] * pickers
        self.costs: list[int] = [0] * pickers

    # -- 基础操作 ---------------------------------------------------------
    def _cover(self, bins):
        out = set()
        for o in bins:
            out |= self.orders[o]["pos"]
        return out

    def _build(self, bins):
        cover = self._cover(bins)
        if not cover:
            return []
        return _improve(_nearest(cover, self.D), self.D)

    def reset(self, bins):
        self.bins = [list(b) for b in bins]
        self.routes = []
        self.loads = []
        for b in self.bins:
            self.routes.append(self._build(b))
            self.loads.append(sum(self.orders[o]["qty"] for o in b))
        self.costs = [_cost(r, self.D) for r in self.routes]

    def total(self):
        return sum(self.costs)

    # -- 订单搬家 ---------------------------------------------------------
    def _route_without(self, a, drop):
        keep = []
        for o in self.bins[a]:
            if o not in drop:
                keep.append(o)
        cover = self._cover(keep)
        return [p for p in self.routes[a] if p in cover]

    def _route_with(self, b, add):
        cover = self._cover(self.bins[b] + list(add))
        seq = [p for p in self.routes[b] if p in cover]
        there = set(seq)
        for p in sorted(cover):
            if p not in there:
                seq, _ = _insert_best(seq, p, self.D)
                there.add(p)
        return seq

    def try_relocate(self, a, b, o):
        q = self.orders[o]["qty"]
        if self.loads[b] + q > self.cap:
            return False
        seq_a = self._route_without(a, {o})
        seq_b = self._route_with(b, [o])
        delta = _cost(seq_a, self.D) + _cost(seq_b, self.D) - self.costs[a] - self.costs[b]
        if delta >= -EPS:
            return False
        self.bins[a].remove(o)
        self.bins[b].append(o)
        self.routes[a] = _improve(seq_a, self.D)
        self.routes[b] = _improve(seq_b, self.D)
        self.loads[a] -= q
        self.loads[b] += q
        self.costs[a] = _cost(self.routes[a], self.D)
        self.costs[b] = _cost(self.routes[b], self.D)
        return True

    def try_swap(self, a, b, oa, ob):
        qa = self.orders[oa]["qty"]
        qb = self.orders[ob]["qty"]
        if self.loads[a] - qa + qb > self.cap or self.loads[b] - qb + qa > self.cap:
            return False
        # a 去掉 oa 再插入 ob 的位置
        seq_a = self._route_without(a, {oa})
        cover_a = self._cover([o for o in self.bins[a] if o != oa] + [ob])
        seq_a = [p for p in seq_a if p in cover_a]
        there = set(seq_a)
        for p in sorted(self.orders[ob]["pos"]):
            if p not in there:
                seq_a, _ = _insert_best(seq_a, p, self.D)
                there.add(p)
        seq_b = self._route_without(b, {ob})
        cover_b = self._cover([o for o in self.bins[b] if o != ob] + [oa])
        seq_b = [p for p in seq_b if p in cover_b]
        there = set(seq_b)
        for p in sorted(self.orders[oa]["pos"]):
            if p not in there:
                seq_b, _ = _insert_best(seq_b, p, self.D)
                there.add(p)
        delta = _cost(seq_a, self.D) + _cost(seq_b, self.D) - self.costs[a] - self.costs[b]
        if delta >= -EPS:
            return False
        self.bins[a].remove(oa)
        self.bins[a].append(ob)
        self.bins[b].remove(ob)
        self.bins[b].append(oa)
        self.routes[a] = _improve(seq_a, self.D)
        self.routes[b] = _improve(seq_b, self.D)
        self.loads[a] = self.loads[a] - qa + qb
        self.loads[b] = self.loads[b] - qb + qa
        self.costs[a] = _cost(self.routes[a], self.D)
        self.costs[b] = _cost(self.routes[b], self.D)
        return True

    def local_search(self, max_moves=120):
        moves = 0
        while moves < max_moves:
            improved = False
            for a in range(self.pickers):
                for b in range(self.pickers):
                    if a == b:
                        continue
                    for o in list(self.bins[a]):
                        if self.try_relocate(a, b, o):
                            improved = True
                            moves += 1
                            if moves >= max_moves:
                                return
                            break
                    else:
                        continue
                    break
            if improved:
                continue
            for a in range(self.pickers):
                for b in range(a + 1, self.pickers):
                    done = False
                    for oa in list(self.bins[a]):
                        for ob in list(self.bins[b]):
                            if self.try_swap(a, b, oa, ob):
                                improved = True
                                moves += 1
                                done = True
                                break
                        if done:
                            break
                    if done:
                        break
            if not improved:
                return


# ---------------------------------------------------------------- 初始分单

def _partition(order_seq, oqty, pickers, cap):
    """best-fit 装容量；装不下时塞进最空的箱子，最后靠 repair 拉回可行。"""
    bins: list[list[int]] = [[] for _ in range(pickers)]
    rem = [cap] * pickers
    for o in order_seq:
        q = oqty[o]
        best, best_rem = -1, None
        for b in range(pickers):
            if rem[b] >= q and (best_rem is None or rem[b] < best_rem):
                best, best_rem = b, rem[b]
        if best < 0:
            best = max(range(pickers), key=lambda x: (rem[x], -x))
        bins[best].append(o)
        rem[best] -= q
    # repair：超载的箱子把最小的订单挪到还装得下的箱子
    for _ in range(20 * max(1, pickers)):
        bad = [b for b in range(pickers) if rem[b] < 0]
        if not bad:
            break
        b = max(bad, key=lambda x: -rem[x])
        orders_in = sorted(bins[b], key=lambda o: (oqty[o], o))
        moved = False
        for o in orders_in:
            target = [x for x in range(pickers) if x != b and rem[x] >= oqty[o]]
            if target:
                t = max(target, key=lambda x: (rem[x], -x))
                bins[b].remove(o)
                bins[t].append(o)
                rem[b] += oqty[o]
                rem[t] -= oqty[o]
                moved = True
                break
        if not moved:
            break
    if any(r < 0 for r in rem):
        raise ValueError("容量装不下（生成参数需要放大 capacity_slack）")
    return bins


def _load(data):
    rows, cols, pickers, cap, grid, depot, lines = _parse(data)
    coords = sorted({(r, c) for _, r, c, _ in lines})
    index = {p: i + 1 for i, p in enumerate(coords)}
    D = _dist_matrix(grid, depot, coords)
    orders: dict[int, dict] = {}
    for oid, r, c, q in lines:
        item = orders.setdefault(oid, {"pos": set(), "qty": 0, "rows": []})
        item["pos"].add(index[(r, c)])
        item["qty"] += q
    oids = sorted(orders)
    oqty = {o: orders[o]["qty"] for o in oids}
    return rows, cols, pickers, cap, grid, depot, lines, index, D, orders, oids, oqty


def solve(data: str) -> str:
    rows, cols, pickers, cap, grid, depot, lines, index, D, orders, oids, oqty = _load(data)
    if not oids:
        return "\n".join("-" for _ in range(pickers)) + "\n"

    # 订单质心角度（用真实坐标，保证 sweep 有意义）
    coord_of = {i + 1: p for i, p in enumerate(sorted({(r, c) for _, r, c, _ in lines}))}
    dr, dc = depot
    ang = {}
    for o in oids:
        ps = orders[o]["pos"]
        rr = sum(coord_of[p][0] for p in ps) / len(ps) - dr
        cc = sum(coord_of[p][1] for p in ps) / len(ps) - dc
        ang[o] = math.atan2(rr, cc)

    far = {}
    for o in oids:
        far[o] = max(D[0][p] for p in orders[o]["pos"])

    total_stops = sum(len(orders[o]["pos"]) for o in oids)
    if pickers == 1:
        rounds = 1
    elif total_stops <= 40:
        rounds = 10
    elif total_stops <= 80:
        rounds = 6
    else:
        rounds = 4

    rng = random.Random(20241214)
    best_total = None
    best_bins = None

    for r in range(rounds):
        if r == 0:
            seq = sorted(oids, key=lambda o: (ang[o], o))
        elif r == 1:
            seq = sorted(oids, key=lambda o: (ang[o] + math.pi, o))
        elif r == 2:
            seq = sorted(oids, key=lambda o: (-far[o], ang[o], o))
        elif r == 3:
            seq = sorted(oids, key=lambda o: (far[o], ang[o], o))
        elif r == 4:
            seq = sorted(oids, key=lambda o: (-oqty[o], ang[o], o))
        else:
            seq = list(oids)
            rng.shuffle(seq)

        bins = _partition(seq, oqty, pickers, cap)
        sol = _Solution(D, orders, oids, pickers, cap)
        sol.reset(bins)
        sol.local_search()
        tot = sol.total()
        if best_total is None or tot < best_total:
            best_total = tot
            best_bins = [list(b) for b in sol.bins]

    # 最终解再跑一轮完整局部搜索
    sol = _Solution(D, orders, oids, pickers, cap)
    sol.reset(best_bins)
    sol.local_search()

    out = []
    for b in range(pickers):
        mine = set(sol.bins[b])
        rank = {p: i for i, p in enumerate(sol.routes[b])}
        idxs = []
        for i, (oid, r, c, q) in enumerate(lines):
            if oid in mine:
                idxs.append((rank.get(index[(r, c)], BIG), i))
        idxs.sort()
        out.append(" ".join(str(i) for _, i in idxs) if idxs else "-")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    import sys
    print(solve(sys.stdin.read()))
