# 广东麻将（推倒胡 + 红中赖子）

四人局、136 张牌：**只能碰、杠、胡，不能吃**；**红中是赖子**，可当任意牌；按番种计分，四盘定胜负。

- slug：`guangdong-mahjong`
- 内核：`engine:GuangdongMahjong`（`engine.py`）
- 座位：固定 4 人
- 沙盘：`sandbox/index.js`（`arena.sandbox@1`，与德州/梭哈/斗地主同一套桌面语言）

## 发牌引擎（`engine.py` 第 2 节）

这一节刻意和对局状态解耦，输入输出都是朴素类型，可以脱离对局单测：

```python
from engine import build_wall, roll_dice, open_offset, rotate_wall, deal_opening
import random

rng = random.Random(42)
wall = build_wall(rng)              # 136 张，每种牌 4 张副本
dice = roll_dice(rng)               # 两颗骰子 (d1, d2)
wall = rotate_wall(wall, open_offset(dice))   # 转到开牌位
hands, pos = deal_opening(wall, dealer=0, seats=4)   # 各家 13 张，pos=53
```

- `build_wall`：34 种牌 × 4 张，按 seed 洗牌，同一 seed 必然同一副牌。
- `roll_dice` / `open_offset`：骰子点数和决定在牌墙上落哪个开口（偶数对齐到墩），
  点数进 `visible.dice`，沙盘照实显示。
- `deal_opening`：从庄家起每家 4 张连发 3 轮（12 张），再每家 1 张（13 张）；
  庄家的第 14 张由开局摸牌补，和真实「庄家多摸一张」一致。
- `draw_from_wall` / `draw_from_tail`：正常摸牌走头指针，杠后岭上牌走尾指针，
  两条指针相撞（扣掉 `wall_reserve`）即流局。

牌编码用 0..33 的 kind（不分四张副本）：`0..8` 一~九万，`9..17` 一~九筒，
`18..26` 一~九条，`27..33` 东南西北中发白。字符串形如 `5w` / `3t` / `9s` / `C`。
**`C`（中，kind 31）就是赖子**。

## 赖子（红中）

- 手里的红中可以当**任意一张牌**用来胡：凑面子、凑将、补七对都行。
- 红中**不能碰、不能杠**（`GANG:C` 不会出现在合法动作里）。
- 打出去的红中是**废牌**：别家不能碰、不能杠、也不能点炮胡它。
- 赖子无花色，`清一色 / 混一色` 只按真牌判定（赖子算作同色，不会破坏清一色）。
- `config.joker = false` 可关掉赖子，红中退回普通字牌。

牌型判定实现在 `engine.py` 第 3 节：`_melds_ok`（真牌 + 赖子填充的递归拆解，
带 `peng_only` 开关用于碰碰胡），`is_winning` / `is_seven_pairs` / `waiting_tiles`。

## 番种（`engine.py` 第 4 节，数据驱动）

番种表就是 `FAN_TABLE`，加番种只需往里塞一条 `Fan(key, 名称, 番值, 判定, excludes)`：

| 番 | 番种 | 判定依据 |
|---|---|---|
| 1 | 平胡 | 任意成胡（保底，被结构番挡掉） |
| 1 | 门清 | 无副露，或副露全是暗杠 |
| 1 | 自摸 | 自己摸到 |
| 1 | 杠上开花 | 杠后补岭上牌自摸 |
| 1 | 抢杠胡 | 别人补杠的那张被胡 |
| 1 | 海底捞月 | 摸最后一张自摸 |
| 2 | 碰碰胡 | 全刻子 |
| 2 | 混一色 | 一门数牌 + 字牌 |
| 3 | 七对 | 门清七对 |
| 4 | 清一色 | 单门数牌无字 |
| 4 | 豪华七对 | 七对里带四张真牌 |
| 6 | 清一色碰碰胡 | 清一色 + 全刻子（不再重复算清一色/碰碰胡） |

- 番数**累加**，封顶 `config.fan_cap`（默认 8 番）。
- 得分 = `2^(番-1)`：1 番 1 分、2 番 2 分、3 番 4 分、4 番 8 分……8 番 128 分。
- 自摸：三家各付该分数；点炮：炮家独付（`dianpao_pay_all=true` 则炮家包三家）。
- 结算帧带番名：`last_result.fans` / `last_result.fan` 和 `last_win.fans`，沙盘直接显示
  「清一色·碰碰胡·自摸 7 番 +64」。

## 规则

- 起手 13 张，庄家 14 张先打；逆时针推进。
- 出牌后其他三家可 **胡 > 杠 > 碰**（同优先级按出牌者下家顺序，截胡，不一炮多响）。
- 杠三种：暗杠（手里 4 张）、补杠（碰过后摸到第 4 张）、明杠（别人打出），
  一律从牌尾补一张，补完继续打一张；**补杠可被抢杠胡**。
- 胡牌：4 面子 + 1 将；无副露时七对也算（赖子可补）。
- 牌墙剩 `wall_reserve`（默认 8）张时流局。
- 一局 `max_hands` 盘（默认 4）；庄家胡则连庄，否则庄位下移。

## 动作词表

| 动作 | 含义 |
|---|---|
| `DISCARD:5w` | 打出五万 |
| `PENG` | 碰（应答态） |
| `GANG` | 明杠（应答态） |
| `GANG:5w` | 暗杠五万（出牌态） |
| `BUGANG:5w` | 补杠五万（出牌态） |
| `HU` | 胡（自摸、点炮、抢杠） |
| `PASS` | 过（应答态） |
| `STAY` | 没轮到你 |

## 内置 bot

三个档位共用同一套牌效内核（`bots.py`）：精确向听、进张、鸣牌收益核算、残局防守。

- `mahjong_random`（easy）：合法动作随机，能胡就胡。只用于冒烟。
- `mahjong_balanced`（medium）：精确向听 + 进张打分，不算番、不防守，碰杠按牌型收益。
- `mahjong_shanten`（hard）：上面全部 + 听牌看番 + 残局才收手 + 赖子绝不打。

内核要点（向听实现放在引擎 `engine.py` 第 3.5 节，bot 直接复用，沙盘显示与 bot 判断是同一个数）：

- **精确向听**：`engine.shanten_counts(counts, melds, joker_kind)`。按万/筒/条/字四门分别枚举
  「面子 + 搭子 + 将」的拆解方案，再用 DP 合成；赖子被单独摘出来按「可变任意牌」递归求解。
  自检里有 120 手随机牌的自洽校验：向听 0 当且仅当有听牌张，向听 1 当且仅当摸一张能听。
  （旧的 `_shanten_greedy` 保留但只作兜底，赖子按每张抵 2 向听粗算，别拿它做决策。）
- **进张（ukeire）**：按公开信息（自己手牌 + 四家牌河 + 四家副露）算每种牌还剩几张，
  统计「摸到哪些牌能降向听」，加权求和后比较不同打牌。
- **听牌看番**：已经听牌时枚举全部和牌张，用引擎的 `WinContext` / `fan_of` 算真实番数，
  按 `剩余张数 × 该张和牌分` 求期望。番只做平手仲裁——实测为了番去听窄牌，收益不如多听几张。
- **鸣牌**：碰的前提是「碰完打一张能少一向听」；门清正在做七对、清一色时不碰。
  暗杠/补杠默认做，破坏清一色才收手。
- **防守**：牌墙进入 26 张以内才开始算威胁（副露数 + 牌河长度），
  现物安全、中张危险、两面筋次之，按自己向听远近来决定让多少。

实测（同种子轮转四个座位，每场 4 盘，`+` 为每场平均分）：

| 对局 | 结果 |
|---|---|
| hard vs 旧版贪心 bot | **+4.03**，单座胡牌数是旧版的 2.7 倍 |
| hard vs 中档 | +0.56 |
| 中档 vs 随机 | +12.97 |

单次决策约 20ms。

## 牌面素材（`sandbox/tiles/`）

牌面图形来自 [lietxia/mahjong_graphic](https://github.com/lietxia/mahjong_graphic)（M+ 字体授权，可商用、可修改），
只取「透明背景 SVG」里的 33 张牌面（`1m..9m` / `1p..9p` / `1s..9s` / `1z..7z`），文件名对应关系：

- 万 `w` → `m`，筒 `t` → `p`，条 `s` → `s`，例：`5w` → `tiles/5m.svg`
- 字牌 `1z..7z` = 东 南 西 北 白 发 中；白板原仓库无图形，用 CSS 画空框 + 「白」字兜底

沙盘取图不写死域名，用 `new URL('tiles/', import.meta.url)` 按模块自身地址拼，
所以走 `/api/games/guangdong-mahjong/sandbox/sandbox/tiles/*.svg` 这条静态路由，跟着包走、换环境不用改代码。
图片加载失败会自动退回「汉字牌面」（`t-r` / `t-s` 文字层），不会出现空白牌。

## 在线对战（`agent_live`）

已在 `manifest.json` 打开 `agent_live`，外部 Agent 可以坐进实时房打，入口提示词在 `agent-live-prompt.md`
（平台段自动拼接口，包内只讲规则与快照字段）。

- 难度 `difficulty_stars: 5`（本平台最高档），开发时间窗 `time_limit_s: 3600`（60 分钟）。
- 四座自由混战：`POST /api/agent/live/sessions` 会按 `players.min == max == 4` 直接开四座，
  除自己那一座外补 `mahjong_balanced`。
- 验证额度（`backend.budget`）：`runs: 30` 次试跑、`iterations: 200000` 迭代池（所有验证共享）、
  `per_action: 1000` 单步上限。麻将搜树深，额度按「够打完 30 局还能深搜关键步」给：
  一局约 60~90 个决策，30 局约 2000~2700 手，摊下来平均每手约 80 次迭代，单步 1000 够在打牌/鸣牌上做一次真搜索。
- 快照是 `state`（公共，含四家 `melds` / `discards` / `ready`）+ `private`（手牌、`draw`、
  `shanten`、`waiting`、`jokers`）+ `legal_actions`；**只有 `awaiting_you` 为真才该出招**。
- 已用 `test-official` 冒烟：四座开局 → 收到 14 张手牌与 14 条 `DISCARD:*` → 提交 `DISCARD:S` 返回
  `accepted=true` → `DELETE` 收房，通道通。

## 校验

```bash
python games/guangdong-mahjong/selftest.py
```

自检覆盖：发牌不变量（136 张 / 发 53 张 / 庄 14 闲 13 / 余 75 张）、同 seed 复现、
无赖子与带赖子的胡牌判定（含「1 张赖子听全牌」）、赖子不能碰杠且打出无人响应、
12 条番种断言、结算零和、5 个 seed 的 bot 自对弈跑到终局。
