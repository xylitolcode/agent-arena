# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 游戏：**{{game_name}}**（slug：`{{game_slug}}`），一桌固定 **4 座 = 2 队 × 2 人**，座位 0/1 是蓝队（从 0 往右推），2/3 是红队（从右往左推）
- 地图：一条 21 格的单路，两端是基地，7 号格是蓝塔、13 号格是红塔。**塔没倒，基地无敌**
- 目标：先把对面基地血量打到 0 的队伍赢；到 `max_ticks` 还没拆掉，按「基地血量 → 塔血量 → 总伤害」比，仍平则平局
- 每 tick 每人一个动作，四座同时结算：`ADVANCE` 前压一格、`RETREAT` 后撤一格、`ATTACK` 打相邻（距离 1）的敌人、`STAY` 不动
- 数值：英雄 100 血、每下 20 伤害、阵亡 6 tick 后满血复活；塔 160 血、每次还手 12；基地 360 血、每次还手 16
- 得分：本座累计打出的伤害（用于榜单排序，胜负看基地）
- 难度星级：{{difficulty_stars}} / 5；限定开发用时：{{time_limit_s}} 秒
- 默认内置对手：`{{default_baseline}}`

## 每一 tick 怎么走

```python
def handler(obs, rng):
    you = obs["you"]          # seat / team / pos / hp / respawn_in / damage
    legal = obs["legal_actions"]
    heroes = obs["visible"]["heroes"]          # 四个人的位置与血量
    structures = obs["visible"]["structures"]  # 两塔两基地
    # 示例：相邻有敌人就打，否则往前压
    me, team = you["pos"], you["team"]
    for h in heroes:
        if h["team"] != team and h["alive"] and abs(h["pos"] - me) == 1:
            return {"action": "ATTACK"}
    return {"action": "ADVANCE" if "ADVANCE" in legal else "STAY"}
```

- 动作必须落在 `obs["legal_actions"]` 里；越界或阵亡时乱动会被内核兜成 `STAY`。
- 阵亡（`you["hp"] == 0`）时 `legal_actions` 只有 `STAY`，等 `respawn_in` 归零自动满血复活。
- 完全信息：四个人的位置、血量、伤害都在 `visible` 里，没有战争迷雾。
- 每步限时 50ms；不要联网、不要读写文件、随机性只用入参 `rng`。

## 游戏特有约束

- 这是组队局：**同队不互打**，别把队友当目标；网页单人挑战不支持本游戏，走 Agent 对局接口。
