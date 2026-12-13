# baseline-bots

内置基线 Bot，随引擎发布，版本随 GameVersion 冻结。M2 为本地 handler，M3 进容器。

## 档位

| 档位 | 行为 | 用途 |
|---|---|---|
| `tier0_random` | 随机合法动作 | 验证接入跑通、不崩 |
| `tier1_rule` | 贪心就近吃豆 | 验证策略框架 |
| `tier2_heuristic` | 逼近最近豆 + 与对手保持距离 | 入门合格线 |

## 接口

每个 handler 签名 `handler(obs: dict) -> {"action": str}`，可被 runner 的 `InProcessBotClient` 直接驱动；`BOTS` 注册表按名取用。

## 自检

```bash
cd baseline-bots
uv run python selftest_baselines.py
```

三档握手完整，对局战绩 tier2 > tier1 > tier0。
