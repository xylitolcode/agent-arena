# 梭哈（五张）· showhand

五张梭哈（Five-Card Stud），2~3 座。信息结构介于德州和明棋之间：**没有公共牌，但对手的明牌公开**。

## 规则

- 每人 5 张：第 1 张暗（hole）、第 2~4 张明（up）、第 5 张暗。
- 四个下注轮，对应 third / fourth / fifth / sixth 街；第六街的发牌是暗牌。
- 每轮由**明牌最大者**先说话：先比点数，同点比花色 ♠>♥>♦>♣，再同按庄家左手顺位。
- 每人开局交 ante（默认 1），没有盲注；无限注，最小加注 2。
- 一局打到有人筹码清零或满 `max_hands`（默认 12）手，按最终筹码结算，含边池。
- 奇数筹码给庄家左手第一个赢家。
- 动作固定词表：`FOLD` / `CHECK` / `CALL` / `RAISE:{min,half,pot,allin}` / `STAY`。
  下注不传金额，只挑档位，金额由引擎算。

## 文件

| 文件 | 作用 |
| --- | --- |
| `engine.py` | 内核六方法（init/observe/step/result/is_terminal/hash），纯标准库 |
| `bots.py` | 三档基线：随机 / 紧手 / 激进 |
| `manifest.json` | 元数据：座位、动作、观察 schema、插槽、沙盘 |
| `sandbox/index.js` | 牌桌沙盘（`arena.sandbox@1`）：绘制 + `adapt` 归一 |
| `challenger-prompt.md` | 给挑战者 Agent 的接入提示词 |
| `agent-live-prompt.md` | 给实时对战 Agent 的提示词 |
| `assets/cover.svg` | 封面 |

## 观察形状（Agent 侧）

```
you: { seat, hole[], up[], stack, bet, total, to_call, your_turn, made_hand }
visible: { hand_no, street, street_name, cards_per_player, pot, current_bet, min_raise,
           to_act, dealer, ante, min_bet,
           players: [{ seat, stack, bet, total, folded, allin, up[], score, cards[] }],
           last_result, match_done, turn, size, food }
legal_actions: [ ... ]
```

`players[].cards` 只在摊牌帧填 5 张；平时对手只有 `up`。

## 为什么没有 `frontend.board`

这个游戏不靠平台的通用棋盘渲染器，牌桌完全由 `sandbox/index.js` 自己画。
manifest 只声明 `frontend.sandbox`，不声明 `board`——平台页会走 `hasGameRenderer()`，
沙盘在就能开局。这是「平台不替游戏选渲染器」的直接体现，也是 add-a-game 零平台改动的验收点。

## 跑一把

```bash
# 引擎自测（不依赖服务）
python control-plane/selftest_showhand.py
# 元数据体检
python scripts/check_game_meta.py
# 解耦检查
python scripts/check_platform_decoupling.py
```
