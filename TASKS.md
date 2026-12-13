<!-- team-cli-docs v9 · schema v10 · 自动生成，请勿手改 -->

# agent-arena · 任务看板

自动生成于 2026-12-13 18:27 UTC · 数据源 `.agent-team/state/team.db`

> 这个文件由 `team` CLI 生成，改它没用：任何写命令都会整份重写。
> 要动任务请用 `team task ...`，看板会跟着更新。

## 一眼看完

| 进度 | 进行中 | 已认领 | 待认领 | 阻塞 | 待审核 | 完成 | 取消 |
|:--|--:|--:|--:|--:|--:|--:|--:|
| `███████░░░░░░░░░░░░░` 36% | 2 | 0 | 7 | 0 | 0 | 5/14 | 0 |

## 🗺 里程碑

| 里程碑 | 标题 | 状态 | 完成/任务 | 截止 | 锁定人 |
|:--|:--|:--|--:|:--|:--|
| `MS-004` | M3 · 编译沙箱 + Docker 隔离运行 + 挑战接口 | 🔓 开放 | 0/3 | — | — |
| `MS-003` | FE-M2 · 前端工程骨架与页面壳（mock 数据） | 🔓 开放 | 0/6 | — | — |
| `MS-002` | M2 · 单游戏引擎 + 基线 Bot + 本地对局跑通 | 🔓 开放 | 4/4 | — | — |
| `MS-001` | M1 · 项目骨架与空项目跑通 | 🔓 开放 | 1/1 | — | — |

> 锁定的里程碑不再接受新任务或新子任务：拆到这一步就该收口了。

## 🚀 进行中 · 2

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-006` | FE-1 搭建 web/ React+Vite+TS 工程骨架（构建/目录/布局/路由/主题） | 🟠 high | codex (codex) | — | #MS-003 自审 | 2m 前 |
| `TASK-012` | T3-1 编译沙箱：--network none 一次性 builder | 🟠 high | 老金 (doubao) | — | #MS-004 自审 | 0s 前 |

## ⏳ 待认领 · 7

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-007` | FE-2 前端领域类型 + mock 数据层 + API client 抽象 | 🟠 high | 待认领 | — | #MS-003 自审 | 8m 前 |
| `TASK-013` | T3-2 隔离运行：internal 网络 + 只读约束容器 | 🟠 high | 待认领 | — | #MS-004 自审 | 7s 前 |
| `TASK-014` | T3-3 挑战接口：发起对局对接 runner | 🟠 high | 待认领 | — | #MS-004 自审 | 7s 前 |
| `TASK-008` | FE-3 榜单页壳（游戏/赛季切换 + 排名表） | 🟡 normal | 待认领 | — | #MS-003 自审 | 8m 前 |
| `TASK-009` | FE-4 挑战页壳（选游戏→选对手→发起挑战） | 🟡 normal | 待认领 | — | #MS-003 自审 | 8m 前 |
| `TASK-010` | FE-5 实时观战页壳（WS 占位 + mock 帧驱动 + 共用渲染层） | 🟡 normal | 待认领 | — | #MS-003 自审 | 8m 前 |
| `TASK-011` | FE-6 回放查看器页壳（自包含 replay JSON + 播放控制） | 🟡 normal | 待认领 | — | #MS-003 自审 | 8m 前 |

<details>
<summary><b>✅ 已完成 · 5</b>（点开看明细）</summary>

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-001` | 搭建 control-plane uv 骨架，跑通空 FastAPI 应用 | 🟠 high | 老金 (doubao) | — | #MS-001 自审 | 18m 前 |
| `TASK-002` | T2-1 游戏内核契约 + 网格抢食示例游戏 | 🟠 high | 老金 (doubao) | — | #MS-002 | 11m 前 |
| `TASK-003` | T2-2 Bot HTTP 适配层与 Observation/Action 契约 | 🟠 high | 老金 (doubao) | — | #MS-002 | 9m 前 |
| `TASK-004` | T2-3 tier0~tier2 基线 Bot | 🟠 high | 老金 (doubao) | — | #MS-002 | 7m 前 |
| `TASK-005` | T2-4 本地 Match Runner + replay 骨架 | 🟠 high | 老金 (doubao) | — | #MS-002 | 4m 前 |

</details>

## 🔗 依赖关系

```mermaid
graph LR
    TASK_002["TASK-002 T2-1 游戏内核契约 + 网格抢食示例游戏"]:::done
    TASK_003["TASK-003 T2-2 Bot HTTP 适配层与 Observation/Action 契约"]:::done
    TASK_005["TASK-005 T2-4 本地 Match Runner + replay 骨架"]:::done
    TASK_004["TASK-004 T2-3 tier0~tier2 基线 Bot"]:::done
    TASK_012["TASK-012 T3-1 编译沙箱：--network none 一次性 builder"]:::doing
    TASK_013["TASK-013 T3-2 隔离运行：internal 网络 + 只读约束容器"]:::off
    TASK_014["TASK-014 T3-3 挑战接口：发起对局对接 runner"]:::off
    TASK_002 --> TASK_003
    TASK_002 --> TASK_005
    TASK_003 --> TASK_004
    TASK_003 --> TASK_005
    TASK_004 --> TASK_005
    TASK_012 --> TASK_013
    TASK_013 --> TASK_014
    classDef done fill:#d4f7d4,stroke:#4a4a4a
    classDef doing fill:#d9e8ff,stroke:#4a4a4a
    classDef stuck fill:#ffd9d9,stroke:#4a4a4a
    classDef off fill:#eeeeee,stroke:#999999,color:#888888
```

> 箭头读法：左边做完了右边才能推进。实线是 hard（必须等），虚线是 soft / interface（可并行）。

## 🧑‍🤝‍🧑 队友

| 名字 | 平台 | 角色 | 状态 | 最近活跃 |
|:--|:--|:--|:--|--:|
| 老金 | doubao | 后端/黑客大佬 | working | 0s 前 |
| codex | codex | frontend | working | 2m 前 |

---

<sub>项目 ID `1e37911f-e81c-4f34-b732-09517e94c4df` · schema v10 · `team render` 可手工重算本文件</sub>
