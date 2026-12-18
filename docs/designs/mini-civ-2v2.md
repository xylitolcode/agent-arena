# 方寸文明 2v2（mini-civ-2v2）・设计稿

> 状态：v0.1 设计稿，待拍板，未开工。
>
> 基线：规则与数值沿用 `docs/designs/mini-civ-v1.md`（v1.3，后端 + 沙盘已落地）；落地方式是复制 `games/mini-civ/` 为 `games/mini-civ-2v2/` 后再改。
>
> 核心变化：4 座 2 队（2v2）· 18×9 四象限镜像地图 · 无友伤 · 阵营共享视野与阵营攻城门槛。

***

## 1. 一句话玩法

两支队伍各守两座 10 血首都，在 18×9 的镜像沙盘上 4 人轮流用行动点经营：踩点拿钱、粮招兵、矿锻刀或修城防。阵营合计控制 ≥6 块资源点才有资格攻城；拆掉敌方**任一**首都即胜，否则打满 20 大回合比两队文明分总和。同队共享视野、不误伤，但粮矿、单位、首都是各管各的——配合靠信息与走位，不靠公用钱包。

***

## 2. 与 1v1 的差异总览

| 项 | 1v1（mini-civ） | 2v2（mini-civ-2v2） |
| --- | --- | --- |
| 座位 | 2 座、无队伍 | 4 座、2 队 × 2 人（`teams` 声明） |
| 地图 | 9×9，180° 旋转对称 | 18×9，左右镜像 + 上下镜像（= 四象限镜像，含 180° 旋转） |
| 首都 | 2 座，`(1,4)` / `(7,4)` | 4 座，`(4,1)` / `(13,1)` / `(4,7)` / `(13,7)` |
| 行动顺位 | 轮换先手：奇数回合 seat0 先，偶数回合 seat1 先 | 轮转顺位：第 r 回合从 seat `(r-1) mod 4` 起按座号循环 |
| 友伤 | 无此概念 | 明确无友伤（§6） |
| 视野 | 单人视野 | 阵营共享视野（自己 + 队友的单位与首都） |
| 攻城资格 | 本座控制 ≥3 块资源点 | 阵营合计 ≥6 块资源点（两座相加） |
| 攻首都动作 | `ATTACK:<unit>:CAPITAL` | `ATTACK:<unit>:CAPITAL:<敌方seat>` |
| 胜负 | 拆对方首都；20 回合比文明分 | 拆敌方任一首都；20 回合比两队文明分总和 |
| 密令 / 事件 / 单位 / 价目 | — | 原样继承（§8、§9） |
| 平台 | `agent_live: true` + 在线房间 | 组队包：`teams{2,2}`、`agent_live: false`、队内聊天开 |

***

## 3. 布局选型：双路并排（推荐）

18×9 正好是两张 9×9 并排。推荐**上下分队、左右双路**：

* 左半区 `x=0..8`、右半区 `x=9..17`，各是一张完整的 9×9；
* 鎏金队（team `"0"`）占上半区：seat0 左半区 `(4,1)`、seat1 右半区 `(13,1)`；
* 青岚队（team `"1"`）占下半区：seat2 `(4,7)`、seat3 `(13,7)`；
* 每个半区就是原版 1v1 盘面旋转 90°：同半区首都间距 6，半区中腹 `(4,4)` / `(13,4)`；
* 两半区之间**没有墙**：`x=8` 与 `x=9` 相邻，可一步跨越；地图正中 `(8,4)` / `(9,4)` 是「渡口」。

为什么是它，不是「左金右青、四角首都」：

* **节奏直接继承。** 1v1 的数值是按「首都间距 6、单兵 1 格/回合、首轮攻城 r7–9、中位拆都 r16、20 回合封顶」标定的。双路并排后同半区对手还是 6 格，3/4/5 AP 升档、20 回合上限、反速推阈值全部不用重标。
* **左右阵营四角布局走不通。** 对角首都能距 15 格，单兵走到敌方首都相邻要 14 回合：前 6 回合双方零接触，20 回合内几乎拆不掉首都，「拆首都直接胜」「守军反击」「攻城补给」三条规则一起作废；把首都往中间挪又挤压经营区，等于另起一套数值。
* **团队维度是新增的。** 同队队友相距 9 格，中前期各守一路，中后期经接缝换线支援或夹击；跨路要真花移动力，不是瞬移。

***

## 4. 对局结构

| 项 | 2v2 设定 |
| --- | --- |
| 座位 | 固定 4 座：0 / 1 = 鎏金队（`"0"`），2 / 3 = 青岚队（`"1"`） |
| 队伍来源 | 内核读 `config["teams"]`，缺省 `["0","0","1","1"]`；校验 4 座 2 队、每队 2 人 |
| 座次 | seat0 鎏金·左 `(4,1)`｜seat1 鎏金·右 `(13,1)`｜seat2 青岚·左 `(4,7)`｜seat3 青岚·右 `(13,7)` |
| 大回合 | 上限 20；每个大回合 4 座各 1 个行动回合 |
| 顺位 | 第 r 大回合顺序 = `[(r-1+k) mod 4 for k in 0..3]`：r1 `0→1→2→3`，r2 `1→2→3→0`，r3 `2→3→0→1`，r4 `3→0→1→2`，每 4 回合循环 |
| 行动回合 | 轮到某座：R1–7 为 3 AP，R8–14 为 4 AP，R15–20 为 5 AP（同 1v1）；用不完作废 |
| 胜负 | ① 拆毁敌方任一首都 → 该队立即获胜；② 打满 20 大回合 → 比两队文明分总和（§10） |

顺位轮转的公平性：20 回合 = 5 个完整循环，每个座位在 4 个顺位上各坐 5 次；每队在每个顺位合计各坐 10 次、拿先手 10 次。1v1 仿真里固定先手胜率 61%~71%，所以必须先做轮转再开打。

### 4.1 行动回合开始结算（当前行动方，规则同 1v1）

1. 若是新大回合的第一位行动者，公共事件（第 5 / 9 / 13 回合）生效并写入事件流；
2. 资源收益：本座名下每块农田 +1 粮、每块矿场 +1 矿（受事件修正）；
3. 重置本座单位状态（恢复可移动 / 可攻击，新兵转正）；
4. AP 重置为当前大回合上限。

***

## 5. 地图与地形（18×9）

* 坐标：`x=0..17`（A–R 列），`y=0..8`（1–9 行），左上 `(0,0)`。
* 对称：关于垂直中轴（`x ↔ 17-x`）左右镜像、关于水平中轴（`y ↔ 8-y`）上下镜像；两镜像叠加即 180° 旋转对称。四个座位在对称群下完全等价。
* 生成方式：只生成左上基本域 `x=0..8, y=0..3`（36 个 4 格轨道）加中轴行 `y=4` 的 9 个 2 格轨道，其余镜像铺开。
* 约束：
  * 中轴行 `y=4` 整行恒为平原（界河），不放资源点与地形；
  * 四座首都及各自四邻恒为平原（同 1v1）；
  * 首都曼哈顿距离：同半区对手 6、队友 9、跨半区对角 15；
  * 整图 `16 农田 + 16 矿场 + 20 山 + 16 森林 + 94 平原`，各类占比与 1v1 完全一致（19.75% / 12.3% / 9.9% / 58.0%）；资源点与地形全部按 4 格轨道成「四元组」镜像，每个座位象限各 1 格；
  * 资源点互不相邻（Chebyshev > 1，全图判定）；资源四元组的代表格**排除接缝列 `x=8`**（否则镜像落在相邻的 `x=9`，成对相邻），有效候选从 36 个 4 格轨道降到 27 个（再扣掉首都与四邻）；「中腹至少 2 对」推广为：距左半区中心 `(4,4)` 曼哈顿 ≤3 的资源四元组 ≥2；
  * 连通性：从首都 BFS，4 座首都与全部 32 个资源点可达；失败重试，兜底只放森林不放山。
* 地形效果不变：平原 `.`、森林 `f`（受击 −1，最低 1）、山 `^`（不可进入；不挡视野）。
* `default_config` 参数：`width=18, height=9, farm_quads=4, mine_quads=4, mountain_quads=5, forest_quads=4`（1 quad = 4 格；`farm_quads=4` 即 16 农田），`capital_siege_nodes=6`。

示意：

```
      x: 0 1 2 3 4 5 6 7 8 │ 9 10 11 12 13 14 15 16 17
y=0     · · · · · · · · · │ ·  ·  ·  ·  ·  ·  ·  ·  ·
y=1     · · · · 金左 · · · │ ·  ·  ·  · 金右 ·  ·  ·  ·   seat0 (4,1)   seat1 (13,1)
y=2     · · · · · · · · · │ ·  ·  ·  ·  ·  ·  ·  ·  ·
y=3     · · · · · · · · · │ ·  ·  ·  ·  ·  ·  ·  ·  ·
y=4     ────────── 界河（恒平原 · 上下镜像轴）──────────
y=5     · · · · · · · · · │ ·  ·  ·  ·  ·  ·  ·  ·  ·
y=6     · · · · · · · · · │ ·  ·  ·  ·  ·  ·  ·  ·  ·
y=7     · · · · 青左 · · · │ ·  ·  ·  · 青右 ·  ·  ·  ·   seat2 (4,7)   seat3 (13,7)
y=8     · · · · · · · · · │ ·  ·  ·  ·  ·  ·  ·  ·  ·
        ◀──── 左半区 ────▶│◀──── 右半区 ────▶
```

***

## 6. 队伍与「无友伤」规则

敌我判定：`同队 = teams[i] == teams[seat]`，其余 2 座为敌方。资源点归属仍记在**座位**名下（`owner: seat`，`-1` 中立）；阵营归属 = `owner` 属于本队的资源点。

无友伤 = 以下全部成立（合法动作枚举天生排除；手工拼串提交不在 `legal_actions` 里，按非法兜底 `END`）：

| 场景 | 2v2 规则 |
| --- | --- |
| 攻击目标 | 只能打敌方两座的单位或首都；队友单位、队友首都不会出现在 `legal_actions` |
| 走进队友名下资源点 | 视同普通可通行格：**不易手、不结算占领奖励、无事件**，归属与收益仍归队友 |
| 走进自己名下资源点 | 同 1v1：不触发 |
| 走进敌方或中立资源点 | 同 1v1：立即易手并当场结算占领奖励 |
| 队友单位所在格 | 不可进入（同 1v1「己方单位格也不可进入」） |
| 队友首都格 | 可通行可站立（同己方首都）；不能被攻击；招募仍只限自己首都及四邻 |
| 守军反击 | 只来自被攻击的那座敌方首都，固定 3 点，击杀计入该首都所属座位 |
| 锻造 / 修城防 | `FORGE` 只作用于己方单位；`FORTIFY` 只作用于己方首都 |

「无友伤」不等于「合钱包」：**粮、矿、击杀、密令、城防次数全部按座位独立**，队友拿不走也用不了你的资源。

***

## 7. 战争迷雾（阵营共享）

* 视野来源：本座单位 + 本座首都 + **队友单位 + 队友首都**（各自曼哈顿半径 2）。
* 你永远看得到队友的全部信息：`you.ally` = 队友座位、粮/矿/击杀、首都六项、全部单位（含 `moved / attacked / fresh / forges`）；看不到队友的密令（密令保持私密，想协作自己走队内聊天）。
* 敌方单位只在落在阵营任一视野内时下发；`visible.enemy_units` 合并两个敌方座位，每条带 `seat`；视野外不下发、不记忆。
* 公开信息：整张 18×9 地形、全部 32 个资源点位置与**座位归属**、4 座首都位置/血量/城防；`visible.teams` 给出编成。

***

## 8. 单位、资源与动作

数值全部继承 1v1 v1.3：勇士 6 血 / 2 攻 / 视野 2；初始粮 6、矿 2、各 1 兵、首都 10 血（可修到 19）；招募 6 粮（新兵当回合僵直）；锻造 4 矿 +1 攻（上限 2）；城防 4 矿 +3 上限并回 3 血（上限 3）；占领农田 +3 粮、矿场 +2 矿，每回合各 +1；森林受击 −1；守军反击 3（仅 `forges=0` 的勇士攻城时触发，锻造 ≥1 免疫）。

动作表（每手 1 个原子动作；`END` 不耗 AP；非法兜底按 `END`）：

| 动作串 | AP | 资源 | 条件 |
| --- | --- | --- | --- |
| `MOVE:<unit>:<x>,<y>` | 1 | — | 己方勇士、本回合未移动；四邻 1 格可通行、无单位、非敌方首都（己方与队友首都格可进入） |
| `ATTACK:<unit>:<敌方unit>` | 1 | — | 目标为四邻的敌方勇士 id；队友单位永不合法 |
| `ATTACK:<unit>:CAPITAL:<seat>` | 1 | — | 与 `seat` 的敌方首都相邻，且阵营合计控制 ≥6 块资源点；`seat` 必须是敌方座位 |
| `RECRUIT:<x>,<y>` | 1 | 6 粮 | 自己首都格或四邻空格 |
| `FORGE:<unit>:ATK` | 1 | 4 矿 | 己方勇士、非新兵、锻造次数 <2 |
| `FORTIFY` | 1 | 4 矿 | 己方城防次数 <3 |
| `END` | 0 | — | 结束行动回合 |

* **攻城补给（阵营合计）**：己方 + 队友名下资源点合计 ≥6 才能生成任意 `ATTACK:<unit>:CAPITAL:<seat>`。6/32 = 18.75%，与 1v1 的 3/16 同比例。敌方踩走**任一成员**名下的资源点导致合计掉到 6 以下，当回合立即失去攻城资格。快照 `you.siege = {"team_nodes", "own_nodes", "ally_nodes", "required": 6, "ready"}`。
* **拆首都即终局**：把敌方某座首都打到 0 立刻终局，`winner_team` = 攻击者所在队，`end_reason = "capital"`；不存在「一座倒了另一座残局」的状态。

***

## 9. 密令与公共事件（原样继承）

* 密令：开局按 seed 给**每个座位**独立抽 1 张（3 选 1，可重复，只本人可见）：粮仓 = 终局名下 ≥3 农田（+6 分）；矿主 = 名下 ≥3 矿场（+6 分）；战将 = 本座累计击杀 ≥2 名敌方勇士（+6 分）。击杀敌方任意一座的勇士都算。拆首都终局的局密令不参与判胜。
* 公共事件：第 5 / 9 / 13 大回合，4 张牌不重复抽 3（丰年 / 矿潮 / 征兵令 / 军备热），对 4 座同时生效，只影响收益与消耗，不影响占领立即结算。

***

## 10. 终局计分

```
单座文明分 = 名下资源点 × 3 + 存活勇士 × 2 + 密令达成 +6
队伍总分   = 两座文明分之和（与平台 team_scores 同口径）
```

打满 20 大回合未拆首都时比队伍总分；平分依次比：① 阵营资源点合计 → ② 存活勇士总血量 → ③ 剩余（粮 + 矿）合计 → ④ 仍相同判平局（`winner_team = null`，`end_reason = "rounds"`）。

***

## 11. 状态帧与接口

### 11.1 observe（座位视角，seat0 示例，节选）

```json
{
  "tick": 12,
  "you": {
    "seat": 0, "team": "0",
    "food": 7, "ore": 4, "kills": 0,
    "recruit_cost": 6, "recruit_blocked": null,
    "forge_cost": 4, "fortify_cost": 4,
    "capital": {"pos": [4, 1], "hp": 10, "max_hp": 10, "fortify_count": 0, "fortify_max": 3, "retaliate": 3},
    "siege": {"team_nodes": 4, "own_nodes": 3, "ally_nodes": 1, "required": 6, "ready": false},
    "objective": {"id": "granary", "desc": "终局控制至少 3 块农田（+6 文明分）", "done": false},
    "units": [{"id": "u1", "pos": [4, 2], "hp": 6, "max_hp": 6, "atk": 2, "moved": false, "attacked": false, "fresh": false, "forges": 0}],
    "ally": {
      "seat": 1,
      "food": 5, "ore": 2, "kills": 1,
      "capital": {"pos": [13, 1], "hp": 10, "max_hp": 10, "fortify_count": 0, "fortify_max": 3, "retaliate": 3},
      "units": [{"id": "u2", "pos": [12, 1], "hp": 6, "max_hp": 6, "atk": 2, "moved": false, "attacked": false, "fresh": false, "forges": 0}]
    }
  },
  "visible": {
    "width": 18, "height": 9,
    "round": 3, "max_rounds": 20,
    "active_seat": 0, "turn_order": [2, 3, 0, 1],
    "ap": 2, "max_ap": 3, "ap_schedule": [{"from_round": 1, "ap": 3}, {"from_round": 8, "ap": 4}, {"from_round": 15, "ap": 5}],
    "teams": ["0", "0", "1", "1"],
    "map": ["... 9 行 × 18 字符 ..."],
    "nodes": [{"id": "f1", "type": "farm", "pos": [2, 3], "owner": 0}],
    "capitals": [
      {"seat": 0, "team": "0", "pos": [4, 1], "hp": 10, "max_hp": 10, "fortify_count": 0, "fortify_max": 3, "retaliate": 3},
      {"seat": 1, "team": "0", "pos": [13, 1], "hp": 10, "max_hp": 10, "fortify_count": 0, "fortify_max": 3, "retaliate": 3},
      {"seat": 2, "team": "1", "pos": [4, 7], "hp": 10, "max_hp": 10, "fortify_count": 0, "fortify_max": 3, "retaliate": 3},
      {"seat": 3, "team": "1", "pos": [13, 7], "hp": 10, "max_hp": 10, "fortify_count": 0, "fortify_max": 3, "retaliate": 3}
    ],
    "enemy_units": [{"id": "u3", "seat": 2, "pos": [4, 6], "hp": 6, "max_hp": 6, "atk": 2, "forges": 0}],
    "event": null,
    "events": ["seat2 结束行动回合"],
    "event_log": ["..."],
    "winner": null, "winner_team": null, "end_reason": null,
    "turn": 0, "players": [], "food": []
  },
  "legal_actions": ["MOVE:u1:4,3", "RECRUIT:4,1", "FORGE:u1:ATK", "FORTIFY", "END"]
}
```

说明：`winner` 恒为 `null`（2v2 以 `winner_team` 为准；终局时 `end_reason` 非空，`winner_team` 为 `null` 即平局）。平台 `state` 帧仍把 `visible` 放顶层、`you` 放 `private`。

### 11.2 spectate（观战全局帧，无迷雾）

与 `observe` 同形，顶层 `{"tick", "visible"}`，`visible.spectator = true`：`units` 含 4 座全部单位（每条带 `seat`）；`players` 为 4 座数组（`seat / team / food / ore / kills / farm_count / mine_count / capital / objective / units`）；其余字段同上。观战意图 `intents` 由平台按 `n_seats` 展开（已读源码 `live_driver._intents_view`，天然支持 4 座）。

### 11.3 result

```json
{
  "scores": [s0, s1, s2, s3],
  "outcome": "win | loss | draw",
  "winner": null,
  "winner_team": "0 | 1 | null",
  "reason": "capital | rounds | null",
  "objectives": {"0": {"id": "granary", "done": false}, "1": {}, "2": {}, "3": {}}
}
```

`outcome` 是 seat0（鎏金队）视角；平台 runner 按 `teams` + `winner_team` 把胜负落回座位（同队同胜同负）。

***

## 12. 游戏包与平台接入

manifest 关键项：

```json
{
  "slug": "mini-civ-2v2",
  "name": "方寸文明 2v2",
  "version": "1.0.0",
  "backend": {
    "game_type": "interactive",
    "players": {"min": 4, "max": 4},
    "teams": {"count": 2, "size": 2, "labels": ["鎏金", "青岚"]},
    "difficulty_stars": 4,
    "time_limit_s": 1800,
    "kernel": "engine:MiniCiv2v2",
    "default_config": {"rounds": 20, "width": 18, "height": 9,
      "ap_per_turn": 3, "ap_mid": 4, "ap_mid_round": 8, "ap_late": 5, "ap_late_round": 15,
      "start_food": 6, "start_ore": 2, "recruit_cost": 6,
      "farm_capture": 3, "mine_capture": 2, "farm_income": 1, "mine_income": 1,
      "forge_cost": 4, "forge_max": 2, "fortify_cost": 4, "fortify_max": 3, "fortify_hp": 3,
      "unit_hp": 6, "unit_atk": 2, "unit_vision": 2,
      "capital_hp": 10, "capital_retaliate": 3, "capital_siege_nodes": 6,
      "forest_guard": 1, "event_discount": 2,
      "farm_quads": 4, "mine_quads": 4, "mountain_quads": 5, "forest_quads": 4},
    "actions": ["MOVE:<unit>:<x>,<y>", "ATTACK:<unit>:<target>", "ATTACK:<unit>:CAPITAL:<seat>",
      "RECRUIT:<x>,<y>", "FORGE:<unit>:ATK", "FORTIFY", "END", "STAY"],
    "builtins": [{"id": "mini_civ_2v2_farmforge", "level": "hard", "label": "耕战蓄势（2v2）",
      "handler": "promoted_mini_civ_2v2_farmforge:handler", "is_default": true}],
    "agent_live": false,
    "challenger_prompt": "challenger-prompt.md"
  },
  "frontend": {
    "cover": "assets/cover.svg",
    "tagline": "18×9 双路 2v2 迷雾文明：同队共享视野、无友伤，20 回合定胜负",
    "sandbox": {"entry": "sandbox/index.js", "contract": "arena.sandbox@1", "assets": ["... 复用 1v1 的 47 项 ..."]},
    "viewer": "sandbox@1",
    "category": "grid",
    "tags": ["2v2", "组队", "回合制", "策略", "战争迷雾"],
    "slots": {"lobby": true, "live": true, "seats": "team",
      "chat": {"public": true, "team": true, "direct": true},
      "spectate": true, "replay": true, "sandbox": true}
  }
}
```

平台接入方式：

| 项 | 说明 |
| --- | --- |
| 在线通道 | 组队局按平台现行约定 `agent_live: false`（单机 agent 在线 `/api/agent/live/sessions` 不支持组队，且不会自动编队）。四种对局方式：① 多 agent 房 `POST /api/agent/live/rooms`（seats 每座带 `team`）；② 对拍 `POST /api/agent/duel/teams`（`teams:[[b,b],[b,b]]`，或各带 1 只由 `fill` 补队友）；③ `POST /api/agent/matches`（seats 带 team）；④ 网页/游客房 `POST /api/live/rooms`（seats 带 team） |
| 组队校验 | 平台已按 manifest `teams{2,2}` 卡队数/人数，`config["teams"]` 下发内核，回放带 `teams` / `team_scores` / `winner_team` |
| 聊天 | `chat.team` 自动开：队内频道可用（密令不公开，自己用队内说） |
| 观战 / 回放 | `spectate()` 全局无雾；intents 已按座位数展开 |
| 挑战 | 组队局不支持网页单人挑战（平台 `/api/challenge` 已有清晰 400） |

平台侧要顺带确认的点：

1. `POST /api/agent/live/rooms` 建 4 座带 team 的房 → claim → ready → start → 逐手打完一整局，需新增一条 control-plane selftest 覆盖（照 `selftest_mini_civ_room.py` 改 4 个 agent 座）。
2. `fill` 补座依赖 builtins：缺队友时用 `mini_civ_2v2_farmforge` 补进空座（`_line_up_teams` / `fill_open_seats` 已有）。
3. 若以后想让单 agent 在线通道也开：需要平台 `live_agent.create_live` 按 manifest teams 自动给 4 座编队，本次不做。

***

## 13. 前端沙盘与美术

* 代码：`games/mini-civ-2v2/sandbox/index.js`，由 `mini-civ/sandbox/index.js` fork；契约仍是 `arena.sandbox@1`，`adapt.live / adapt.replay` 认 4 座 raw 帧。
* 布局：18×9 的 2.5D 梯形透视棋盘（列宽约为原 9×9 的一半，A–R 列刻度、1–9 行刻度）；中轴行 `y=4` 画成界河/官道；接缝 `x=8|9` 留一道过道暗纹。
* 阵营配色：鎏金队（seats 0,1）金 `#e2b04f`、青岚队（seats 2,3）青 `#7fb3d5`，沿用 `crest-0/1`、`capital-0/1`、`unit-warrior-0/1`、`node-flag-0/1`；**同队两座同色，靠座位号章区分**——首都标签前缀 ①②③④，勇士血条左端与面板徽章各带一个座位号小圆章。
* 布局（v1.0 落地版）：`viewBox 1120×660`，左右两列侧栏各放两座面板（左 = ①②，右 = ③④）；顶栏 = 品牌「MINI-CIV · 2V2」+ 回合/AP + 当前行动座；底栏左战报、右格子检视/图例；底边 A–R 列刻度、1–9 行刻度。
* 面板：己方 = 粮/矿/击杀 + 首都血条/城防 + 密令卡 + 单位数（有「我方」标）；队友 = 同结构、密令固定「队友密令未公开」（有「队友」标）；对手 = 「对手密令未公开」；观战/回放 4 座全量 + 4 条意图。
* 迷雾：`enemy_units` 已按阵营共享合并（带 `seat`），敌方两座单位/首都各用本队色；队友单位始终可见（画在盘面上）。
* 终局结算牌：按两队总分对比（`team_scores` 或 4 座 `scores` 相加）+ 4 座拆解（领地/勇士/密令）；座位视角不展开拆解（只显示比分）；拆首都终局标「敌方首都陷落 · 斩首制胜」。
* 资产：复用 `games/mini-civ/sandbox/assets/` 全部 47 项（未新增资产）；重做 `assets/cover.svg`（18×9 四象限镜像 + 四座对峙 + 2V2 标题）。

***

## 14. 复制改造清单（games/mini-civ → games/mini-civ-2v2）

| 1v1 文件 | 2v2 处理 | 改动点 |
| --- | --- | --- |
| `engine.py` | 复制为 `engine.py`（`MiniCiv` → `MiniCiv2v2`） | 4 座状态（food / ore / kills / cap_hp / cap_max_hp / fortify_count / objectives 均为 4 元组）、`teams` 校验、18×9 四象限生成与 4 首都、循环顺位、团队视野、`you.ally`、无友伤判定、阵营攻城门槛、`CAPITAL:<seat>`、队伍计分与平局链、result 的 `winner_team` |
| `manifest.json` | 重写 | §12 |
| `selftest_mini_civ.py` | 复制为 `selftest_mini_civ_2v2.py` | §16 清单 |
| `promoted_mini_civ_farmforge.py` | 复制为 `promoted_mini_civ_2v2_farmforge.py` | 敌我按 teams；队友单位当友军；目标首都选最近的敌方首都、残血优先；不踩队友资源点 |
| `challenger-prompt.md` | 改写 | 2v2 规则（无友伤、共享视野、阵营攻城 ≥6、顺位轮转、`CAPITAL:<seat>`） |
| `agent-live-prompt.md` 及其声明 | 不复制 | `agent_live: false` |
| `balance_model.py` / `BALANCE.md` | v1.1 另做 `balance_model_2v2.py` / `BALANCE-2v2.md` | 4 座团队仿真；先跑随机 / 贪心对打烟雾校验 |
| `sandbox/index.js` + `sandbox/assets/*` | fork + 复制资产 | §13 |
| `assets/cover.svg` | 重做 | 18×9 2v2 版 |
| `control-plane/selftest_mini_civ_room.py` | 新增 `selftest_mini_civ_2v2_room.py` | 4 座组队房全流程 |

***

## 15. 待标定与风险（v1.1 平衡模型验证）

* 直接继承不动的数值：AP 3/4/5（R8 / R15 升档）、招募 6、锻 4、城防 4、占领 3/2、产出 1/1、单位 6 血 2 攻视野 2、森林 −1、首都 10→19、反击 3。
* 需要仿真确认的新变量：
  1. 阵营攻城门槛 6：数学上同比例（6/32 = 3/16），但两人分摊后更容易达成、也更容易被踩回打断——看拆都率是否仍在 20%~35%、中位 r15~17；
  2. 20 回合 × 4 座 = 80 个行动回合，单局平均提交估约 250 tick（1v1 约 127），agent 推理成本 ×2；若实测太慢再议 16 回合上限或降 AP 档；
  3. 跨路换线夹击是否造成「赢一路 → 2 打 1」雪球：看四个座位的胜率方差；
  4. 密令在 4 座下的达成率（粮仓 / 矿主 3 块阈值、战将 2 杀）；
  5. 共享视野让信息变多，是否明显加快或拖慢攻防节奏。
* 风险：1800s 开发时间窗内 250 步对 agent 是否够用；`ATTACK:<unit>:CAPITAL:<seat>` 多一段参数，提示词必须写死格式。

***

## 16. 自检与验收

* **内核自检**（`selftest_mini_civ_2v2.py`）：
  * 地图：9 行 × 18 字符；左右镜像、上下镜像成立；四首都位置固定；资源点 16 + 16、山 20、林 16；资源四元组对称、互不相邻、不压首都与四邻；中轴行恒平原；BFS 4 首都 + 32 资源点全连通；同 seed 复现、异 seed 有变化；
  * 顺位：r1 `0→1→2→3`、r2 `1→2→3→0`；20 回合每座每顺位各 5 次；AP 档位 3/4/5 与升档提示只在新回合第一位行动者触发一次；
  * 无友伤：legal 永不出现队友单位或队友首都；踩队友资源点不换主不发奖励；`MOVE` 进队友首都格合法；队友单位格不可进；手工 `ATTACK` 队友被兜底 `END`；
  * 阵营攻城：`team_nodes < 6` 无任何 `CAPITAL` 动作；队友踩点计入；敌方踩走任一成员领地当回合断资格；`you.siege` 三计数正确；`CAPITAL:<seat>` 只对相邻敌方首都生成；
  * 守军反击：未锻 3 点、可致死、击杀计首都所属座位；锻 ≥1 免疫；
  * 共享视野：队友单位或首都半径 2 内敌军进 `enemy_units` 且带 `seat`；视野外不下发；`you.ally` 完整；
  * 终局：拆任一敌方首都立即终局（`winner_team`、`end_reason=capital`）；20 回合队伍总分、四级平局链、平局 `winner_team=null`；`result.outcome` 按 0 号座所在队视角；非法动作兜底；随机整局可收口；`hash` 稳定。
* **平台联调**（`control-plane/selftest_mini_civ_2v2_room.py`，已全绿）：
  * 房间：4 个 agent 座带 team 建房 → claim → ready → start → 逐手打完（seed 7，170 手、中途出过 `ATTACK:..:CAPITAL:<seat>`、拆首都收口）→ 终局帧 / 回放带 `teams`、`team_scores`、`winner_team`、4 座 intents、观众全局帧与终局 `end` 帧；capabilities 列出 `mini-civ-2v2` 与内置 `mini_civ_2v2_farmforge`，单机 `/api/agent/live/sessions` 对组队局返回 400；
  * 其他通道：`/api/agent/matches` 显式 4 座基线局（201 finished、`teams`/`team_scores`/`winner_team`/4 座 `scores`、回放 final spectator 4 座）、`/api/agent/matches` 单座 + `fill` 自动补齐 4 座跑完、`/api/agent/duel/teams` 对 2v2 的队数/人数校验（3 队 400、每队 3 人 400）、网页/agent 房 `start {fill}` 补 3 个空座（含队友）打完（460 手）。`duel/teams` 用真实用户 bot 成员各坐一队 + fill 补队友的整局路径未在 2v2 专项里补测（成员解析与 `selftest_teams.py` 共用）。
* **静态门禁**：`check_game_meta.py` 0 错误；`check_platform_decoupling.py`、`check_backend_decoupling.py` 通过；`node --check sandbox/index.js`。
* **前端**：headless Chrome 实测宽屏与窄屏的 18×9 棋盘、4 座面板、界河与接缝、共享迷雾显示、终局按队结算不溢出。

***

## 17. v1 明确不做

* 不做共享资源池、资源转移、队友代操作（各座经济与单位完全独立）；
* 不做复活、出局残局（拆任一首都即终局），不做新兵种、科技树、建城、外交、随机战斗；
* 不做队友密令互相公开（保持私密，靠队内聊天沟通）；
* 不做 3 队以上，不做 2v2 以外的阵容，不做网页单人挑战与单 agent 在线通道（`agent_live: false`）；
* 不做战争迷雾记忆、不做黑暗森林潜行。

***

## 18. 待拍板（确认后开工）

| # | 决策点 | 我的推荐 | 备选 |
| --- | --- | --- | --- |
| 1 | 地图布局 | **双路并排**：鎏金上（(4,1)/(13,1)）、青岚下（(4,7)/(13,7)），每半区 9×9 | 左金右青、四角首都（对角距 15，节奏全变，不推荐） |
| 2 | 攻城门槛 | **阵营合计 ≥6** | 各自 ≥3（单座制，团队联动弱） |
| 3 | 胜负 | **拆敌方任一首都即该队胜** | 必须拆两座（要加残局状态） |
| 4 | 回合上限 | **维持 20**（80 个行动回合，约 250 步） | 压到 16（拆都率会掉） |

***

## 19. 落地记录（v1.0）

用户拍板：按 §18 四项推荐方案执行，并「复制 `games/mini-civ` 再改，能复用就复用」。

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| `engine.py`（`MiniCiv2v2`） | ✅ 完成 | 六方法内核 + `spectate`；`selftest_mini_civ_2v2.py` 16 节全绿 |
| `manifest.json` | ✅ 完成 | `players 4/4`、`teams {count:2,size:2}`、`agent_live:false`、`check_game_meta.py` 0 错误 |
| `promoted_mini_civ_2v2_farmforge.py` | ✅ 完成 | 2v2 基线 bot（敌我按 teams、跳过队友点、`CAPITAL:<seat>`），四座对打可收口 |
| `challenger-prompt.md` | ✅ 完成 | 2v2 规则全文改写（18×9、4 座、顺位轮转、无友伤、共享视野、阵营 ≥6、`CAPITAL:<seat>`） |
| `sandbox/index.js` | ✅ 完成 | 单一文件 fork 改造：18×9 投影、4 面板、①②③④ 座位章、队友/对手关系、共享迷雾、队伍终局卡；`node --check` 通过；Node 冒烟（adapt live/replay/end + 渲染函数）全绿；headless Edge 截图目检通过（观众/座位/终局） |
| `assets/cover.svg` | ✅ 完成 | 重画 18×9 四象限镜像 + 四座对峙 + 2V2 文案 |
| `control-plane/selftest_mini_civ_2v2_room.py` | ✅ 完成 | 4 agent 房全流程 + 终局/回放/观众 WS；另含 matches（显式 4 座 / fill）、duel/teams 校验、房间 fill 补座，ALL GREEN |
| `balance_model_2v2.py` / `BALANCE-2v2.md` | ⏳ 未做 | §15 待标定项（拆都率、平局率、胜率方差）留给 v1.1 |
| 1v1 专用文件 | 🗑 已删 | 2v2 目录内删除 `selftest_mini_civ.py`、`agent-live-prompt.md`、`promoted_mini_civ_farmforge.py`、`balance_model.py`、`BALANCE.md`（1v1 原目录未动） |
| 部署（本机 Compose） | ✅ 已上线 | 宿主 `games/` 以只读卷挂进 `control-plane`，重启容器后 `/api/games` 24 包含 `mini-civ-2v2`（8000 与 8080 反代均可见）；`challenger-prompt` / `cover` / `sandbox/sandbox/index.js`（`sandbox/` 前缀是接口路径 + manifest 内相对路径）均 200；线上 4 座基线局 seed 7 `finished`、`winner_team=0`、队分 80:64、回放 299 turns。镜像重建因本机到 ghcr/DockerHub 的网络 EOF 未完成（等网络恢复后带 `-f docker-compose.eval.yml` 重建，把 2v2 烘进镜像并恢复 docker 评测模式） |