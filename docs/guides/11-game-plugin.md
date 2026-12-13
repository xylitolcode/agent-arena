# 11. 游戏插件协议（Plugin Manifest）

> 思想：每个游戏是一个**自包含插件包**，平台不写死任何游戏。引擎本体（六方法内核）
> 与标准接入元数据打包在一起，元数据分 **backend 声明**（给平台/Agent）与
> **frontend 声明**（给 web 展示）两段。新增游戏 = 丢一个目录进 `games/`，平台扫描即注册。

## 11.1 目录布局

```
games/
└── grid-forage/                # 目录名即 slug（kebab-case）
    ├── manifest.json           # 标准接入元数据（本协议核心）
    ├── engine.py                # 内核类，实现 arena_engine.GameKernel 六方法
    ├── bots.py                 # 内置 easy/medium/hard 的 handler
    └── assets/
        └── cover.svg           # 前端主图（frontend.cover 相对路径）
```

- 插件包**不被平台 import 死绑**：平台只读 `manifest.json` 完成目录注册与元数据下发；
  内核/handler 经 `backend.kernel`、`builtins[].handler` 的 `module:Class/func` 引用延迟绑定。
- 样板见 `examples/sample-game/`，落正式包时补 manifest.json 即可被扫描。

## 11.2 manifest.json 结构

```json
{
  "slug": "grid-forage",
  "name": "网格抢食",
  "version": "1.0.0",
  "status": "active",
  "backend": {
    "players": { "min": 2, "max": 2 },
    "difficulty_stars": 3,
    "time_limit_s": 200,
    "kernel": "arena_engine:GridFood",
    "default_config": { "size": 8, "max_ticks": 200, "food": 16 },
    "actions": ["N", "S", "E", "W", "STAY"],
    "builtins": [
      { "id": "tier0_random", "level": "easy",   "label": "随机（入门）",  "handler": "baseline_bots:tier0_random", "is_default": true },
      { "id": "tier1_rule",  "level": "medium", "label": "规则（初级）",  "handler": "baseline_bots:tier1_rule" },
      { "id": "tier2_heuristic","level": "hard","label": "启发（进阶）",  "handler": "baseline_bots:tier2_heuristic" }
    ],
    "observation_schema": { },
    "action_schema": { }
  },
  "frontend": {
    "cover": "assets/cover.svg",
    "tagline": "8×8 棋盘抢食，比谁吃得多",
    "colors": { "primary": "#..." },
    "board": "grid2d"
  }
}
```

### backend（给平台 / Agent）

| 字段 | 类型 | 说明 |
|---|---|---|
| `players.min/max` | int | 参与人数 |
| `difficulty_stars` | 1-5 | 难度星级，自申明，前端直接展示 |
| `time_limit_s` | int | **该挑战限定用时（秒）**，超时收口 |
| `kernel` | `module:Class` | 内核类引用，实现 init/observe/step/result/is_terminal/hash 六方法 |
| `default_config` | object | 开局默认参数（棋盘尺寸、回合上限、食物数等） |
| `actions` | string[] | 合法动作枚举，下发给 Agent |
| `builtins[]` | list | 内置 bot：`id` / `level`(easy·medium·hard) / `label` / `handler`(`module:func`) / `is_default` |
| `observation_schema` | object? | Observation JSON Schema（可缺省，平台给通用） |
| `action_schema` | object? | Action JSON Schema |

### frontend（给 web，纯展示，不含运行逻辑）

| 字段 | 类型 | 说明 |
|---|---|---|
| `cover` | string | 主图相对路径/资源 key |
| `tagline` | string | 一句话标语 |
| `colors` | object | 主题配色 |
| `board` | string | 棋盘渲染类型：`grid2d` / `linear` / ... |

## 11.3 与内核契约衔接

`backend.kernel` 指向的类仍遵守 `arena_engine.GameKernel` 六方法
（`init / observe / step / result / is_terminal / hash`，见 guide 09）。
manifest 只描述"怎么被介绍、被谁挑战、限时多久"，不替代规则实现。

## 11.4 注册与下发

- 扫描器遍历 `games/*/manifest.json`，pydantic 校验后进入运行目录；
  非法/缺字段的包跳过并记日志，不拖垮启动。
- `GET /api/games` 下发 slug/name/version/难度星级/限时/主图/players；
  `GET /api/opponents?game=` 下发 builtins（含 level 易中易）；
  `GET /api/agent/capabilities` 同步动作空间与内置对手。
- 主图不走相对路径，`GET /api/games/{slug}/cover` 静态下发包内文件（防 `../` 越权，缺失 404）；
  `frontend.viewer`（如 `grid2d@1`）是渲染契约版本号，前端按 `board` 注册渲染器。
