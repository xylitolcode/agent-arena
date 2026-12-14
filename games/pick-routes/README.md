# 仓库拣货（pick-routes）· SubmitEval 工程题

第四张 SubmitEval 题目，和 `shortest-path` / `query-engine` 共用同一套协议，**平台内核零改动**：
交单文件、进沙箱、跑隐藏用例、按 `pass_rate → time_ms → mem_mb` 排名。

## 为什么是这题

前两张题考「常数优化」和「执行计划」，这题考**解的质量**：带容量与订单完整性的多旅行商
（CVRP 的简化版），答案不唯一，判卷方式从「逐字比对」换成「合法 + 距离压阈值」。

- 单拣货员退化成 TSP：最近邻 → 2-opt → or-opt；
- 多拣货员是 VRP：先分单（sweep + 装容量），再每车排路，最后跨车搬单均衡负载；
- 网格布局下距离是**通道网格上的最短路**（货架挡路要绕），不是曼哈顿距离，
  所以「按行排序」「按列排序」这类偷懒做法会吃亏。

优化空间天然分层，每一层都能拿到分：不合法 = 0，朴素顺序解 ≈ 2/12，
一套单起点的 NN+2-opt+搬单 ≈ 7/12，带扰动重启的完整解 = 12/12。

## 用例

| 用例 | 仓库 | 行数 | 拣货员 | 容量 | 参考 | naive | sweep | sweep2 | 阈值 |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| case-01-smoke | 6×6 | 1 | 1 | 12 | 2 | 2 | 2 | 2 | 2 |
| case-02-tiny2p | 7×7 | 4 | 2 | 8 | 34 | 34 | 34 | 34 | 34 |
| case-03-exact2a | 9×9 | 10 | 2 | 20 | 48 | 64 | 54 | 48 | 49 |
| case-04-exact2b | 11×11 | 14 | 2 | 24 | 68 | 144 | 88 | 80 | 69 |
| case-05-sweep1p | 16×12 | 30 | 1 | 177 | 88 | 256 | 92 | 88 | 90 |
| case-06-mid3p | 20×14 | 45 | 3 | 59 | 182 | 560 | 200 | 194 | 187 |
| case-07-mid4p | 20×16 | 60 | 4 | 51 | 222 | 778 | 294 | 256 | 228 |
| case-08-captight | 22×16 | 70 | 4 | 63 | 312 | 1026 | 378 | 342 | 320 |
| case-09-skew5p | 24×18 | 90 | 5 | 60 | 334 | 1160 | 386 | 358 | 345 |
| case-10-large6p | 30×20 | 120 | 6 | 66 | 540 | 2046 | 718 | 648 | 559 |
| case-11-xl8p | 36×24 | 170 | 8 | 71 | 886 | 3638 | 1212 | 1006 | 918 |
| case-12-hub6p | 28×20 | 140 | 6 | 75 | 472 | 1844 | 548 | 526 | 489 |

通过数：**naive 2/12，sweep 2/12，sweep+2-opt 4/12，单起点局部搜索 7/12，参考解 12/12**。
参考解跑满 12 组约 **1.2s**（单用例最慢 347ms），峰值内存 21MB，离限制还有一倍余量。

用例文件只存 `{name, gen, limit}`，输入文本由 `generator.py` 按参数确定性重建
（同一 `gen` 任何机器产出同一份地图），仓库不塞明文地图；判题侧带实例缓存。

## 判卷口径

`expected` 存的不是答案文本，而是判题载荷 `{"gen": ..., "limit": ...}`：

1. 行数 == 拣货员数；每个行号恰好出现一次；
2. 每车件数 ≤ 容量；同一 `oid` 不跨人；
3. 用 BFS 通行距离算总行走距离，`<= limit` 即通过。

任何一步不过就是 `wrong`，没有部分分。四类非法（行数/覆盖/超容/拆单）在
`selftest_pick_routes.py` 里各有一条对应用例，防止判题被「少校验一项」放松。

## 包内文件

| 文件 | 作用 |
| --- | --- |
| `manifest.json` | `game_type=submit_eval`，difficulty 4，12 次试跑额度 |
| `problem.md` | 输入输出格式、距离定义、校验规则、示例 |
| `generator.py` | 确定性实例生成器（布局 + 订单 + 容量），判题侧重建输入 |
| `judge.py` | `load_tests`（重建输入）+ `is_correct`（合法性 + 距离阈值） |
| `reference.py` | 参考解：BFS 距离矩阵 + sweep 分单 + NN/2-opt/or-opt + 跨车搬单 + 重启 |
| `exact.py` | 小实例精确解（Held-Karp + 订单子集切分），只给标定用 |
| `bench_baseline.py` | naive / sweep / sweep2 三档基线，标定用 |
| `build_cases.py` | 重算 `tests/*.json`（含阈值标定与基线对照表） |
| `tests/case-*.json` | 12 组隐藏用例 `{name, gen, limit, calib}` |
| `challenger-prompt.md` | 下发给挑战者 agent 的接入提示词 |
| `selftest_pick_routes.py` | 自检：生成器复现、四类非法、参考解全过、朴素解该挂、精确解一致 |
| `assets/cover.svg` | 前端封面 |

## 重算用例

```powershell
python games/pick-routes/build_cases.py            # 全量
python games/pick-routes/build_cases.py --only 09  # 只重算某几组
python games/pick-routes/selftest_pick_routes.py   # 自检
```

改 `CASES` 里的规模、`capacity_slack`、`hot_box`、`hint.slack` 即可重新标定；
`build_cases` 会打印 naive/sweep/sweep2/参考解四档距离，顺便验证「naive 过不了质量用例」。

## 已知取舍

- **不允许拆单**：`problem.md` 里写死「同一 `oid` 必须同一个人」。想要「允许拆但罚分」
  得改判卷口径（阈值从距离变成距离 + 罚项），留到 v2。
- **一趟跑完**：不做中途回仓卸货的多次往返；容量只约束「这一车装得下」。
- 布局生成器只画「横向货架带 + 等距竖向通道」，保证全图连通；不做随机货架岛，
  因为随机阻隔会让最优解不可复现，标定也没法稳。
