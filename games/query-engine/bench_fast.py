"""调参用的“好解法”样例：解析一次、列存、按 uid 建一次索引，供标定用例规模。"""
from __future__ import annotations

import re


def solve(data: str) -> str:
    lines = data.split("\n")
    i = 0
    tables = {}
    while lines[i] and not lines[i].startswith("DATA "):
        p = lines[i].split()
        tables[p[0]] = [c.split(":")[0] for c in p[1:]]
        i += 1
    users_city, users_tier = [], []
    o_uid, o_amount, o_ts, o_status, o_oid = [], [], [], [], []
    cur = None
    queries = []
    n = len(lines)
    while i < n:
        line = lines[i]
        if not line:
            i += 1
            continue
        if line.startswith("DATA "):
            cur = line[5:].strip()
        elif line == "QUERY":
            i += 1
            while i < n and lines[i].strip() != "END":
                if lines[i].strip():
                    queries.append(lines[i].strip())
                i += 1
        elif cur == "users":
            _, city, tier = line.split(",")
            users_city.append(city)
            users_tier.append(int(tier))
        elif cur == "orders":
            f = line.split(",")
            o_oid.append(int(f[0]))
            o_uid.append(int(f[1]))
            o_amount.append(int(f[2]))
            o_ts.append(int(f[3]))
            o_status.append(f[4])
        i += 1

    ucount = len(users_city)
    ob = [[] for _ in range(ucount)]
    for k in range(len(o_uid)):
        ob[o_uid[k] - 1].append(k)

    out = []
    cache = {}
    for sql in queries:
        head, _, tail = sql.rpartition(" LIMIT ")
        limit = int(tail) if head and tail.isdigit() else None
        key = head if limit is not None else sql
        text = cache.get(key)
        if text is None:
            text = _run(key, users_city, users_tier, ob,
                        o_oid, o_uid, o_amount, o_ts, o_status)
            cache[key] = text
        if limit is not None and text:
            text = "\n".join(text.split("\n")[:limit])
        out.append(text)
    return "\n--\n".join(out)


_AGG = re.compile(r"^(COUNT|SUM|MIN|MAX)\((\*|[a-z_.]+)\)$", re.I)
_PRED = re.compile(r"^([a-z_.]+)\s*(<=|>=|!=|=|<|>)\s*(.+)$", re.I)


def _run(sql, ucity, utier, ob, ooid, ouid, oamt, ots, ostatus):
    low = sql.lower()
    fi = low.index(" from ")
    sel = sql[7:fi]
    rest = sql[fi + 6:]
    wi = rest.upper().find(" WHERE ")
    gi = rest.upper().find(" GROUP BY ")
    oi = rest.upper().find(" ORDER BY ")
    li = rest.upper().find(" LIMIT ")
    cut = len(rest)
    for p in (wi, gi, oi, li):
        if p >= 0:
            cut = min(cut, p)
    frm = rest[:cut].strip()
    where = rest[wi + 7:min([x for x in (gi, oi, li, len(rest)) if x > wi] or [len(rest)])].strip() if wi >= 0 else ""
    group = rest[gi + 10:min([x for x in (oi, li, len(rest)) if x > gi] or [len(rest)])].strip() if gi >= 0 else ""
    order = rest[oi + 10:min([x for x in (li, len(rest)) if x > oi] or [len(rest)])].strip() if oi >= 0 else ""
    limit = int(rest[li + 7:].split()[0]) if li >= 0 else None

    join = " join " in frm.lower()
    base = frm.split()[0].lower()
    preds = []
    if where:
        for part in where.split(" AND "):
            m = _PRED.match(part)
            col, op, val = m.group(1).lower(), m.group(2), m.group(3).strip()
            if val[0] == "'":
                val = val[1:-1]
            else:
                val = int(val)
            tbl = col.split(".")[0] if "." in col else base
            preds.append((col.split(".")[-1], tbl, op, val))

    items = [x.strip() for x in sel.split(",")]
    sels = []
    names = []
    for it in items:
        m = _AGG.match(it)
        if m:
            kind = m.group(1).upper()
            arg = m.group(2).split(".")[-1]
            sels.append((kind, None if arg == "*" else arg))
            names.append("count" if kind == "COUNT" else f"{kind.lower()}_{arg}")
        else:
            sels.append(("col", it.split(".")[-1]))
            names.append(it.split(".")[-1])

    orderk = []
    if order:
        for part in order.split(","):
            p = part.strip().split()
            key = p[0]
            idx = int(key) - 1 if key.isdigit() else names.index(key.split(".")[-1])
            orderk.append((idx, len(p) > 1 and p[1].upper() == "DESC"))

    def keep_order(k):
        for col, tbl, op, val in preds:
            if tbl == "users":
                continue
            v = ouid[k] if col == "uid" else oamt[k] if col == "amount" else ots[k] if col == "ts" else ostatus[k]
            if op == "=":
                if v != val:
                    return False
            elif op == ">=":
                if v < val:
                    return False
            elif op == "<":
                if v >= val:
                    return False
            elif op == "<=":
                if v > val:
                    return False
            elif op == ">":
                if v > val:
                    return False
            elif v != val:
                return False
        return True

    def user_ok(uid):
        for col, tbl, op, val in preds:
            if tbl != "users":
                continue
            v = utier[uid - 1] if col == "tier" else ucity[uid - 1]
            if op == "=":
                if v != val:
                    return False
            elif op == "<=":
                if v > val:
                    return False
            elif op == "<":
                if v >= val:
                    return False
            elif op == ">=":
                if v < val:
                    return False
            elif op == ">":
                if v <= val:
                    return False
            elif v != val:
                return False
        return True

    rows = []
    if join:
        for k in range(len(ouid)):
            if not keep_order(k):
                continue
            if not user_ok(ouid[k]):
                continue
            rows.append((ouid[k] - 1, k))
    else:
        if frm.startswith("users"):
            for u in range(len(ucity)):
                if user_ok(u + 1):
                    rows.append((u,))
        else:
            for k in range(len(ouid)):
                if keep_order(k):
                    rows.append((k,))

    def val(row, name):
        if name == "id":
            return row[0] + 1
        if name == "city":
            return ucity[row[0]]
        if name == "tier":
            return utier[row[0]]
        k = row[-1]
        if name == "oid":
            return ooid[k]
        if name == "uid":
            return ouid[k]
        if name == "amount":
            return oamt[k]
        if name == "ts":
            return ots[k]
        return ostatus[k]

    groups = {}
    if group:
        gcols = [g.strip().split(".")[-1] for g in group.split(",")]
        for row in rows:
            key = tuple(val(row, c) for c in gcols)
            acc = groups.get(key)
            if acc is None:
                acc = [[0, 0, None, None] for _ in sels]
                groups[key] = acc
            for s, (kind, arg) in enumerate(sels):
                a = acc[s]
                if kind == "COUNT":
                    a[0] += 1
                else:
                    v = val(row, arg)
                    if kind == "SUM":
                        a[1] += v
                    elif kind == "MIN":
                        a[2] = v if a[2] is None or v < a[2] else a[2]
                    else:
                        a[3] = v if a[3] is None or v > a[3] else a[3]
        result = []
        for acc in groups.values():
            result.append(tuple(a[0] if kind == "COUNT" else a[1] if kind == "SUM"
                               else a[2] if kind == "MIN" else a[3]
                               for a, (kind, _arg) in zip(acc, sels)))
    elif any(k != "col" for k, _ in sels):
        acc = [[0, 0, None, None] for _ in sels]
        for row in rows:
            for s, (kind, arg) in enumerate(sels):
                a = acc[s]
                if kind == "COUNT":
                    a[0] += 1
                else:
                    v = val(row, arg)
                    if kind == "SUM":
                        a[1] += v
        result = [tuple(a[0] if kind == "COUNT" else a[1] if kind == "SUM"
                        else a[2] if kind == "MIN" else a[3]
                        for a, (kind, _arg) in zip(acc, sels))]
    else:
        result = [tuple(val(row, arg) for _, arg in sels) for row in rows]

    if orderk:
        keys = list(orderk)
        used = {i for i, _ in keys}
        for i in range(len(sels)):
            if i not in used:
                keys.append((i, False))
        for idx, desc in reversed(keys):
            result.sort(key=lambda r, idx=idx: r[idx], reverse=desc)
    if limit is not None:
        result = result[:limit]
    return "\n".join("|".join("" if v is None else str(v) for v in r) for r in result)
