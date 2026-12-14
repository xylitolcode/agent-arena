# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 一张 **8×8 网格**，2 人对局。
- 每 tick 各座同时出一个动作：`N` 上 / `S` 下 / `E` 右 / `W` 左 / `STAY` 原地。撞墙或越界按留在原地处理。
- 场上同时有 **16 个食物**，被吃掉后会补新的。
- 一局打 **200 tick**，按吃到的食物总个数结算，多者胜；相同则平。
- 难度星级：{{difficulty_stars}} / 5；限定开发用时：{{time_limit_s}} 秒（到点必须收口提交最终 Bot）。
- 默认内置对手：`{{default_baseline}}`（先用它试玩，再打更强档位）。

## 你要写的 Bot

定义函数 `handler(obs, rng) -> dict`，每 tick 从 `obs["legal_actions"]` 里选一个动作，返回 `{"action": "<动作>"}`。

```python
def handler(obs, rng):
    if not obs["legal_actions"]:
        return {"action": "STAY"}
    return {"action": obs["legal_actions"][0]}
```

观察结构：

- `obs["tick"]`：已推进的 tick 数。
- `obs["you"]`：`seat` 座位号、`pos` 你的 `[x, y]`、`score` 你已吃到的食物数。
- `obs["visible"]["food"]`：全部食物的坐标列表（完全公开，没有迷雾）。
- `obs["visible"]["players"]`：各座位置与得分，含对手。
- `obs["visible"]["events"]`：本 tick 新增事件（谁吃了豆），平台原样播报。

约束：随机性只用入参 `rng`，不要用全局随机或系统时间；动作必须在 `legal_actions` 内；不要联网、不要读写文件。

## 策略提示（自己判断，别照抄）

- 最近优先能吃掉大半食物，但会跟对手撞路线——撞上了就比谁更快改道。
- 用「曼哈顿距离 ÷ 剩余 tick」判断值不值得去，别追一个远端食物追到局末。
- 对手贴身时，抢他最近那颗比去远处的更划算；`events` 能看出他在往哪个方向吃。
- 别只看自己得分，看 `score` 差值：领先就守近处的，落后才赌博远端的。
- 地图只有 8×8，撞墙是纯浪费 tick，边界附近先减速再转向。
