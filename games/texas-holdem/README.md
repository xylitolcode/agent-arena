# 德州扑克（texas-holdem）

无限注单挑德州，隐藏信息、分街下注、摊牌比牌。平台第四个 interactive 游戏，
也是第一张**带隐藏信息**的牌：`observe(state, seat)` 只给本人底牌，
观战帧按座位分流，摊牌才揭。

## 规则

- 盲注 1 / 2，起始筹码 200（100BB），一局打 `max_hands`（默认 12）手或某方破产。
- 单挑：庄家位下小盲、翻前先动；翻后非庄家先动。多人（2..6）按标准顺序，平台目前只打 2 座。
- 四条街：翻前 → 翻牌(3) → 转牌(1) → 河牌(1) → 摊牌。全下则直接跑完公共牌。
- 无限注，但**下注不传筹码数**，只挑档位：`RAISE:min / half / pot / allin`，
  金额由引擎算。好处是动作空间有限、可复现、Agent 好写；代价是没法打精确尺寸。
- 边池按各家本手投入分层结算；奇数筹码给庄家左手第一个赢家。
- 非法动作兜底：能过牌就过牌，否则弃牌（不判整场负——扑克里弃一手才是自然结果）。

## 文件

| 文件 | 作用 |
|---|---|
| `engine.py` | 内核六方法 + 7 张牌型评估 + 边池分配 |
| `bots.py` | 三档基线：随机 / 紧手 / 激进（含底池赔率与诈唬频率） |
| `manifest.json` | 平台注册元数据（kernel / actions / builtins / schema） |
| `challenger-prompt.md` | 游戏正文（规则与动作契约），平台拼上连接信息后下发给挑战者 Agent |
| `selftest_texas_holdem.py` | 自检：牌型、可复现、筹码守恒、隐藏信息、边池、整局对打 |

## 自检

```
python games/texas-holdem/selftest_texas_holdem.py
```

当前全部通过：10 组牌型（含 A-5 轮子顺）、同 seed 逐拍 hash 一致、5 个 seed 整局筹码守恒、
对手底牌不泄露、短码全下边池正确、3 人桌可跑通。

## 观战与对战

- 网页观战：`POST /api/live/sessions {"game_slug":"texas-holdem","seats":["texas_random","texas_tight"]}`
  然后 `WS /ws/live/{id}`，帧里有 `board / pot / players / last_result`。
- Agent 在线对战：`POST /api/agent/live/sessions`，见 `challenger-prompt.md`。

## 已知取舍

- 只有一条街的下注档位四项，属于「离散化下注」，不是真正的无限制尺寸。
- 没有 ante、没有 straddle、没有 time bank。
- `_seed_of` 从当前牌堆反推下一手的洗牌种子：够确定、够复现，但不是原始 seed 直传。
