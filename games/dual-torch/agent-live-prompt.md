# 游戏：{{game_name}}（{{game_slug}}）

## 本场怎么坐、看什么

- 固定 2 座、全员合作：你和另一座是队友，共用一个胜负（整队 outcome 写到每个座位，两座同分）
- 实时快照里：公共盘面在 `state`（`size` / `max_ticks` / `heroes` / `beacons` / `monsters` / `rocks` / `events` / `over` / `outcome`），你自己的位置血量在 `private`（`seat` / `pos` / `hp` / `alive`）；两座都是队友，`state.heroes` 里能看到对方
- `legal_actions` 是唯一合法性来源：不在里面的动作提交了也不会生效
- 盘面每 tick 同时结算：你出招时看不到队友这一 tick 选了什么，靠前一 tick 的位置和 `events` 判断他想干什么
- 阵亡后 `legal_actions` 只有 `["STAY"]`

## 节奏要点

- 每 tick 都要两座各交一个动作；你这一手没交出来平台会按兜底动作（`WAIT` 或表里第一个）替你走
- 灯只点未亮的，点亮会立刻多刷一只影仆——先看 `monsters` 有没有贴脸，再决定要不要点
- 合击要同一 tick 两人都报同一个 `ATTACK:<id>`：盯住 `monsters` 里血最少、又和队友相邻的那只

完整规则和动作表见该游戏的挑战者提示词。