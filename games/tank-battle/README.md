# 坦克大战（tank-battle）

13×13 **同步决策节拍**的准实时坦克对轰，1v1。双方每拍同时提交「计划」（1–2 个微动作），
引擎逐微步交错结算——子弹会飞、可预判、可侧闪、可对撞抵消。补上平台「实时射击」象限
（`docs/guides/09`：Realtime+Adversarial，写引擎 step）。

## 玩法速览

- 每家 1 辆坦克（3 HP / 3 命，阵亡约 2 拍在基地重生）+ 1 座基地（鹰，6 HP，外圈砖墙只留内侧出生口）。
- 每拍交一条计划：`N/S/E/W` 移动并转向、`F` 朝当前面向开火、`.` 等待，长度 1–2（如 `NF`、`EE`、`..`）。
  `legal_actions` 全量枚举（活着且装填好时 42 条），唯一合法性来源。
- 地块：`.` 平原、`B` 砖（一发碎）、`#` 钢（不可破、挡视线）、`~` 水（不可过）、`T` 林（藏身、挡视线）。
- 战争迷雾：曼哈顿视野 4，钢/砖挡视线，林中远距不显形；看不到敌坦克给**残影**（最后目击）。
- 胜负：拆敌方基地即时胜；打光敌方 3 命也胜；打满按「己方基地血 > 命数 > 击毁数」。
- 第 60 拍起 Sudden Death，钢墙风化为砖，逼决战。

## 包结构

| 文件 | 作用 |
|---|---|
| `engine.py` | 内核 `TankBattle`（六方法 + `spectate`），可调 `Rules`，纯标准库 |
| `manifest.json` | 接入元数据（kernel / actions / builtins / sandbox / 提示词） |
| `bots.py` | 内置基线 `tb_easy`（随机）、`tb_medium`（会瞄准/走位/打墙） |
| `challenger-prompt.md` / `agent-live-prompt.md` | 挑战者与在线对战提示词（只讲游戏） |
| `sandbox/index.js` | 沙盘 `arena.sandbox@1`：俯视 canvas，补间、迷雾残影、基地血条、爆炸特效、回放 |
| `assets/`、`sandbox/assets/` | 主图与地块/坦克/基地/特效 SVG |
| `selftest_tank_battle.py` | 内核自检（`python3 -I games/tank-battle/selftest_tank_battle.py`） |

## 自检

```
python3 -I games/tank-battle/selftest_tank_battle.py     # 内核 ALL GREEN
python scripts/check_game_meta.py                          # 0 错误
python scripts/check_platform_decoupling.py                # OK
python scripts/check_backend_decoupling.py                 # OK
```

## 设计取舍

- **同步节拍而非逐帧实时**：逐帧实时要求每 200ms 决策一次，LLM agent 做不到；压成「每拍一次计划、
  引擎交错模拟」既保住实时张力，又踩中现有 `agent-live`/bot 契约。
- **确定性**：地图/出生点只吃 `random.Random(seed)`，战斗零随机，同 seed 同动作逐拍可复现、可回放。
- v1 不含道具、零件经济、2v2、hard/promoted bot、冰面——都留了接口，后续增量。
