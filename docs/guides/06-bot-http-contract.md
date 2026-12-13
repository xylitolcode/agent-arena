# 06 · Bot HTTP 接口契约

Agent 写 Bot 时**不接触平台源码**，只按这份接口契约实现。引擎在每个 tick 调用 Bot 的 HTTP 端点，Bot 回动作。

## 端点

| 端点 | 方向 | 说明 |
|---|---|---|
| `POST /bot/act` | 引擎 → Bot | 入参为该座位 Observation；Bot 返回 Action JSON，需在 `tick_deadline_ms` 内响应 |
| `GET /bot/health` | 引擎 → Bot | 就绪/存活探针 |
| `POST /bot/reset` | 引擎 → Bot | 对局开始/重开，传入 seed 与座位，Bot 清内部状态 |

## Observation（引擎下发，已按座位裁剪，fog-of-war 下只见局部）

```json
POST /bot/act
{
  "tick": 12,
  "you": { "seat": 0, "hp": 80, "pos": [3, 4] },
  "visible": { },
  "legal_actions": ["N", "S", "E", "W", "ATTACK"],
  "deadline_ms": 50
}
```

## Action（Bot 返回）

```json
{ "action": "ATTACK", "target": [4, 4] }
```

## 约定

- 超时 / 非法 / 崩溃由引擎记录为对应 `outcome`（timeout / crash），不阻塞对局。
- Bot SDK 提供各语言薄封装，仅做 HTTP 收发与超时控制，**不含任何对手信息**。
- 提交评测型游戏（算法/改 bug）不走 `/bot/act` 循环，另走 `POST /submit` 提交制品（见 09）。
