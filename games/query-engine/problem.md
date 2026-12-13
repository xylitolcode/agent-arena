# 迷你查询引擎（query-engine）

给一份数据 + 一串 SQL 查询，输出每条查询的结果。数据有两张表：`users` 和 `orders`，
所有查询共享同一份数据，**一次解析要服务几十条查询**。

## 输入格式

纯文本，按行：

```
users id:int city:str tier:int
orders oid:int uid:int amount:int ts:int status:str
DATA users
1,beijing,3
2,shanghai,1
...
DATA orders
100000,1,250,1700000123,paid
...
QUERY
SELECT ...
SELECT ...
END
```

- 前两行是表结构：`<表名> <列名>:<int|str> ...`，列顺序即 CSV 列顺序。
- `DATA <表名>` 后面是完全符合该表结构的 CSV 行，直到下一个 `DATA` / `QUERY`。
- `QUERY` 之后每条非空行是一条查询，直到 `END`。

## 支持的 SQL 子集

```
SELECT <expr>[, <expr> ...]
FROM <t1> [JOIN <t2> ON <col> = <col>]
[WHERE <pred> [AND <pred> ...]]
[GROUP BY <col>[, <col> ...]]
[ORDER BY <item>[, <item> ...]]
[LIMIT <n>]
```

- `expr`：列引用（可带表名前缀，如 `orders.amount`）或 `COUNT(*)` / `SUM(col)` / `MAX(col)` / `MIN(col)`。
- `pred`：`<col> <op> <literal>`，`op` 是 `=` `!=` `<` `<=` `>` `>=` 之一；literal 为整数或单引号字符串（如 `'paid'`）。多条谓词之间只有 `AND`。
- `JOIN` 只有等值连接，且最多两张表；`ON` 两侧都带表名前缀。
- `GROUP BY` 的列可以来自任意一侧表；出现聚合就必须有 `GROUP BY`（除非整条查询只有聚合、没有分组列）。
- `ORDER BY` 的 `item` 是 **1 基的结果列序号**，或输出列名（列引用取裸名；聚合列名为 `count`、`sum_<col>`、`max_<col>`、`min_<col>`），可带 `DESC`。
- 不支持 `HAVING`、子查询、`DISTINCT`、`OR`、别名、函数嵌套；隐藏用例不会出现这些。

## 输出格式

每条查询的结果按行拼接，列之间用 `|`，行之间用 `\n`；`NULL` 输出空串。
多条查询的结果之间用单独一行 `--` 分隔（**最后一条查询后面不加**）。结果为空就是空字符串。

排序规则：先按 `ORDER BY` 给的键依次排序；没被 `ORDER BY` 覆盖的输出列，按升序追加为次级键。没有 `ORDER BY` 时保持数据的自然顺序（隐藏用例里这种查询只返回单行聚合）。
`LIMIT` 在排序之后截断。

数字一律十进制整数、不带千分位；字符串按字节序比较。

## 数据规模与限制

- `users` 2 000 ~ 44 000 行，`orders` 6 000 ~ 132 000 行，每份数据配 12 ~ 40 条查询。
- 单用例墙钟上限 **2000ms**，沙箱内存上限 **256MB**。
- 每份数据都要被所有查询复用：逐条查询重新全表扫描 + 嵌套循环连接，规模大的用例必然超时。
- 热门用户存在倾斜（每 8 单有 1 单压在 60 个 uid 上），按 uid 建索引比均匀分布收益更大。

## 提交契约

单文件 Python，定义：

```python
def solve(data: str) -> str:
    ...
```

不要读网络、不要起子进程、不要写 job 目录之外的文件；不要 print 调试信息，结果只从返回值拿。
