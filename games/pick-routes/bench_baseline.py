"""标定用的三档基线（只给 build_cases 用，不进沙箱）。

  naive      按文件里订单的先后顺序装车，路线就是行号的先后顺序——「朴素解」。
  sweep      sweep 分单 + 每车最近邻建路，不做局部优化。
  sweep2     再加 2-opt（还是不做跨车搬单）。

用来确认阈值卡在哪一档：naive 必须过不了质量用例，sweep2 应该逼近参考解。
"""
from __future__ import annotations

import math

import reference as R


def _assemble(lines, bins):
    out = []
    for b in bins:
        idxs = [i for i, (oid, _r, _c, _q) in enumerate(lines) if oid in b]
        out.append(" ".join(str(i) for i in idxs) if idxs else "-")
    return "\n".join(out) + "\n"


def _angles(coord_of, depot, orders):
    dr, dc = depot
    ang = {}
    for o, item in orders.items():
        ps = item["pos"]
        rr = sum(coord_of[p][0] for p in ps) / len(ps) - dr
        cc = sum(coord_of[p][1] for p in ps) / len(ps) - dc
        ang[o] = math.atan2(rr, cc)
    return ang


def naive(data: str) -> str:
    rows, cols, pickers, cap, grid, depot, lines, index, D, orders, oids, oqty = R._load(data)
    file_order = []
    for oid, _r, _c, _q in lines:
        if oid not in file_order:
            file_order.append(oid)
    bins = R._partition(order_seq=file_order, oqty=oqty, pickers=pickers, cap=cap)
    return _assemble(lines, bins)


def sweep(data: str, two_opt: bool = False) -> str:
    rows, cols, pickers, cap, grid, depot, lines, index, D, orders, oids, oqty = R._load(data)
    coord_of = {i + 1: p for i, p in enumerate(sorted({(r, c) for _, r, c, _ in lines}))}
    ang = _angles(coord_of, depot, orders)
    seq = sorted(oids, key=lambda o: (ang[o], o))
    bins = R._partition(order_seq=seq, oqty=oqty, pickers=pickers, cap=cap)
    out = []
    for b in bins:
        cover = set()
        for o in b:
            cover |= orders[o]["pos"]
        route = R._nearest(cover, D)
        if two_opt:
            route = R._two_opt(route, D)
        rank = {p: i for i, p in enumerate(route)}
        idxs = [(rank.get(index[(r, c)], 10 ** 6), i)
                for i, (oid, r, c, _q) in enumerate(lines) if oid in set(b)]
        idxs.sort()
        out.append(" ".join(str(i) for _, i in idxs) if idxs else "-")
    return "\n".join(out) + "\n"
