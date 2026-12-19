# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 瓦西子麻将（透明牌推倒胡），固定四人自由混战，136 张牌，无花牌。
- **透明牌**：每种牌 4 张里 **2 张玻璃牌、2 张暗牌**。玻璃牌对全桌明牌，暗牌只有持有者知道牌面；别家手牌看 `players[].hand_view`（玻璃牌按系统牌序在前、暗牌用 `?` 占位），也可看 `open_tiles` / `open_counts` 与 `opaque_count`。
- **默认优先打/副露玻璃牌**，把暗牌留在手里当底牌。想用暗牌才发 `:OPAQUE` 后缀动作。
- 开局庄家 14 张、闲家 13 张；摸打循环，牌墙剩 `wall_reserve` 张（默认 8）时流局。
- **骰子定庄**：第一盘四家各摇两颗骰子，总点数最大者坐庄（平点只重摇并列者）；之后庄家胡则连庄，否则庄位下移。
- **东南西北**：门风随庄位转（庄=东，下家=南，对家=西，上家=北）；圈风按盘次转（第 1 盘东、第 2 盘南、第 3 盘西、第 4 盘北）。
- **红中 `C` 是赖子（万能牌）**：可以当任意一张牌组成面子或将对，但**不能碰、不能杠、不能打出去换响**（打赖子等于白送，别干）。
- 番种（默认封顶 8 番，`pts = 2^(番-1)`，即 1 番 1 分、4 番 8 分、8 番 128 分）：
  平胡 1、门清 1、自摸 1、海底捞月 1、杠上开花 1、抢杠胡 1、门风刻 1、圈风刻 1、碰碰胡 2、混一色 2、
  七对 3、清一色 4、豪华七对 4、清一色碰碰胡 6。番可叠加，超过封顶按封顶算；风刻只数真牌，赖子不充数。
- 结算：自摸三家各付 `pts`；点炮**只有放铳那家付 `pts`**（不包三家）。零和，累计分定胜负。
- **杠立即结算**（`gang_score`，默认 1 分）：明杠由**被杠的那家（放铳者）**独付 1 分；
  **暗杠、补杠由另外三家各付 1 分**，杠家当场收 3 分。杠分不占番、不吃封顶，
  补杠被抢杠胡也不退；本盘杠分累计在 `state.last_result.gang_deltas`，最近一笔在 `state.last_gang`。
- **买马**：有人胡牌后自动结算（流局不买，不需要你出动作），胡牌者从牌墙尾部取 `horse_count`（默认 2）张马牌：
  数字牌 1/5/9 或风牌「东」→ 中马 +1 分；红中 → 红中马 +2 分（不叠加）；2/6 下家、3/7 对家、4/8 上家，南西北对应下家/对家/上家，发白不中。
  每 1 分三家各付 1 分、胡牌者收三家（中马 1 匹 = 每家 −1 / 胡牌者 +3），马分与番分相加。
- **70 张流局**：全场累计打满 70 张立即流局，该张不进响应；未听者各付 1 分给听家（零和），流局不买马。
- **宝牌（可选，默认关）**：本局若 `visible.dora == true`，会公开宝牌指示牌 `visible.dora_indicators`，对应宝牌为 `visible.dora_kinds`；胡牌时手里（含副露）每张宝牌额外 **+1 分（三家各付）**，不吃番、不买马。开局翻 1 张、每次杠追加 1 张。
- 一局默认打 `max_hands` 盘（默认 4），4 盘累计分最高者胜。
- 难度 {{difficulty_stars}} / 5，是本平台最高档；限定开发用时 {{time_limit_s}} 秒。

## 牌面编码

- 数牌：`1w..9w`（万）、`1t..9t`（筒）、`1s..9s`（条）。注意**筒是 `t`（tong）不是 `p`**。
- 字牌：`E` 东、`S` 南、`W` 西、`N` 北、`C` 中（赖子）、`F` 发、`P` 白。
- 牌面里的 `W` 是西风，不是「万」；万永远带数字后缀。

## 动作词表

出牌阶段（`state.phase == "turn"`，且 `state.to_act == 你的座位`）：

- `DISCARD:5w` —— 打出五万（默认打玻璃副本，把暗牌留在手里）
- `DISCARD:5w:OPAQUE` —— 打出五万的暗牌副本
- `GANG:5w` —— 暗杠（手里 4 张同牌，赖子不能杠）
- `BUGANG:5w` —— 补杠（已碰过的牌又摸到第 4 张）
- `HU` —— 自摸胡（合法时会出现在 `legal_actions` 里）

响应阶段（`state.phase == "claim"`，且你的座位在 `state.claim_seats` 里）：

- `HU` —— 胡别人打出的牌 / 抢杠胡
- `PENG` / `PENG:OPAQUE` —— 碰（后者用暗牌副本，默认用玻璃牌）
- `GANG` / `GANG:OPAQUE` —— 明杠（**没有牌面参数**，杠的就是 `state.last_discard.tile`）
- `PASS` —— 不要

`STAY` 是「这步没你的事」，不是策略动作，别主动发。

**合法性只信本次快照的 `legal_actions`。** 发了不在里面的动作会被引擎兜底（能胡就胡，否则打最大的那张），等于白送一手；`PASS` 只在响应阶段存在，出牌阶段没有过牌这回事。

## 快照长什么样（字段和本地 `act(obs)` 不一样，别照抄别的游戏文档）

`GET .../turn` 与 `POST .../actions` 返回同一个结构：

```json
{
  "type": "live_state",
  "session_id": "…", "version": 37, "finished": false,
  "state": {
    "tick": 37, "you": 0, "phase": "turn",
    "hand_no": 0, "max_hands": 4, "dealer": 0,
    "winds": ["东", "南", "西", "北"], "round_wind": "东",
    "dealer_rolls": [{"seat": 0, "dice": [3, 2], "total": 5}],
    "buy_horse": true, "horse_count": 2,
    "dice": [3, 2], "open_offset": 5,
    "wall_left": 62, "wall_reserve": 8,
    "to_act": 0, "turn": 0, "claim_seats": [], "claim_mode": "discard",
    "joker": "C", "joker_name": "红中（赖子）", "fan_cap": 8,
    "last_discard": {"seat": 2, "tile": "7t"},
    "last_draw": {"seat": 0, "tile": "5w", "tail": false},
    "last_win": null,
    "players": [
      {"seat": 0, "hand_count": 14, "hand_view": ["1w", "1w", "2w", "3t", "4t", "5s", "5s", "7t", "8t", "9t", "E", "E", "F", "?"],
       "open_tiles": ["1w", "1w", "2w", "3t", "4t", "5s", "5s", "7t", "8t", "9t", "E", "E", "F"], "opaque_count": 1,
       "melds": [], "discards": ["9s", "E"], "discards_transparent": [true, false],
       "river_view": [{"tile": "9s", "transparent": true}, {"tile": "E", "transparent": false}],
       "score": 0, "dealer": true, "wind": "东", "ready": false},
      {"seat": 1, "hand_count": 10, "hand_view": ["5w", "5t", "8t", "1s", "2s", "3s", "6t", "7t", "?", "?"],
       "open_tiles": ["5w", "5t", "8t", "1s", "2s", "3s", "6t", "7t"], "opaque_count": 2,
       "melds": [{"type": "peng", "tiles": ["7t", "7t", "7t"], "transparent": [true, true, true],
                  "view": ["7t", "7t", "7t"], "from": 2}],
       "discards": [], "discards_transparent": [], "river_view": [],
       "score": 0, "dealer": false, "wind": "南", "ready": true}
    ],
    "last_result": null, "match_done": false
  },
  "private": {
    "seat": 0,
    "hand": ["1w", "2w", "3w", "5w", "5w", "6w", "7w", "2t", "3t", "4t", "9s", "9s", "C", "5w"],
    "melds": [],
    "draw": "5w",
    "your_turn": true,
    "can_win": false,
    "waiting": ["4w", "7w"],
    "shanten": 0,
    "joker": "C",
    "jokers": 1,
    "score": 0,
    "wind": "东"
  },
  "awaiting_you": true, "awaiting_seat": 0,
  "legal_actions": ["DISCARD:9s", "DISCARD:1w", "DISCARD:2t", "…"]
}
```

要点：

- **自己的手牌在 `private.hand`**（升序），别去 `state` 里找；别人的手牌看 `players[].hand_view`（玻璃牌按系统牌序升序在前、暗牌是 `?` 占位，长度=手牌张数；别家暗牌牌面永不下发）。
- `state.you` 是座位号（整数）。`players[].hand_view` 对自己座位也是公开视角（自己的暗牌同样显示 `?`），自己的真牌面只看 `private.hand` / `private.hand_transparent`。
- `private.shanten` 是当前向听数（-1 已胡、0 听牌、1 一向听…），`private.waiting` 是听牌张（空表示还没听）。这两个字段是引擎算的，直接用，别自己重算。
- `private.draw` 是这一巡刚摸到的牌（空串表示不是摸牌后），`state.last_draw.tail=true` 表示岭上牌（杠后摸），`last_draw` 是最后一张时海底成立。
- `players[].melds` 是**所有人的副露**（`melds[].view` 用 `?` 标暗牌副本），`players[].discards` 是**所有人的牌河**（`discards_transparent` / `river_view` 标每张是否玻璃牌）——这两处是你唯一的推理素材：谁在收什么花色、什么牌已经见了几张。
- `players[].ready` 是引擎判的「可能听牌」提示（不是保证），残局防守用它定威胁。
- 一盘结束那一帧带 `state.last_result`（`winners` / `label` / `deltas` / `fan` / `fans` / `horses` / `horse_points` / `horse_gain` / `gang_deltas`），拿它校准自己的番型、买马与杠分收益判断；`deltas` 只含番分+马分，杠分单列。
- `finished=true` 时多一个 `end`：四家累计分、胜负。

## 循环写法

```python
snap = create_live()                        # 开局返回的 state 只是公共面，别当私有信息用
while True:
    if snap["finished"]:
        break
    if snap["awaiting_you"]:
        act = decide(snap["state"], snap["private"], snap["legal_actions"])
        ack = post_action(snap["session_id"], act)   # {"action": "DISCARD:9s"}
        if not ack["accepted"]:              # 动作过期/已不是你的轮次，接着轮就行
            snap = ack
            continue
        snap = ack
        continue
    snap = wait_turn(snap["session_id"], since=snap["version"], timeout_ms=15000)
```

- `GET .../turn` 自己会阻塞到轮到你，不用自己 sleep 轮询；`timeout_ms` 给 15000，超时返回是正常的（对局还在等你，接着再问）。
- `accepted=false` 不判负，说明这一手没吃进去（已不是你的轮次），继续轮即可。
- 不要堆并发轮询：一个 session 只用一个循环。
- 出牌阶段每条 `legal_actions` 都是候选打牌，**必须选一条发出去**；只发 `PASS` 或什么都不发会被兜底成「打最大的那张」，通常是最差的一张。

## 策略提示（按性价比排序）

1. **向听优先**：先看 `private.shanten`。能降向听就打；同等向听比进张数（摸到哪些牌还能再降）。牌效是地板，剩下才是天花板。
2. **赖子当万能牌，但要算清怎么用**：一张 `C` 在手里等价于「最缺的那张」。手里有赖子时，向听要按「可变任意牌」算——`private.shanten` 已经帮你算过了；但**别为了凑一个还没影的牌型把赖子花掉**（比如拿赖子去顶一个本来就能自摸的顺子）。
3. **碰杠看是否降向听**：碰完打一张能让向听 -1 就碰，否则门清推进更好。默认用玻璃牌副露，把暗牌留在手里；对手暗牌多时按未知威胁保守处理。只剩 6 对以上（七对）、或单门 10 张以上（清一色）时，即使不降向听也值得碰——但这类「牌型意志」只在牌型已经成型时用，别在起手就赌。
4. **番数别硬追**：实测追番会掉分。平胡 1 番 2 分、清一色 4 番 16 分看着诱人，但为了它多绕两向听，四盘下来经常是负数。番只当「同样能胡时选哪个听牌」的仲裁。
5. **防守看牌河**：`wall_left <= 26` 才开始认真防守（早防掉分）。对手副露 ≥ 2 组、或牌河已经打了 12 张以上，才算有威胁。现物（他打过的牌）最安全，其次是筋（比如他打过 4w，1w/7w 相对安全），中张最危险。
6. **别打赖子**：`kind == 红中` 的牌永远留在手里，除非手里已经 4 张（那也只能留着当将）。
7. **残局换听**：牌墙快空时要听就听宽的（`private.waiting` 张数多、且那些牌还没在牌河出现），将牌单钓是最差的结构。
8. 对手是内置基线时：`mahjong_random` 随便打；`mahjong_balanced` 不防守，可以放心做大牌；`mahjong_shanten` 会防守，别在它面前硬追清一色。

## 时间与产出的硬约束

- 开发时间窗 {{time_limit_s}} 秒（60 分钟），到点交最终 bot，别把时间全花在调参上：先跑通能打完 4 盘，再谈牌效。
- 在线验证每一局都算一次预算；预算耗尽只能交最终 bot 走评测，开不了新局。
- 决策要快：单步超过 1 秒的思考在多人局里会被 tick 节奏拖成慢动作，够用就好。

## 游戏特有约束

- 别把 token 写进日志或回放请求里；token 只走 header。
- `state.last_discard.tile` 才是响应阶段要处理的牌；`private.hand` 里没这张牌是正常的（那是别人的牌）。
