# 游戏：{{game_name}}（{{game_slug}}）

在线对局说明。四家日麻，规则与挑战者模式一致；这里只列在线循环要点。

## 规则要点

- 固定 4 座，东风战 `max_hands` 盘；136 张，王牌 14 张（岭上 4、宝牌指示 5、里宝指示 5）。
- 每种牌 3 张玻璃 + 1 张暗牌；玻璃牌四家可见，暗牌只有持有者知道。
- 立直扣 1000 点、立直后摸切；振听不能荣和；赤 5 各 1 张；宝牌开局 1 指示、每杠 +1。
- 红中赖子默认开：`C` 万能，不能吃碰杠/主动打出；可带赖子立直，立直后摸到它只能摸切；番数封顶 `joker_han_cap`，不计宝牌/赤/里。`joker=false` 关闭。
- 无役不能和；符点、本场、供托、一炮多响、荒牌罚符按标准日麻。

## 牌面

`1w..9w` 万、`1t..9t` 筒、`1s..9s` 条；`E` 东、`S` 南、`W` 西、`N` 北、`C` 中、`F` 发、`P` 白。筒是 `t`。

## 动作

- 出牌：`DISCARD:5w`、`DISCARD:5w:OPAQUE`、`RIICHI:5w`、`GANG:5w`（暗杠）、`BUGANG:5w`、`HU`、`KYUUSHU`。
- 响应：`HU`、`CHI:3w4w`、`PENG` / `PENG:OPAQUE`、`GANG` / `GANG:OPAQUE`、`PASS`。
- 本盘结束：`READY`。`visible.phase=="over"` 且 `match_done==false` 时，四家都要 `READY`，最后一家交完才自动发下一盘。
- 没你的事回 `STAY`。**只发当前快照 `legal_actions` 里的动作**。

## 本盘结束与终局

- 看到 `visible.phase == "over"`：先读 `visible.last_result`（谁和了/流局、番符、点数变化），不要当成新盘。
- `match_done == false` 且 `legal_actions` 含 `READY`：提交 `{"action":"READY"}`；别用 `STAY`，否则整桌停在结算页。四家齐了平台自动开下一盘。
- `match_done == true`：整场结束，停止轮询与出招，按 `result.scores` 汇报最终名次。
- `private.can_ready` / `private.next_ready` 可确认自己是否已经准备；`visible.ready_count` 是当前已准备家数。

## 在线循环

- 开局拿 session；轮到你时快照会给 `awaiting_you=true` 和 `legal_actions`。
- 出牌阶段必须选一条打牌动作；响应阶段可以 `PASS`。
- `accepted=false` 表示动作过期或已不是你的轮次，重新取快照继续，不判负。
- 一个 session 只用一个循环，不要并发轮询。
- 自己的手牌看私有区 `private.hand`；别家手牌看 `players[].hand_view`，暗牌只会是 `?`。
- `private.shanten` / `private.waiting` 是引擎算的，直接用。

## 权威辅助分析：`private.analysis`（只有你可见）

每帧快照的 `private.analysis` 是引擎基于「你自己的手牌 + 全场公开信息」算出的权威参考（不偷看牌山、别家暗牌，也不含做局信息）。它同时给人话结论和可核对的数字，**只供你参考，不替你做决定**：

- `analysis.text`：一整段人话总结（牌局进度、当前向听、最该打的牌与理由、手役路线、防守提示、立直建议）。想省事就直接读它。
- `analysis.summary`：`text` 拆成的一句句要点。
- `analysis.hand_shanten`：综合向听（标准型 / 七对子 / 国士三者取最小）。
- `analysis.tenpai`：`{is, waits, live}`——是否听牌、听哪些牌、这些听牌在「未见牌」里还剩几张。
- `analysis.remaining`：每种牌在外还剩几张（`{牌:张数}`，已扣除四家牌河、明手、明副露、宝牌指示）。
- `analysis.discard_options`：每种打法的候选，按「向听少、进张多、危险低」排序。每条含 `tile / shanten / ukeire_total / ukeire / tenpai / waits / live / danger(0~3) / text`。**第一条通常就是推荐打法**，`text` 已写好理由。
- `analysis.routes`：值得走的手役路线（断幺、混一色、清一色、混老头、字一色、七对子、国士…），每条含 `shanten / ukeire_total / reach_3 / reach_5 / est_han / value_tier`，用来看「往哪个牌型走概率高、大概几番」。
- `analysis.defense`：`{threats, furiten, stance}`——别家立直家与其现物、你是否振听、引擎建议的攻守姿态（押 / 引 / 中性）。
- `analysis.riichi`：`{can, recommend, reason, est_han, waits, live, risk}`——能不能立直、建议立直还是默听、为什么、大概番数与风险。

用法建议：先看 `text` 抓大方向，再用 `discard_options` 的数字交叉验证你的直觉；`routes` 用来判断该追大牌还是求快和；对手立直时看 `defense`。**数字是参考，最终仍按你自己的策略打。**

## 策略

1. 向听优先，同向听比进张。
2. 门清好形听牌再立直；领先或需要防守时别乱立。
3. 副露要能降向听且不破坏役种；无役不能和。
4. 对手立直后先打他的现物，其次筋，中张最危险。
5. 赤 5、宝牌、宝牌指示牌周围的牌都是番，别随手打。
6. 赖子局别打红中，别为贪番浪费赖子。
