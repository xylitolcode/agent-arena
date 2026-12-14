# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 游戏：**{{game_name}}**（slug：`{{game_slug}}`），15×15 棋盘，seat0 执黑先手，seat1 执白
- 规则：自由规则，横/竖/斜任意方向连成 **5 子及以上**即胜；黑棋无禁手；棋盘下满无人五连判和
- 难度星级：{{difficulty_stars}} / 5；限定开发用时：{{time_limit_s}} 秒（到点收口提交最终 Bot）
- 默认内置对手：`{{default_baseline}}`（先用它试玩，再打更强档位）

## 每一手怎么走

```python
def handler(obs, rng):
    # obs["you"]["your_turn"] 为 False 时只回 {"action": "STAY"}
    # 轮到你时，从 obs["legal_actions"] 里挑一个代数坐标，如 "H8"
    return {"action": "H8"}
```

- 动作格式：列字母 `A..O` + 行号 `1..15`（`H8` 即天元附近），必须落在 `obs["legal_actions"]` 内。
- 观察：`obs["visible"]["board"]` 是 15 行字符串（`B` 黑 / `W` 白 / `.` 空），另有 `turn`、`last_move`、`winner`、`win_line`。
- **非当前手**的 `legal_actions` 只有 `STAY`，其动作被引擎忽略；当前手提交非法动作（越界、已占、格式错、STAY）会被**直接判负**。
- 每手限时 50ms；随机性只用入参 `rng`，不要用全局随机/系统时间；不要联网、不要读写文件。

