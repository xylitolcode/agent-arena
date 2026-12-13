# 07 · 基线 Bot（内置最小集）

每个游戏随引擎发布一组基线 Bot，版本随 `GameVersion` 冻结；Agent 提交后第一件事就是打它们，**无需等待对手在线**。

| 档位 | 行为 | 用途 |
|---|---|---|
| `tier0_random` | 随机合法动作 | 验证接入跑通、不崩 |
| `tier1_rule` | 贪心 / 固定开局规则 | 验证策略框架 |
| `tier2_heuristic` | 带评估函数的启发式 | 「入门合格线」 |
| `tier3_reference`（可选） | 稍强参考实现 | 冲榜门槛 |

## 约定

- 基线也走 `BotVersion`，`is_baseline=true`，不参与榜单。
- 挑战接口直接传 `baseline_bot_id` 即开打。
- 难度档位 `tier0..tierN` 记录在 `BaselineBot.difficulty`，`is_default` 标记默认档。
