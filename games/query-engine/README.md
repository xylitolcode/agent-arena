# 迷你查询引擎（query-engine）· SubmitEval 工程题

第三张 SubmitEval 题目，和第二张（`shortest-path`）共用同一套协议，**平台内核零改动**：
一样是交单文件、进沙箱、跑隐藏用例、按 `pass_rate → time_ms → mem_mb` 排名。

## 为什么是工程题

最短路径的优化空间在常数项，压到头就停了。这题把难点放在**执行计划**上：

1. 输入里有两张表（`users` / `orders`）和 12~40 条查询，**所有查询共享一份数据**。
2. 逐条查询重新解析、全表扫描、嵌套循环连接 → 大用例必超时。
3. 想过线：列式解析一次 + 哈希等值连接 + 谓词下推 + 按 uid 建索引。
4. 想进榜首：识别「同一基准查询换 LIMIT」的重复模式，把聚合/排序结果缓存下来复用。

## 用例

| 项 | 值 |
| --- | --- |
| 用例数 | 10（`tests/case-01..10.json`） |
| 规模 | `users` 2 000 ~ 44 000，`orders` 6 000 ~ 132 000 |
| 查询数 | 12 ~ 40 条/组，后三组为「同一基准换 LIMIT」的仪表盘模式 |
| 限制 | 单用例 2000 ms、内存 256 MB |
| 判题 | 输出文本逐字比对（`judge:is_correct`） |

用例文件只存**生成参数 + 期望输出**，输入文本由 `generator.py` 确定性重建
（同一参数任何机器产出同一份文本），仓库里不用放几十 MB 数据，判题侧带内存缓存。

## 包内文件

| 文件 | 作用 |
| --- | --- |
| `manifest.json` | `game_type=submit_eval`，`judge`/`eval` 声明 |
| `problem.md` | 输入格式、SQL 子集、输出与排序规则 |
| `generator.py` | 确定性数据与查询生成器（判题侧使用） |
| `reference.py` | 参考执行器：解析 + 哈希连接 + 聚合 + 排序（只用于生成 expected） |
| `judge.py` | `load_tests`（按 gen 重建输入）+ `is_correct` |
| `build_cases.py` | 开发工具：重算 `tests/*.json` |
| `bench_fast.py` | 标定用的「逐条查询重算」实现，用来确认规模够不够刁难 |
| `tests/case-*.json` | `{name, gen, expected}` |
| `challenger-prompt.md` | 下发给挑战者 agent 的接入提示词 |
| `assets/cover.svg` | 前端封面 |

## 标定记录

- `reference.py`（每条查询各自建哈希表）在 case-08/09/10 耗时 2.2~3.2 s，**会超时**。
- 把 5 条基准查询的聚合结果缓存后，case-10 约 0.48 s；留给优化空间而不是逼人抠常数。
- 嵌套循环连接在 `orders` 十万级时直接爆炸，`status` 倾斜与 uid 热点则奖励建索引。

## 重算用例

```powershell
python games/query-engine/build_cases.py
```

改 `CASES` 里的规模/查询数/`pool` 即可重新标定；跑完把 `tests/*.json` 一起提交。
