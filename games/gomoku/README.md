# 五子棋（gomoku）

15×15 自由规则五子棋插件包。平台扫描 `manifest.json` 即注册，内核 / 基线 bot 走本地
`module:Class` / `module:function` 反射，不 import 平台层。

## 规则

- seat0 执黑先手，seat1 执白；一 tick 一手，tick 即已落子数。
- 横 / 竖 / 斜任意方向连成 **5 子及以上**即胜；黑棋无禁手（不做双三/双四/长连禁手）。
- 棋盘下满无人五连判和。
- 当前手动作为空、越界、格式错、已占或 `STAY`，由内核判负（对手直接获胜）。
- 非当前手座位的 `legal_actions` 恒为 `["STAY"]`，其动作被忽略。

## 动作与观察

- 动作：代数坐标，列 `A..O` + 行 `1..15`，如 `H8`；必须落在 `legal_actions` 内。
- 观察：
  - `you`: `{seat, mark: "B"|"W", your_turn, stones}`
  - `visible.board`: `size` 行字符串，`B` 黑 / `W` 白 / `.` 空
  - `visible.turn` / `last_move` / `winner`（null / -1 和 / 0/1）/ `win_line` / `forfeit`
  - `legal_actions`: 轮到你时是全部空点，否则 `["STAY"]`

## 文件

| 文件 | 作用 |
|---|---|
| `engine.py` | 内核 `Gomoku`，实现 init/observe/step/result/is_terminal/hash |
| `bots.py` | 三档基线：`gomoku_random` / `gomoku_greedy` / `gomoku_minimax` |
| `manifest.json` | 元数据：星级 1、限时 240s、225 动作枚举、schemas、frontend `gomoku@1` |
| `challenger-prompt.md` | 挑战者接入提示词模板（平台替换占位符后下发） |
| `assets/cover.svg` | 游戏库主图 |
| `selftest_gomoku.py` | 本地冒烟：坐标、seed、胜负、判负、和棋、三档整局 |

## 自检

```bash
python games/gomoku/selftest_gomoku.py        # 纯标准库，不依赖平台
cd control-plane && uv run python selftest_gomoku_plugin.py   # 注册/元数据/回放
```

## 接入端点

`GET /api/games`、`GET /api/opponents?game=gomoku`、`GET /api/games/gomoku/cover`、
`GET /api/agent/games/gomoku/challenger-prompt`，观战 `WS /ws/live/{session_id}`
（state 帧透传 `board / last_move / win_line / turn / size`）。
