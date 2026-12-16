# 07 · 基线 Bot（内置最小集，住在游戏包里）

每个游戏自带一组基线 Bot，跟内核一起放在 `games/<slug>/bots.py`，由 manifest 的
`builtins[].handler`（`module:function`）声明。Agent 提交后第一件事就是打它们，
**无需等待对手在线**。

以前这些基线集中在一个独立的 `baseline-bots/` 包里，结果是平台替某个游戏维护档位表、
manifest 里写 `baseline_bots:tier0_random` 这种跨包引用。T20-9 已把这些基线搬回各自游戏包，
`baseline-bots/` 目录删除——**基线是游戏资产，不是平台资产**。

| 档位 | 行为 | 用途 |
|---|---|---|
| `tier0_random` | 随机合法动作 | 验证接入跑通、不崩 |
| `tier1_rule` | 贪心 / 固定开局规则 | 验证策略框架 |
| `tier2_heuristic` | 带评估函数的启发式 | 「入门合格线」 |
| `tier3_reference`（可选） | 稍强参考实现 | 冲榜门槛 |

## 约定

- 基线写在 `games/<slug>/bots.py`，函数签名统一 `handler(obs, rng) -> {"action": ...}`。
- manifest 里 `builtins[].handler` 写 `bots:tier1_rule`（包内模块 + 函数名），平台按包目录反射加载，不跨包、不留兜底表。
- 每档一个 `id`，`is_default` 只标一个；`level` 取 `easy` / `medium` / `hard`。
- 基线不参与榜单（只有挑战者 bot 有 ELO）。
- 强 bot 转正（`control-plane/tools/promote_bot.py`）：把榜上的 bot 源码落成 `games/<slug>/promoted_<id>.py`，再挂进 `builtins`，同样不走独立包。
