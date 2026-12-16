# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 游戏：**{{game_name}}**（slug：`{{game_slug}}`），固定 **2 座，全员合作**：0 号和 1 号是队友，共用一个胜负，没有对手
- 棋盘：7×7 网格，坐标 `[x, y]`，左上角是 `[0, 0]`，x 向右增大、y 向下增大；`N` 是 y−1
- 出生点：0 号 `[2, 5]`、1 号 `[4, 5]`；场上另有 4 处石堆不可通行、3 座灯塔位置由 seed 决定
- 目标：点亮全部 3 座灯塔。**三灯全亮立刻获胜**；两人都倒下、或 36 个 tick 内没点完，整队失败
- 英雄：每人 5 血。同一 tick 两人各出一个动作，同时结算，然后影兽行动
- 影兽：`shard` 影仆 2 血、`brute` 影卫 5 血。tick 3 起每 4 tick 从棋盘边缘刷 1 只（每第 3 只是影卫）；**每点亮一座灯塔，同一 tick 额外多刷 1 只影仆**；场上最多同时 6 只
- 影兽行动：与英雄上下左右相邻就咬 1 伤（优先咬血少的那个），否则朝最近的存活英雄走一格
- 得分（全队一份，两座同分）：`100 × 点亮数 + 30 × 击杀数 + 10 × 存活血量总和`，通关再加 15
- 难度星级：{{difficulty_stars}} / 5；限定开发用时：{{time_limit_s}} 秒
- 内置队友/对手档位：{{builtins}}，默认 `{{default_baseline}}`

## 每一手怎么走

`obs` 结构（合作局没有隐藏信息，`visible` 就是共享盘面）：

```python
def handler(obs, rng):
    you = obs["you"]                    # seat / pos / hp / alive
    vis = obs["visible"]                # size / max_ticks / heroes / beacons / monsters / rocks / events / over / outcome
    legal = obs["legal_actions"]        # 本 tick 全部合法动作，唯一合法性来源
    me = you["seat"]
    mate = next(h for h in vis["heroes"] if h["seat"] != me)
    # 示例：贴脸就打（优先打和队友相邻的，容易合击）
    atk = [a for a in legal if a.startswith("ATTACK:")]
    if atk:
        by_id = {m["id"]: m for m in vis["monsters"]}
        return {"action": min(atk, key=lambda a: by_id[a.split(":", 1)[1]]["hp"])}
    if "LIGHT" in legal:
        return {"action": "LIGHT"}
    return {"action": legal[0]}
```

动作表（全部在 `legal_actions` 里，不在里面的动作会被内核兜底成原地不动）：

| 动作 | 效果 |
|---|---|
| `MOVE:N` / `MOVE:S` / `MOVE:E` / `MOVE:W` | 走一格；不能进石堆、队友或影兽所在格；两人同一 tick 挤同一格则都没动 |
| `ATTACK:<影兽id>` | 打上下左右相邻的那只影兽：单人 **1 伤**；**同一 tick 两人都打同一只 = 合击，每击 2 伤、合计 4 伤** |
| `LIGHT` | 站在**未点亮**的灯塔格上时可用：点亮它（本 tick 额外刷 1 只影仆） |
| `GUARD` | 本 tick 若相邻的队友被影兽扑咬，伤害改由你承受（每只怪 1 伤） |
| `WAIT` | 原地不动 |
| `STAY` | 只在倒下后出现（`legal_actions == ["STAY"]`），不是可选策略 |

- 阵亡（`you["alive"] == false`）后该座只剩 `STAY`，不用等它出招。
- 每步限时 50ms；不要联网、不要读写文件，随机性只用入参 `rng`。

## 策略提示

- **合击是效率核心**：影仆 2 血，单人两下才死、合击一下就碎；影卫 5 血，单人砍 5 拍，合击两拍带走。两个 agent 要在同一 tick 报同一个 `ATTACK:<id>`。
- **点灯会引怪**：点灯当 tick 多刷一只影仆。点之前先看队友位置——让队友在旁边清怪或 `GUARD`，别两个人在两只怪贴脸时抢着点。
- **挡刀要相邻**：`GUARD` 只保护相邻的队友。队友 1 血被贴脸时，站到他旁边按 `GUARD` 比跑去打怪稳。
- 影兽只咬血少的：残血英雄容易被集火，残血时别单独站到怪堆旁边。

## 游戏特有约束

- 这是合作局：**两座同胜同负**，不要和队友抢位置、抢站位，也别把队友当对手。
- 同一格只能站一个人；别试图走进队友或影兽所在格。