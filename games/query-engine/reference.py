"""迷你查询引擎的参考实现（不出现在提交侧，仅用于生成 expected 与自检）。

支持的 SQL 子集（题面里写死，隐藏用例只出这些）：
  SELECT <expr>[, <expr>...]
  FROM <t1> [JOIN <t2> ON <col> = <col>]
  [WHERE <pred> [AND <pred> ...]]
  [GROUP BY <col>[, <col>...]]
  [ORDER BY <item>[, <item>...]]   -- item = 1 基序号，或输出列名
  [LIMIT <n>]
expr = 列引用 | COUNT(*) | SUM(col) | MAX(col) | MIN(col)
pred = <col> <op> <literal>，op ∈ = != < <= > >=，literal 为整数或 '单引号字符串'
"""
from __future__ import annotations

import re

_CMP = {
    "=": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}
_AGG_RE = re.compile(r"^(COUNT|SUM|MIN|MAX)\((\*|[A-Za-z_][A-Za-z0-9_.]*)\)$", re.I)
_PRED_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_.]*)\s*(<=|>=|!=|=|<|>)\s*(.+)$")
_ORDER_RE = re.compile(r"^(\d+|[A-Za-z_][A-Za-z0-9_.]*)(\s+DESC)?$", re.I)


class QueryError(ValueError):
    pass


class Table:
    __slots__ = ("name", "cols", "types", "rows")

    def __init__(self, name: str, cols: list[str], types: list[str]):
        self.name = name
        self.cols = cols
        self.types = types
        self.rows: list[tuple] = []


def _parse_schema(line: str) -> Table:
    parts = line.split()
    cols, types = [], []
    for p in parts[1:]:
        c, t = p.split(":")
        cols.append(c)
        types.append(t)
    return Table(parts[0], cols, types)


def parse_input(data: str):
    lines = data.splitlines()
    tables: dict[str, Table] = {}
    i = 0
    while i < len(lines) and lines[i].strip() and not lines[i].startswith("DATA "):
        t = _parse_schema(lines[i].strip())
        tables[t.name] = t
        i += 1
    cur: Table | None = None
    queries: list[str] = []
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line.startswith("DATA "):
            cur = tables[line[5:].strip()]
            i += 1
            continue
        if line == "QUERY":
            i += 1
            while i < len(lines) and lines[i].strip() != "END":
                if lines[i].strip():
                    queries.append(lines[i].strip())
                i += 1
            i += 1
            continue
        if cur is not None:
            raw = line.split(",")
            cur.rows.append(tuple(int(v) if t == "int" else v for v, t in zip(raw, cur.types)))
        i += 1
    return tables, queries


def _split_top(s: str, sep: str) -> list[str]:
    """按分隔符切分，跳过括号与单引号内部。"""
    out, buf, depth, quote = [], [], 0, False
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == "'":
            quote = not quote
        elif not quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif depth == 0 and s.startswith(sep, i):
                out.append("".join(buf).strip())
                buf = []
                i += len(sep)
                continue
        buf.append(ch)
        i += 1
    out.append("".join(buf).strip())
    return out


def _kw_at(sql: str, kw: str) -> int:
    m = re.search(rf"(?<![A-Za-z0-9_]){kw}(?![A-Za-z0-9_])", sql, re.I)
    return m.start() if m else -1


class Query:
    __slots__ = ("tables", "join", "preds", "group_by", "selects", "order", "limit", "names")


def parse_query(sql: str) -> Query:
    q = Query()
    if not sql.lower().startswith("select "):
        raise QueryError("only SELECT supported")
    fi = _kw_at(sql, "FROM")
    if fi < 0:
        raise QueryError("missing FROM")
    sel_txt = sql[len("select "):fi].strip()
    rest = sql[fi + len("from "):]

    marks = {}
    for kw in ("WHERE", "GROUP BY", "ORDER BY", "LIMIT"):
        pos = _kw_at(rest, kw)
        if pos >= 0:
            marks[kw] = pos
    cut = min(marks.values()) if marks else len(rest)
    from_txt = rest[:cut].strip()

    def clause(kw: str) -> str:
        if kw not in marks:
            return ""
        body = rest[marks[kw] + len(kw):]
        tail = [p for k, p in marks.items() if p > marks[kw]]
        if tail:
            body = body[:min(tail) - marks[kw] - len(kw)]
        return body.strip()

    where_txt = clause("WHERE")
    group_txt = clause("GROUP BY")
    order_txt = clause("ORDER BY")
    limit_txt = clause("LIMIT").split()[0] if clause("LIMIT") else ""

    m = re.match(r"^(\w+)\s+JOIN\s+(\w+)\s+ON\s+(\w+\.\w+)\s*=\s*(\w+\.\w+)$", from_txt, re.I)
    if m:
        q.tables = [m.group(1), m.group(2)]
        q.join = (m.group(3), m.group(4))
    else:
        q.tables = [from_txt.split()[0]]
        q.join = None

    q.preds = []
    if where_txt:
        for part in _split_top(where_txt, " AND "):
            mm = _PRED_RE.match(part)
            if not mm:
                raise QueryError(f"bad predicate: {part}")
            col, op, val = mm.group(1), mm.group(2), mm.group(3).strip()
            if val.startswith("'") and val.endswith("'"):
                val = val[1:-1]
            else:
                val = int(val)
            q.preds.append((col, op, val))

    q.group_by = [g.strip() for g in _split_top(group_txt, ",")] if group_txt else []
    q.limit = int(limit_txt) if limit_txt else None

    q.selects = []
    q.names = []
    for expr in _split_top(sel_txt, ","):
        mm = _AGG_RE.match(expr)
        if mm:
            kind, arg = mm.group(1).upper(), mm.group(2)
            q.selects.append((kind, None if arg == "*" else arg))
            q.names.append("count" if kind == "COUNT" else f"{kind.lower()}_{arg.split('.')[-1]}")
        else:
            q.selects.append(("col", expr))
            q.names.append(expr.split(".")[-1])

    q.order = []
    if order_txt:
        for item in _split_top(order_txt, ","):
            mm = _ORDER_RE.match(item.strip())
            if not mm:
                raise QueryError(f"bad order item: {item}")
            key = mm.group(1)
            idx = int(key) - 1 if key.isdigit() else _name_index(q.names, key)
            q.order.append((idx, bool(mm.group(2))))
    return q


def _name_index(names: list[str], key: str) -> int:
    bare = key.split(".")[-1]
    for i, n in enumerate(names):
        if n == bare:
            return i
    raise QueryError(f"unknown order key: {key}")


class Layout:
    """列引用 → 合并行里的下标（join 时右表整体后移）。"""

    def __init__(self, tables: dict[str, Table], used: list[str]):
        self.tables = tables
        self.offsets = {}
        off = 0
        for name in used:
            self.offsets[name] = off
            off += len(tables[name].cols)
        self.map: dict[str, tuple[str, int, str]] = {}
        for name in used:
            t = tables[name]
            for i, c in enumerate(t.cols):
                entry = (name, self.offsets[name] + i, t.types[i])
                self.map[f"{name}.{c}"] = entry
                self.map.setdefault(c, entry)

    def index(self, ref: str) -> int:
        try:
            return self.map[ref][1]
        except KeyError:
            raise QueryError(f"unknown column: {ref}")

    def table_of(self, ref: str) -> str:
        try:
            return self.map[ref][0]
        except KeyError:
            raise QueryError(f"unknown column: {ref}")


def _filter(idx_ops: list[tuple[int, str, object]]):
    def ok(row: tuple) -> bool:
        for i, op, val in idx_ops:
            if not _CMP[op](row[i], val):
                return False
        return True
    return ok


def _aggregate(rows, q: Query, lay: Layout) -> list[tuple]:
    gidx = [lay.index(g) for g in q.group_by]
    sel = q.selects
    accs: list[list] = []
    keys: list[tuple] = []
    if not gidx:
        accs.append([[0, 0, None, None] for _ in sel])
        keys.append(())
    pos: dict[tuple, int] = {}
    for row in rows:
        key = tuple(row[i] for i in gidx)
        if gidx:
            at = pos.get(key)
            if at is None:
                at = len(accs)
                pos[key] = at
                accs.append([[0, 0, None, None] for _ in sel])
                keys.append(key)
            acc = accs[at]
        else:
            acc = accs[0]
        for slot, (kind, arg) in enumerate(sel):
            a = acc[slot]
            if kind == "COUNT":
                a[0] += 1
                continue
            v = row[lay.index(arg)]
            if kind == "SUM":
                a[1] += v
            elif kind == "MIN":
                a[2] = v if a[2] is None or v < a[2] else a[2]
            else:
                a[3] = v if a[3] is None or v > a[3] else a[3]
    out = []
    for acc in accs:
        vals = []
        for slot, (kind, _arg) in enumerate(sel):
            a = acc[slot]
            vals.append(a[0] if kind == "COUNT" else a[1] if kind == "SUM"
                        else a[2] if kind == "MIN" else a[3])
        out.append(tuple(vals))
    return out


def _sort(out: list[tuple], q: Query) -> None:
    keys = list(q.order)
    used = {i for i, _ in keys}
    for i in range(len(q.selects)):
        if i not in used:
            keys.append((i, False))
    for i, desc in reversed(keys):
        out.sort(key=lambda r, i=i: r[i], reverse=desc)


def _concat(plan_left: str, hash_side: str, idx: dict, probe: Table,
            probe_col: int, probe_pred) -> list[tuple]:
    rows = []
    if plan_left == hash_side:
        for prow in probe.rows:
            if probe_pred and not probe_pred(prow):
                continue
            hit = idx.get(prow[probe_col])
            if hit:
                for hrow in hit:
                    rows.append(hrow + prow)
    else:
        for prow in probe.rows:
            if probe_pred and not probe_pred(prow):
                continue
            hit = idx.get(prow[probe_col])
            if hit:
                for hrow in hit:
                    rows.append(prow + hrow)
    return rows


def run_query(sql: str, tables: dict[str, Table]) -> str:
    q = parse_query(sql)
    lay = Layout(tables, q.tables)
    indexed = [(lay.index(c), op, v) for c, op, v in q.preds]
    if not q.join:
        t = tables[q.tables[0]]
        rows = filter(_filter(indexed), t.rows)
    else:
        left_name, right_name = q.tables
        c1, c2 = q.join
        i1, i2 = lay.index(c1), lay.index(c2)
        lt, rt = tables[left_name], tables[right_name]
        off_r = lay.offsets[right_name]
        p1 = _filter([(i, op, v) for i, op, v in indexed if i < off_r])
        p2 = _filter([(i - off_r, op, v) for i, op, v in indexed if i >= off_r])
        # 小表建哈希：约定 ON users.id = orders.uid 中 orders 更大，按行数判断
        if len(lt.rows) <= len(rt.rows):
            hash_t, hash_pred, hash_col, hash_name = lt, p1, i1, left_name
            probe_t, probe_pred, probe_col = rt, p2, i2 - off_r
        else:
            hash_t, hash_pred, hash_col, hash_name = rt, p2, i2 - off_r, right_name
            probe_t, probe_pred, probe_col = lt, p1, i1
        idx: dict = {}
        for row in hash_t.rows:
            if hash_pred and not hash_pred(row):
                continue
            idx.setdefault(row[hash_col], []).append(row)
        rows = _concat(left_name, hash_name, idx, probe_t, probe_col, probe_pred)
    if q.group_by or any(k != "col" for k, _ in q.selects):
        out = _aggregate(rows, q, lay)
    else:
        pick = [lay.index(a) for _, a in q.selects]
        out = [tuple(r[i] for i in pick) for r in rows]
    if q.order:
        _sort(out, q)
    if q.limit is not None:
        out = out[:q.limit]
    return "\n".join("|".join("" if v is None else str(v) for v in r) for r in out)


def solve(data: str) -> str:
    tables, queries = parse_input(data)
    return "\n--\n".join(run_query(q, tables) for q in queries)
