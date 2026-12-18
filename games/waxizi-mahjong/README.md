# 瓦西子麻将（透明牌推倒胡）

四人局、136 张牌，底子是广东推倒胡：**只能碰、杠、胡，不能吃**，红中赖子、骰子定庄、东南西北风位、按番计分、胡后买马、杠立即结算。叠加鹫巢（瓦西子）麻将的招牌机制：**每种牌 4 张里 3 张是玻璃透明牌、1 张是普通暗牌**。玻璃牌全桌可见，暗牌只有持有者知道牌面。

- slug：`waxizi-mahjong`
- 内核：`engine:WaxiziMahjong`（`engine.py`）
- 座位：固定 4 人
- 沙盘：`sandbox/index.js`（`arena.sandbox@1`）
- 设计稿：`docs/designs/waxizi-mahjong.md`

## 透明牌

- 洗牌后为每种牌随机挑 1 张副本设为暗牌，其余 3 张设为玻璃牌；同 seed 必然同一副牌同一标记。
- 透明标记绑定**物理牌副本**，跟牌走：打出、副露、摸进都不改变。
- **自己**：全部手牌看得见，玻璃牌在沙盘上是冷蓝高光。
- **别家**：手里的玻璃牌牌面 + 张数全场可见（`open_tiles` / `open_counts`）；暗牌只看到牌背和张数（`opaque_count`），牌面保密。每家还有一份合并好的公开视图 `hand_view`：明牌按系统牌序升序（万→筒→条→字），暗牌用 `?` 占位排在明牌之后。
- **牌河**：牌面公开，附带 `transparent` 角标（`discards_transparent` 与 `river_view`）。
- **观战 / 回放**：`spectate()` 给四家全明牌，玻璃标记保留。
- 胡牌、向听、番种判定只吃 `kind`，**完全不看透明标记**——引擎核心不用为透明牌重写。

## 规则（继承推倒胡的部分）

- 起手 13 张，庄家 14 张先打，逆时针推进。
- 骰子定庄；门风随庄走、圈风按盘次东→南→西→北；门风刻 / 圈风刻各 1 番，只认真牌。
- 出牌后其他三家可 **胡 > 杠 > 碰**，同类按下家顺序截胡（**头跳**，一炮多响只有最近的一家成立）。
- 杠三种：暗杠、补杠、明杠，一律从牌尾补一张；补杠可被抢杠胡。
- **杠立即结算**：明杠由被杠者付 1，暗杠 / 补杠三家各付 1，当场进分，单列 `gang_deltas`。
- 番数累加封顶 8 番，得分 `2^(番-1)`；自摸三家各付，点炮炮家独付；胡后买马（中马 +1、红中马 +2，三家各付）。
- 一局默认 4 盘；庄家胡连庄，否则庄位下移。

## 新增：70 张流局

- 全场累计打出 `discard_total` 张，达到 `discard_limit`（默认 70）**立即流局**：该张不进响应阶段，谁也碰不了胡不了。
- 碰后 / 杠后打出的那张也计数；杠本身不计数。与 `wall_reserve = 8` 流局取先到者。
- 流局不买马、无番分；默认开**未听罚分**：未听者各付 1 分给听家，余数给座位靠前的听家，零和。
- `config.discard_limit = 0` 关闭 70 张限制，只看牌墙。

## 动作词表

| 动作 | 含义 |
|---|---|
| `DISCARD:5w` | 打五万；优先打玻璃副本，把暗牌留在手里 |
| `DISCARD:5w:OPAQUE` | 显式打掉五万暗牌副本 |
| `PENG` / `GANG` | 碰 / 明杠，默认用玻璃副本副露 |
| `PENG:OPAQUE` / `GANG:OPAQUE` | 用暗牌副本副露（手牌全明，但兑现暗牌） |
| `GANG:5w` / `BUGANG:5w` | 暗杠 / 补杠 |
| `HU` / `PASS` / `STAY` | 胡 / 过 / 没轮到你 |

`config.meld_opaque = false` 可关掉副露的 `:OPAQUE` 后缀。合法性只认本次 `legal_actions`。

## 观察字段

- `you.hand_transparent`：与自己手牌一一对应的布尔数组；`you.opaque_count`：手里暗牌数。
- `visible.players[i].open_tiles` / `open_counts`：该家手里的玻璃牌（按系统牌序，含重复张）；`opaque_count`：暗牌张数，**不含牌面**。
- `visible.players[i].hand_view`：该家手牌的公开视图，长度等于 `hand_count`——`open_tiles` 在前，后面跟 `opaque_count` 个 `?`。按系统牌序（`1w..9w,1t..9t,1s..9s,E,S,W,N,C,F,P`）；暗牌牌面未知、不参与排序。**对自己座位也是公开视角**（自己的暗牌真牌面看 `you.hand` / `private.hand`）。
- `visible.players[i].melds[].view`：副露的公开视图，与 `tiles` / `transparent` 一一对应，暗牌副本显示 `?`。
- `visible.players[i].discards_transparent`：牌河每张牌是否是玻璃牌；`river_view` 把它合并成 `{tile, transparent}` 列表（牌河牌面始终公开）。
- `visible.last_draw`：别人摸到暗牌时 `tile=""`、`hidden=true`；自己与观战帧看到真实牌面。
- `visible.discard_total` / `discard_limit` / `last_liuju`：70 张进度与流局罚分明细。
- `last_result.liuju`：`{ready: [...], deltas: [...]}`；`last_result.gang_deltas`：本盘杠分。

座位视角永远拿不到别家暗牌 `kind`；只有 `spectate()` 全亮（观战帧 `players[].hand` 给全牌面，`hand_view` 仍保持公开视角）。

## 配置

| 键 | 默认 | 说明 |
|---|---|---|
| `transparent_per_kind` | `3` | 每种牌玻璃牌张数；设 1 即「4 张里 1 张透明」变体 |
| `discard_limit` | `70` | 全场出牌上限，0 关闭 |
| `liuju_noten_penalty` | `true` | 流局未听罚分 |
| `meld_opaque` | `true` | 允许 `:OPAQUE` 副露 |
| `dora` | `false` | 预留的原作宝牌开关，暂不参与计分 |
| `gang_score` / `buy_horse` / `horse_count` / `fan_cap` | `1` / `true` / `2` / `8` | 沿用推倒胡 |

## 内置 bot

- `waxizi_random`（easy）：合法动作随机，能胡就胡。
- `waxizi_balanced`（medium）：精确向听 + 进张，不防守。
- `waxizi_shanten`（hard）：牌效 + 番数期望 + 防守 + 鸣牌核算。

牌效内核沿用 `engine.shanten_counts`。相对广东包只改三处：把对手手里的玻璃牌从「未知张」里扣掉；同向听优先打玻璃牌、把暗牌留在手里；对手暗牌多时按未知威胁加分。低档 bot 不启用后两层。

## 校验

```bash
python games/waxizi-mahjong/selftest.py
```

自检覆盖：发牌不变量（136 张 / 同 seed 复现 / 每种 3+1）、胡牌与赖子、番种表、买马、杠分三种口径、透明牌防泄露、牌面公开视图（`hand_view` 排序与 `?` 占位、副露/牌河视图）、`:OPAQUE` 动作、70 张流局与未听罚分、头跳顺序、5 个 seed 的 bot 自对弈跑到终局。
