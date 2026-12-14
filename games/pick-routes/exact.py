"""小规模精确解（Held-Karp + 订单子集切分），只给 build_cases 标定阈值用，不进沙箱。

前提：用例里每行的取货位互不重复（gen 用 `distinct=true` 保证），拣货员数 2，
容量宽松到「一台车装得下任意一半订单」。这种规模下 2-opt 类的启发式一般也能命中
最优，阈值按最优给，考的是「小实例也要走到最优」。
"""
from __future__ import annotations

INF = 10 ** 12


def exact_opt(inst: dict) -> int:
    n = inst["n_lines"]
    if n > 15:
        raise ValueError("精确解只支持 <=15 行")
    pos = inst["pos"]
    if len(set(pos)) != n:
        raise ValueError("精确解要求取货位互不重复")
    qty = inst["qty"]
    cap = inst["cap"]
    D = inst["D"]
    oid = inst["oid"]
    if inst["pickers"] < 2:
        pickers = 1
    else:
        pickers = 2

    size = 1 << n
    qsum = [0] * size
    for mask in range(1, size):
        lb = mask & -mask
        i = lb.bit_length() - 1
        qsum[mask] = qsum[mask ^ lb] + qty[i]

    dp = [[INF] * n for _ in range(size)]
    for i in range(n):
        if qty[i] <= cap:
            dp[1 << i][i] = D[0][pos[i]]
    for mask in range(1, size):
        if qsum[mask] > cap:
            continue
        row = dp[mask]
        for i in range(n):
            v = row[i]
            if v >= INF:
                continue
            di = D[pos[i]]
            for j in range(n):
                if mask >> j & 1:
                    continue
                nm = mask | (1 << j)
                if qsum[nm] > cap:
                    continue
                nd = v + di[pos[j]]
                if nd < dp[nm][j]:
                    dp[nm][j] = nd

    tsp = [INF] * size
    tsp[0] = 0
    for mask in range(1, size):
        if qsum[mask] > cap:
            continue
        best = INF
        row = dp[mask]
        for i in range(n):
            if row[i] < INF:
                cand = row[i] + D[pos[i]][0]
                if cand < best:
                    best = cand
        tsp[mask] = best

    orders = sorted(set(oid))
    order_mask = {o: 0 for o in orders}
    for i in range(n):
        order_mask[oid[i]] |= 1 << i
    k = len(orders)
    full = size - 1
    best = INF
    for sub in range(1 << k):
        m1 = 0
        for t in range(k):
            if sub >> t & 1:
                m1 |= order_mask[orders[t]]
        a = tsp[m1]
        if a >= INF:
            continue
        b = tsp[full ^ m1] if pickers > 1 else INF if (full ^ m1) else 0
        if b >= INF:
            continue
        if a + b < best:
            best = a + b
    if best >= INF:
        raise ValueError("精确解不可行：容量或订单完整性冲突")
    return best
