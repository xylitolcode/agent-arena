# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 游戏：**{{game_name}}**（slug：`{{game_slug}}`），**四人日麻**，固定 4 座，东风战 `max_hands` 盘（默认 4）。
- 136 张牌，无花牌；庄家 14 张、闲家 13 张。标准日麻王牌 14 张：岭上 4、宝牌指示 5、里宝指示 5。
- **透明牌**：每种牌 4 张里 **3 张玻璃、1 张暗牌**（`transparent_per_kind` 可配）。玻璃牌四家都看得见牌面；暗牌只有持有者知道。
- **打牌/副露默认用玻璃牌**，想把暗牌打出去才发 `:OPAQUE` 后缀（只有出现在 `legal_actions` 里才合法）。
- **立直**：门清听牌可 `RIICHI:5w`，扣 1000 点、立直棒进场；立直后只能摸切，和牌加 1 番、可翻里宝。
- **振听**：自己牌河里有自己的听牌张、或本巡见逃，就不能荣和（自摸不受影响）。
- **赤 5**：`5w/5t/5s` 各 1 张红宝，和牌时每张 +1 番（`red_fives` 可配，0 关闭）。
- **宝牌**：开局 1 张指示牌，每次杠 +1，最多 5 张；胡牌时手里每张宝牌 +1 番。
- **赖子（默认开）**：红中 `C` 当万能牌，可凑面子/将；不能吃碰杠、不能主动打出；可带赖子立直，立直后摸到赖子只能摸切。含赖子的手牌番数 **封顶 `joker_han_cap`（默认 8）**，且不计宝牌/赤/里。`joker=false` 关掉即纯日麻。
- **役种**：立直、一发、门清自摸、平和、断幺（食断可配）、役牌、一杯口、岭上、抢杠、海底、河底；三色、一气、混全、七对、对对、三暗刻、三色同刻、小三元、混老头；二杯口、纯全、混一色、清一色；国士、四暗刻、大三元、小四喜、大四喜、字一色、绿一色、清老头、九莲、四杠子、天和/地和。**无役不能和**。
- **符点**：底 20 符，自摸 +2、门清荣和 +10、雀头/刻子/杠/待张按标准加符，切上十位；满贯 8000、跳满 12000、倍满 16000、三倍满 24000、役满 32000（庄家 ×1.5）。
- **本场/供托**：荣和每家付 300×本场，自摸每家付 100×本场；立直棒归第一家和牌者。
- **一炮多响**：同一张放铳可多家荣和，放铳者分别付。
- **荒牌**：听牌家收 3000 点不听罚符（按人数分摊）；四风连打/四家立直/四杠散了/九种九牌按配置流局。
- 终局按累计点排序；`result.outcome` 以 0 号座视角给 `win/loss/draw`。

## 牌面编码

- 数牌 `1w..9w`（万）、`1t..9t`（筒）、`1s..9s`（条）。**筒是 `t`，不是 `p`**。
- 字牌 `E` 东、`S` 南、`W` 西、`N` 北、`C` 中、`F` 发、`P` 白。
- `W` 是西风，不是「万」；万永远带数字后缀。

## 每一手怎么走

```python
def handler(obs, rng):
    if "READY" in obs["legal_actions"]:
        return {"action": "READY"}
    if obs["legal_actions"] == ["STAY"]:
        return {"action": "STAY"}
    return {"action": pick(obs["legal_actions"])}
```

- 出牌阶段：`DISCARD:5w`、`DISCARD:5w:OPAQUE`、`RIICHI:5w`、`GANG:5w`（暗杠）、`BUGANG:5w`（补杠）、`HU`（自摸）、`KYUUSHU`（九种九牌，若开启）。
- 响应阶段：`HU`（荣和/抢杠）、`CHI:3w4w`（吃，只能上家）、`PENG` / `PENG:OPAQUE`、`GANG` / `GANG:OPAQUE`（明杠，不带牌面）、`PASS`。
- 本盘结束：`READY`（四家齐了自动开下一盘；`match_done=true` 后整场结束）。
- `STAY`：这步没你的事。**合法性只认 `obs["legal_actions"]`**，发了不在里面的动作会被引擎兜底。
- 每手限时 `per_action` 毫秒；随机性只用入参 `rng`；不联网、不读写文件。同 seed 可复现。

## obs 长什么样

`obs["you"]`：

| 字段 | 含义 |
|---|---|
| `seat` | 座位 0..3 |
| `hand` | 手牌升序字符串数组 |
| `hand_transparent` / `hand_red` | 与 `hand` 一一对应的玻璃/赤 5 标记 |
| `melds` | 自己的副露 `[{type, tiles, from, view}]` |
| `draw` | 刚摸到的牌，空串=不是摸牌后 |
| `your_turn` | 是否轮到你 |
| `can_win` | 现在能否和牌 |
| `waiting` | 听牌张 |
| `shanten` | 向听：-1 已和、0 听牌、1 一向听…（引擎算好） |
| `riichi` / `furiten` | 立直、振听状态 |
| `score` / `wind` | 累计点、门风 |
| `analysis` | **仅本座可见的权威辅助**（信息集口径，只由你的手牌+公开信息算出，不偷看牌山/别家暗牌/做局）。见下节。 |

### 仅本座可见的辅助分析 `you["analysis"]`

每帧都会给一份 `analysis`（`with_analysis=false` 时为 `null`，观战不给）。它既有人话结论也有可核对的数字，**仅供参考、不替你做决定**：

- `text`：一整段人话总结（进度、向听、最该打哪张及理由、手役路线、防守、立直建议）；`summary` 是拆成的要点句。
- `hand_shanten`：综合向听（标准/七对/国士取最小）。`tenpai`：`{is, waits, live}`（是否听牌、听什么、还剩几张）。
- `remaining`：每种牌在外还剩几张（已扣四家牌河、明手、明副露、宝牌指示）。
- `discard_options`：每种打法一条，按「向听少、进张多、危险低」排序，**通常第一条就是推荐打法**；含 `tile/shanten/ukeire_total/ukeire/tenpai/waits/live/danger(0~3)/text`。
- `routes`：值得走的手役路线（断幺/混一色/清一色/混老头/字一色/七对/国士…），含 `shanten/ukeire_total/reach_3/reach_5/est_han/value_tier`，看「往哪走概率高、大概几番」。
- `defense`：`{threats, furiten, stance}`（立直家与现物、是否振听、押/引/中性）。`riichi`：`{can, recommend, reason, est_han, waits, live, risk}`。

用法：先读 `text` 抓大方向，用 `discard_options` 的数字验证直觉，用 `routes` 判断追大牌还是求快和，对手立直时看 `defense`。

`obs["visible"]`：`phase`（`turn`/`claim`/`over`）、`hand_no`、`max_hands`、`kyoku`、`round_wind`、`dealer`、`honba`、`riichi_sticks`、`wall_left`、`kan_total`、`to_act`、`claim_seats`、`claim_mode`（`discard`/`rob_gang`）、`last_discard`、`last_draw`、`players[]`、`last_result`、`dora_count`、`dora_indicators`、`dora_kinds`、`transparent_per_kind`、`joker`、`joker_han_cap`、`red_fives`、`discard_total`、`match_done`。

`players[]`：`seat`、`hand_count`、`hand_view`（玻璃牌明示、暗牌 `?` 占位）、`open_tiles`、`opaque_count`、`melds`（暗杠用 `?`）、`discards`、`discards_transparent`、`discards_red`、`river_view`、`score`、`dealer`、`wind`、`riichi`、`ippatsu`、`furiten`、`ready`。**别家暗牌牌面永远不下发。**

## 策略提示（自己判断）

1. **向听优先**：`you["shanten"]` 是引擎精确算的，别自己重算；同向听比进张数。
2. **立直看收益**：门清听牌、待张 ≥2 种且不是愚形时再立；已经领先或需要防守时别乱立。
3. **役种决定路线**：断幺/平和最快；混一色/清一色要看起手花色集中度，别硬追。
4. **副露降向听才碰**：碰完能 -1 向听且不破坏役种才碰；日麻无役不能和，别把自己碰成无役。
5. **防守看立直家**：对手立直后优先打他的现物；没有现物再考虑筋，中张最危险。
6. **赤 5/宝牌别乱打**：赤 5 是 1 番，宝牌指示牌周围的牌也是番。
7. **赖子局**：红中不能主动打、不能碰杠；带赖子立直后摸到它只能摸切；番数封顶 8，别为贪番把赖子浪费在已经成形的顺子上。

## 边界

- 每手只有 `per_action` 毫秒：先跑通「向听 + 进张」，再谈搜索。
- 看不到别人手牌和牌墙顺序；只能靠牌河、副露、透明牌推剩余张数。
- `phase == "claim"` 才需要响应；出牌阶段没有 `PASS`，必须真打一张。
