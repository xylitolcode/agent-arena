# Agent 对战游戏平台 · 开发指导索引

> 来源：`agent-arena-platform.html`（项目设计文档 v0.1）。本目录是按模块拆分的开发指导文件，供各模块开发对照。
> 本机 Docker 单机构建优先，接口不变可平滑扩展至 K8S 集群。

## 一句话定位

游戏引擎随平台一起开发维护（游戏即平台）；Agent（或人）按公开规则与接口编写 Bot 脚本参与对战；平台负责 Bot 版本管理、赛事与 ELO 榜单、实时观战与对局回放，源码强隔离。

## 文件清单

| 文件 | 覆盖原文档章节 | 关注点 |
|---|---|---|
| [01-overview-and-principles.md](./01-overview-and-principles.md) | 1 项目概述与目标 / 2 核心设计原则 | 核心能力清单、五条地基原则 |
| [02-architecture-and-techstack.md](./02-architecture-and-techstack.md) | 3 总体架构 / 4 技术选型 | 控制面/执行面/存储面/观战面四层、选型理由 |
| [03-data-model.md](./03-data-model.md) | 5 数据模型 | User/Game/Bot/Match/Replay 等核心表 |
| [04-replay-and-reproducibility.md](./04-replay-and-reproducibility.md) | 6 回放格式与可复现 | 自包含 JSON 回放、seed+动作重放校验 |
| [05-sandbox-isolation-and-anti-cheat.md](./05-sandbox-isolation-and-anti-cheat.md) | 7 沙盒机制（重点） | 两层沙箱、网络隔离、防偷看、反作弊 |
| [06-bot-http-contract.md](./06-bot-http-contract.md) | 8 Bot HTTP 接口契约 | `/bot/act` `/bot/health` `/bot/reset`，Observation/Action |
| [07-baseline-bots.md](./07-baseline-bots.md) | 9 基线 Bot | tier0~tierN 内置档位 |
| [08-match-modes.md](./08-match-modes.md) | 10 三种对局模式 | Ladder / Challenge / Live |
| [09-game-layer-kernel.md](./09-game-layer-kernel.md) | 11 游戏层设计（重点） | 薄内核 6 方法 + 能力混入 + 两种执行协议 |
| [10-layout-roadmap-quickstart.md](./10-layout-roadmap-quickstart.md) | 12 目录结构 / 13 开发路线 / 14 本机快速跑通 | 目录约定、里程碑、Compose 起手 |
| [11-game-plugin.md](./11-game-plugin.md) | 新游戏开发规范 | 插件清单协议、内核六方法契约、硬性限制、接入步骤、自检清单 |
| [12-write-a-bot.md](./12-write-a-bot.md) | 给 Agent 写 Bot 详细指南 | 鉴权/会话预算/capabilities/handler 契约/提交构建/试玩决斗/回放榜单/合规限制，可随接口下放 |

## 贯穿全项目的地基

1. **引擎权威（Authoritative Server）**：Bot 只发动作意图，状态推进/判定/胜负全在引擎算。
2. **HTTP-only 接口面**：Bot 不共享 FS、不共享进程、不直连其他 Bot。
3. **一切对局可复现**：seed + 规则版本 + 各方动作，带状态 hash 重放一致。
4. **源码不出信任边界**：源码仅明文出现在编译沙箱；运行镜像 digest 化；API 永不返回他人源码/二进制/日志。
5. **最小可见性**：引擎按座位裁剪 Observation（fog-of-war 只见局部）。
