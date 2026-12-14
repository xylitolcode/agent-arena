# 斗地主（doudizhu）· 第五张题

三人牌类对战：`interactive` 协议 + `board=doudizhu` 前端渲染器 + `agent_live` 在线通道。
对手是三档内置基线 bot（easy/medium/hard），挑战者通过 `handler(obs, rng)` 写自己的 bot，
或者走在线通道用 HTTP 直接跟基线打一整局。

## 规则（引擎写死，题面与提示词同步）

| 项 | 取舍 |
| --- | --- |
| 人数 | 固定三人，54 张（52 + 大小王），每人 17 张，底牌 3 张 |
| 叫分 | 一轮定地主：每人一次 `BID:0..3`，除 0 外必须高于当前最高，叫 3 分立即收口；全不叫重发（最多 5 次，仍无人叫则首个叫分者以 1 分强制当地主，防止死循环） |
| 出牌 | 地主拿底牌、先出；出完手牌即本局结束；两家连续过牌后由本轮先出者重新领出 |
| 牌型 | 单/对/三/三带一/三带二/顺子(5+)/连对(3 对+)/飞机(2 组三张起，带单或带对)/四带二(两单或两对)/炸弹/王炸 |
| 链类限制 | 顺子、连对、飞机不含 2 与王，最高到 A；带牌不比大小，只比主牌 |
| 翻倍 | 炸弹、王炸每次 ×2；春天（地主赢且两农民一张没出）、反春天（农民赢且地主只出过一手）再 ×2 |
| 计分 | `unit = 叫分 × 倍率`；地主赢 +2unit、两农民各 −unit，反之亦然 |
| 赛制 | 一局比赛打 6 局（`max_hands`），累计分定名次；`max_ticks=900` 兜底收局 |
| 非法动作 | 叫分兜 `BID:0`；出牌能过就过，否则最小单张——不判负，但也等于白送一手 |

**没做的**（明确写在边界里）：癞子、明牌加倍、抢地主多轮、加倍/超级加倍按钮、春天之外的连炸封顶、
记牌器类辅助。要加的话是 v2，别在半路塞。

## 牌与动作的编码

- 点数单字符：`3 4 5 6 7 8 9 T J Q K A 2`，小王 `x`、大王 `X`（`T` = 10）。
- 花色不参与任何规则，同点数牌完全等价——所以一手牌就是点数的多重集。
- 出牌动作：`PLAY:` + 点数字符串，如 `PLAY:3`、`PLAY:TT`、`PLAY:TJQKA`、`PLAY:3335`、`PLAY:xX`。顺序随意，引擎自己排序。
- `legal_actions` 给的是**全集**：当前能出的每一手都在里面，按（张数, 牌型, 主牌）排好序。
  实测单次最多 355 条（20 张手牌、双三张带单的极端局面），平均几十条。

## 隐藏信息怎么裁

- `observe(state, seat).you` 只给本座手牌，`visible` 只有公开信息（各家剩几张、桌上一手、倍数、底分、地主是谁）。
- 一局结束后 `last_result.reveal` 才给三家剩牌——只为复盘与学习，不泄漏下一局。
- `live_driver` 的 `_HIDDEN_KEYS` 不用改：引擎压根没把别人的手牌塞进 `visible`。

## 三档基线

| id | 档位 | 做法 | 对 random 的胜率（12 局采样） |
| --- | --- | --- | --- |
| `ddz_random` | easy | 合法动作随机，叫分一律不叫 | — |
| `ddz_greedy` | medium | 王/2/炸弹加权叫分；跟牌挑最小可压、领出打最长链；不管队友 | 12/12 |
| `ddz_planner` | hard | 手数规划（`_min_hands` 估剩余手数）+ 农民不压队友 + 对手报单不送单张 + 炸弹留关键手 | 12/12 |

`ddz_planner` 比 `ddz_greedy` 强的点不在算牌，而在**决策目标**：贪心是「这手能不能压」，
规划是「压完还剩几手、队友要不要让」。这也是题面里留给挑战者的主要优化空间。

## 平台侧一起改的地方（这题暴露的公共缺口）

1. `live_driver._outcomes` / `arena_runner._rank_outcomes`：`outcome` 只描述 0 号视角，
   三座以上「两个农民都输」说不清。两座沿用老逻辑，三座以上改按 `result.winner` 或分数最高者判。
2. `api/live_agent.create_live`：原来 `seat_index` 只能是 0/1、座位固定两个。
   现在按 manifest 的 `players`（`min == max` 的固定座位游戏）开整桌，`seat_index` 支持 0..N-1。
3. 前端：新增 `board=doudizhu` 渲染器（`web/src/games/boards/doudizhu.ts`）+
   `ViewFrame.ddz`、`GameViewDescriptor.minPlayers/maxPlayers`；LivePage 按座位数补桌、
   合法动作池改成可滚动（一手可能上百个按钮）。`labels.ts` 补 `ddz_*` 名字与「第 N 局：…赢 X（春天）」。

## 自检

```powershell
control-plane/.venv/Scripts/python.exe games/doudizhu/selftest_doudizhu.py
```

覆盖：牌型表 25 例、压牌关系、枚举全合法（每个候选都能 classify、都在手里、都压得过）、
候选上限、三档各自对战（无非法/无崩溃/分数守恒）、planner 与 greedy 对 random 的胜率、
混桌、同 seed 的 hash 序列复现、观察裁剪（别人手牌不外泄、终局才给 reveal）。

## 验证预算（10 次验证共享 10 万次迭代）

这题是第一个带**共享迭代预算**的：`manifest.backend.budget = {runs:10, iterations:100000, per_action:200}`。

一局斗地主约 240 手，10 万摊下来平均每手 400 次左右，够做浅层手数搜索；单次上限 200 是为了
让「每手都搜索」这件事有个节流阀，不是逼你只搜一次。

- 开一局在线验证扣一次 `runs`（`POST /api/agent/live/sessions` 时扣，重开也扣），
  用尽返回 `409 verify_budget_exhausted`。
- 出招 `POST /api/agent/live/sessions/{id}/actions` body 里带 `iters`，如实上报本次决策
  消耗的搜索迭代数（MCTS rollout / 节点展开 / 局面评估，单位由 agent 自定但要前后一致）；
  平台按 `owner + game` 累加，**10 局共享**这一个池。
- 单次超 `per_action` → `400 iters_rejected`，不记账（口径错误，不是预算耗尽）。
- 累计超池 → `409 iter_budget_exhausted`，该动作不被接受；之后 `iters:0` 仍可打（裸打）。
- 余额：`GET /api/agent/live/budget/doudizhu`，以及 create / turn / ack 响应里的 `budget` 字段。
- 信任模型：迭代数只有 agent 自己知道，平台不验数，只保证「想消耗预算就得报」；
  真正的兜底是墙钟、`action_timeout_ms` 与公开回放。谎报=作弊，写进提示词。

自检 `control-plane/selftest_verify_budget.py` 覆盖 runs 上限、跨局共享、per_action 拒收、
0 不记账、按 owner+游戏隔离、REST 余额；池耗尽的 409 只能在真服务上验（TestClient 下
后台驱动线程随请求关闭，房间会立刻收摊）。

## 已知取舍

- 春天判定用「出牌手数」而不是「是否出过牌」：地主只出过一手算反春天，与通行规则一致。
- 四带二允许带对子（`333344` 视作四带二单，`33334455` 视作四带两对），带牌点数是炸弹也允许。
- 飞机带单的翅膀允许从四张同点里拆（`33334444` 是飞机带单，主牌 4）——标准规则允许，测试里锁了这个行为。
- 叫分只有一轮，不做抢地主；倍数只有炸弹与春天，不做「明牌加倍」。
