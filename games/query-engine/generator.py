"""隐藏用例的确定性数据/查询生成器（可信包内代码，不进评测沙箱）。

同一组 `gen` 参数在任何机器上生成完全相同的输入文本，所以用例文件里只存
参数与期望输出，不用把几 MB 的数据塞进仓库。参考实现也用它来算 expected。

`pool > 0` 时切「仪表盘」模式：先造 pool 条基准查询，再各生成若干个只改
LIMIT 的变体。基准查询的聚合结果可以复用，逼解法做缓存而不是每次全表重算。
"""
from __future__ import annotations

CITIES = ["beijing", "shanghai", "shenzhen", "hangzhou", "chengdu", "wuhan",
          "xian", "nanjing", "suzhou", "tianjin", "qingdao", "changsha"]
STATUSES = ["paid", "paid", "paid", "refund", "pending"]
LIMITS = [3, 5, 10, 20, 50]

SCHEMA = (
    "users id:int city:str tier:int\n"
    "orders oid:int uid:int amount:int ts:int status:str"
)


def _rng(seed: int):
    x = seed & 0xFFFFFFFF

    def nxt() -> int:
        nonlocal x
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        return x

    return nxt


def build_data(n_users: int, n_orders: int, seed: int) -> tuple[list[list[str]], list[list[str]]]:
    r = _rng(seed)
    users: list[list[str]] = []
    for i in range(1, n_users + 1):
        users.append([str(i), CITIES[r() % len(CITIES)], str(1 + r() % 5)])

    orders: list[list[str]] = []
    for i in range(n_orders):
        x = r()
        # 热门用户：每 8 单有 1 单压在 uid 1..60 上，逼出「按 uid 建索引」的写法
        uid = 1 + (x % 60) if i % 8 == 0 else 1 + (x % n_users)
        amount = 1 + r() % 500
        ts = 1700000000 + i * 7 + r() % 1000
        status = STATUSES[r() % len(STATUSES)]
        orders.append([str(100000 + i), str(uid), str(amount), str(ts), status])
    return users, orders


def _base_queries(n_users: int, seed: int, count: int) -> list[str]:
    r = _rng(seed ^ 0x5F3759DF)
    qs: list[str] = []
    for i in range(count):
        kind = i % 7
        a = 50 + r() % 400
        b = a + 100 + r() % 300
        t = 1 + r() % 5
        city = CITIES[r() % len(CITIES)]
        limit = 3 + r() % 18
        if kind == 0:
            q = (f"SELECT users.city, COUNT(*), SUM(orders.amount), MAX(orders.amount) "
                 f"FROM users JOIN orders ON users.id = orders.uid "
                 f"WHERE orders.status = 'paid' AND orders.amount >= {a} "
                 f"GROUP BY users.city ORDER BY 2 DESC, 1 LIMIT {limit}")
        elif kind == 1:
            q = (f"SELECT users.city, orders.status, COUNT(*), SUM(orders.amount), MIN(orders.ts) "
                 f"FROM users JOIN orders ON users.id = orders.uid "
                 f"WHERE users.tier = {t} "
                 f"GROUP BY users.city, orders.status ORDER BY 3 DESC, 1, 2 LIMIT {limit}")
        elif kind == 2:
            q = (f"SELECT orders.oid, orders.amount, users.city "
                 f"FROM users JOIN orders ON users.id = orders.uid "
                 f"WHERE users.city = '{city}' AND orders.amount >= {a} "
                 f"ORDER BY 2 DESC, 1 LIMIT {limit}")
        elif kind == 3:
            q = (f"SELECT tier, COUNT(*), SUM(id), MAX(id) FROM users "
                 f"WHERE city = '{city}' GROUP BY tier ORDER BY 1")
        elif kind == 4:
            q = (f"SELECT status, COUNT(*), SUM(amount), MIN(ts) FROM orders "
                 f"WHERE amount < {a} GROUP BY status ORDER BY 2 DESC, 1")
        elif kind == 5:
            q = (f"SELECT COUNT(*), SUM(orders.amount) FROM users JOIN orders "
                 f"ON users.id = orders.uid "
                 f"WHERE orders.uid >= {a} AND orders.uid < {b} AND orders.status = 'refund'")
        else:
            q = (f"SELECT users.tier, COUNT(*), SUM(orders.amount) FROM users "
                 f"JOIN orders ON users.id = orders.uid "
                 f"WHERE orders.status = 'refund' AND users.tier <= {t} "
                 f"GROUP BY users.tier ORDER BY 3 DESC, 1")
        qs.append(q)
    return qs


def build_queries(n_users: int, n_orders: int, seed: int, count: int, pool: int = 0) -> list[str]:
    if not pool:
        return _base_queries(n_users, seed, count)
    bases = _base_queries(n_users, seed, pool)
    out: list[str] = []
    for j in range(count):
        base = bases[j % pool]
        limit = LIMITS[(j // pool) % len(LIMITS)]
        head = base.rsplit(" LIMIT ", 1)[0]
        out.append(f"{head} LIMIT {limit}")
    return out


def build_case(gen: dict) -> str:
    n_users = int(gen["users"])
    n_orders = int(gen["orders"])
    seed = int(gen["seed"])
    count = int(gen["queries"])
    pool = int(gen.get("pool", 0))
    users, orders = build_data(n_users, n_orders, seed)
    queries = build_queries(n_users, n_orders, seed, count, pool)
    out = [SCHEMA, "DATA users"]
    out.extend(",".join(u) for u in users)
    out.append("DATA orders")
    out.extend(",".join(o) for o in orders)
    out.append("QUERY")
    out.extend(queries)
    out.append("END")
    return "\n".join(out) + "\n"
