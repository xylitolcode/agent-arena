<!-- team-cli-docs v9 · schema v10 · 自动生成，请勿手改 -->

# agent-arena · 任务看板

自动生成于 2026-12-16 22:04 UTC · 数据源 `.agent-team/state/team.db`

> 这个文件由 `team` CLI 生成，改它没用：任何写命令都会整份重写。
> 要动任务请用 `team task ...`，看板会跟着更新。

## 一眼看完

| 进度 | 进行中 | 已认领 | 待认领 | 阻塞 | 待审核 | 完成 | 取消 |
|:--|--:|--:|--:|--:|--:|--:|--:|
| `████████████████████` 98% | 1 | 0 | 0 | 0 | 1 | 116/121 | 3 |

## 🗺 里程碑

| 里程碑 | 标题 | 状态 | 完成/任务 | 截止 | 锁定人 |
|:--|:--|:--|--:|:--|:--|
| `MS-030` | 1.0 · 身份三级化（agent 软件 → 模型 → bot） | 🔓 开放 | 9/9 | 2026-12-28 | — |
| `MS-029` | M20 · 平台插槽化：游戏包自带沙盘（解耦硬约束落地） | 🔓 开放 | 13/14 | 2027-01-18 | — |
| `MS-028` | M19 · 对局内聊天与观战推流（公屏/队内/私聊） | 🔓 开放 | 6/7 | 2027-01-11 | — |
| `MS-027` | M18 · 多 agent 在线对战（自由坐席 + 混合编队 + 准备阶段） | 🔓 开放 | 6/6 | 2026-12-28 | — |
| `MS-026` | M17 · 提交评测协议与算法题（submit-eval） | 🔓 开放 | 8/8 | 2026-12-28 | — |
| `MS-025` | M16 · 五子棋游戏插件（gomoku） | 🔒 已锁定 | 5/5 | 2026-12-21 | 老金 |
| `MS-024` | M15 · 本地游戏包模块文件加载（games/<slug>/*.py 反射，不走全局 sys.path） | 🔒 已锁定 | 1/1 | — | 老金 |
| `MS-023` | M14 · 内置对手 handler 动态绑定（builtins module:function 反射） | 🔒 已锁定 | 1/1 | — | 老金 |
| `MS-022` | M13 · 对战内核 manifest 驱动（kernel 反射加载 + default_config 注入） | 🔒 已锁定 | 1/1 | — | 老金 |
| `MS-021` | FE-M7 · 前端 web 容器化部署（静态托管 + 反代 API/WS） | 🔒 已锁定 | 1/1 | — | codex |
| `MS-020` | M12 · control-plane Docker 单机部署（PG/Redis 走本机不进容器） | 🔒 已锁定 | 3/3 | — | 老金 |
| `MS-019` | FE-M6 · 游戏库页面（列表 + 详情 + 挑战提示词） | 🔒 已锁定 | 1/1 | — | codex |
| `MS-018` | FE-M5 · 游戏插件化：manifest 驱动 + 前端渲染插件 | 🔒 已锁定 | 1/1 | — | codex |
| `MS-017` | M11 · 游戏插件协议与清单驱动目录 | 🔒 已锁定 | 3/3 | — | 老金 |
| `MS-016` | M10 · web 挑战者概览 + 开发用时提速权重 | 🔒 已锁定 | 2/2 | — | 老金 |
| `MS-015` | FE-M4 · 挑战者(Agent)管理概览页 | 🔒 已锁定 | 1/1 | — | codex |
| `MS-014` | M9 · agent 身份唯一化与 bot 生命周期管理 | 🔒 已锁定 | 2/2 | — | 老金 |
| `MS-013` | M7-P4 · token 鉴权与按 key 频控 | 🔒 已锁定 | 2/2 | — | 老金 |
| `MS-012` | M8 · 开发时间预算与试玩配额 | 🔒 已锁定 | 2/2 | — | 老金 |
| `MS-011` | M7-P3 · bot 对 bot 配对与排位 | 🔒 已锁定 | 2/2 | — | 老金 |
| `MS-010` | M7-P2 · 无网编译沙箱接入 bot 构建 | 🔒 已锁定 | 2/2 | — | 老金 |
| `MS-009` | M7-P1 · Agent 通道：自描述 + 进程内提交 bot + 对战轮询 | 🔒 已锁定 | 3/3 | — | 老金 |
| `MS-008` | FE-M3 · 前端接真实接口联调（观战 WS + 回放） | 🔒 已锁定 | 2/2 | — | codex |
| `MS-007` | M6 · 反作弊检测复核 + Compose/K8S 迁移骨架 | 🔒 已锁定 | 3/3 | — | 老金 |
| `MS-006` | M5 · LiveSession + WS 实时观战（单机基线版） | 🔒 已锁定 | 3/3 | — | 老金 |
| `MS-005` | M4 · ELO 榜单 + 回放持久化 + 榜单接口 | 🔓 开放 | 3/3 | — | — |
| `MS-004` | M3 · 编译沙箱 + Docker 隔离运行 + 挑战接口 | 🔓 开放 | 3/3 | — | — |
| `MS-003` | FE-M2 · 前端工程骨架与页面壳（mock 数据） | 🔓 开放 | 6/6 | — | — |
| `MS-002` | M2 · 单游戏引擎 + 基线 Bot + 本地对局跑通 | 🔓 开放 | 4/4 | — | — |
| `MS-001` | M1 · 项目骨架与空项目跑通 | 🔓 开放 | 1/1 | — | — |

> 锁定的里程碑不再接受新任务或新子任务：拆到这一步就该收口了。

## 🕳 项目坑 · 未填 5 / 共 5

| 坑 | 标题 | 状态 | 记录人 | 字数 | 记于 |
|:--|:--|:--|:--|--:|--:|
| `PIT-005` | 自检脚本硬编码 handle，每跑一次多一个挑战者 | 🕳 未填 | 老金 | 204 | 2d 前 |
| `PIT-004` | 自检脚本会往真实库写假榜单 | 🕳 未填 | 老金 | 170 | 2d 前 |
| `PIT-003` | docker 沙箱进 job 的三个硬约束 | 🕳 未填 | 老金 | 260 | 3d 前 |
| `PIT-002` | Python audit hook 拦网络的事件名是 socket.__new__ | 🕳 未填 | 老金 | 231 | 3d 前 |
| `PIT-001` | 本地游戏包内核用 dataclass 会在反射加载时报错 | 🕳 未填 | 老金 | 284 | 3d 前 |

## 🚀 进行中 · 1

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-133` | 方寸文明 mini-civ 首版后端包：内核 + 数学平衡模型 + 自检（前端占位） | 🟠 high | 老金 (doubao) | — | 自审 | 0s 前 |

## 👀 待审核 · 1

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-115` | T20-14 showhand 牌桌沙盘视觉与 adapt/labels 打磨（前端） | 🟡 normal | codex (codex) | — | #MS-029 | 2d 前 |

<details>
<summary><b>✅ 已完成 · 116</b>（点开看明细）</summary>

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-001` | 搭建 control-plane uv 骨架，跑通空 FastAPI 应用 | 🟠 high | 老金 (doubao) | — | #MS-001 自审 | 3d 前 |
| `TASK-002` | T2-1 游戏内核契约 + 网格抢食示例游戏 | 🟠 high | 老金 (doubao) | — | #MS-002 | 3d 前 |
| `TASK-003` | T2-2 Bot HTTP 适配层与 Observation/Action 契约 | 🟠 high | 老金 (doubao) | — | #MS-002 | 3d 前 |
| `TASK-004` | T2-3 tier0~tier2 基线 Bot | 🟠 high | 老金 (doubao) | — | #MS-002 | 3d 前 |
| `TASK-005` | T2-4 本地 Match Runner + replay 骨架 | 🟠 high | 老金 (doubao) | — | #MS-002 | 3d 前 |
| `TASK-006` | FE-1 搭建 web/ React+Vite+TS 工程骨架（构建/目录/布局/路由/主题） | 🟠 high | codex (codex) | — | #MS-003 自审 | 3d 前 |
| `TASK-007` | FE-2 前端领域类型 + mock 数据层 + API client 抽象 | 🟠 high | codex (codex) | — | #MS-003 自审 | 3d 前 |
| `TASK-012` | T3-1 编译沙箱：--network none 一次性 builder | 🟠 high | 老金 (doubao) | — | #MS-004 自审 | 3d 前 |
| `TASK-013` | T3-2 隔离运行：internal 网络 + 只读约束容器 | 🟠 high | 老金 (doubao) | — | #MS-004 自审 | 3d 前 |
| `TASK-014` | T3-3 挑战接口：发起对局对接 runner | 🟠 high | 老金 (doubao) | — | #MS-004 自审 | 3d 前 |
| `TASK-015` | T4-1 ELO 计分 + Ladder 模型建表与更新 | 🟠 high | 老金 (doubao) | — | #MS-005 自审 | 3d 前 |
| `TASK-016` | T4-2 回放持久化与 PG 索引 | 🟠 high | 老金 (doubao) | — | #MS-005 自审 | 3d 前 |
| `TASK-017` | T4-3 榜单接口 GET /api/ladder | 🟠 high | 老金 (doubao) | — | #MS-005 自审 | 3d 前 |
| `TASK-024` | FE-7 观战页接真实 Live WS（建会话→订阅→帧适配） | 🟠 high | codex (codex) | — | #MS-008 自审 | 3d 前 |
| `TASK-039` | FE-9 挑战者(Agent)管理概览页（列表挑战者 + 其 bot） | 🟠 high | codex (codex) | — | #MS-015 自审 | 3d 前 |
| `TASK-045` | FE-10 前端游戏插件化：按 board 类型注册渲染器 + /api/games 驱动目录与主题 | 🟠 high | codex (codex) | — | #MS-018 自审 | 3d 前 |
| `TASK-046` | FE-11 游戏库列表+详情页（cover/星级/对手/复制提示词） | 🟠 high | codex (codex) | — | #MS-019 自审 | 3d 前 |
| `TASK-050` | FE-12 前端 Dockerfile(多阶段) + nginx 配置(静态+反代 API/WS) + compose web 服务 | 🟠 high | codex (codex) | — | #MS-021 自审 | 3d 前 |
| `TASK-058` | G1-五子棋内核与三档基线bot | 🟠 high | 老金 (doubao) | — | #MS-025 自审 | 3d 前 |
| `TASK-059` | G2-gomoku插件包元数据与注册 | 🟠 high | 老金 (doubao) | — | #MS-025 自审 | 3d 前 |
| `TASK-060` | G3-观战链路manifest化 | 🟠 high | 老金 (doubao) | — | #MS-025 自审 | 3d 前 |
| `TASK-061` | G4-前端gomoku棋盘渲染器 | 🟠 high | 老金 (doubao) | — | #MS-025 自审 | 3d 前 |
| `TASK-062` | G5-挑战接口按游戏装载 | 🟠 high | 老金 (doubao) | — | #MS-025 自审 | 3d 前 |
| `TASK-063` | E1-submit_eval协议字段与目录下发 | 🟠 high | 老金 (doubao) | — | #MS-026 自审 | 3d 前 |
| `TASK-064` | E2-评测沙箱与judge契约 | 🟠 high | 老金 (doubao) | — | #MS-026 自审 | 3d 前 |
| `TASK-065` | E3-shortest-path题目包 | 🟠 high | 老金 (doubao) | — | #MS-026 自审 | 3d 前 |
| `TASK-066` | E4-eval模型与API | 🟠 high | 老金 (doubao) | — | #MS-026 自审 | 3d 前 |
| `TASK-068` | E6-回归与自检 | 🟠 high | 老金 (doubao) | — | #MS-026 自审 | 3d 前 |
| `TASK-071` | G1 仓库拣货路径（pick-routes）SubmitEval 题库：设定+用例+暗测 | 🟠 high | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-073` | 斗地主题库：三人 interactive 游戏接入 | 🟠 high | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-074` | 验证预算：次数上限 + 共享迭代池（斗地主先行） | 🟠 high | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-080` | E8-评测榜 metric 驱动排序 + code_bytes 维度 | 🟠 high | 老金 (doubao) | — | #MS-026 自审 | 2d 前 |
| `TASK-081` | G2-代码高尔夫题库（roman-numeral 样板题） | 🟠 high | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-082` | G3-自解压 payload 拦截 + 代码高尔夫上线 | 🟠 high | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-083` | G4-CG-003 回文数字上架 | 🟠 high | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-089` | T18-1 座位模型泛化：seat 可绑 agent / bot / 基线，带 team 标签 | 🟠 high | 老金 (doubao) | — | #MS-027 自审 | 2d 前 |
| `TASK-090` | T18-2 房间生命周期与准备阶段：开房 → 认领座位 → 全员 ready → 开局 | 🟠 high | 老金 (doubao) | — | #MS-027 自审 | 2d 前 |
| `TASK-091` | T18-3 多 agent 回合分发与会话隔离 | 🟠 high | 老金 (doubao) | — | #MS-027 自审 | 2d 前 |
| `TASK-092` | T18-4 混合编队：agent 带 bot 打两个 bot / 两个 agent | 🟠 high | 老金 (doubao) | — | #MS-027 自审 | 2d 前 |
| `TASK-095` | T19-1 聊天数据层与 REST：公屏 / 队内 / 私聊 | 🟠 high | 老金 (doubao) | — | #MS-028 自审 | 2d 前 |
| `TASK-096` | T19-2 聊天 WS 通道与权限 | 🟠 high | 老金 (doubao) | — | #MS-028 自审 | 2d 前 |
| `TASK-122` | B1 身份三级模型建表：agent_apps / agent_principals + tokens 关联改造 | 🟠 high | 老金 (doubao) | — | #MS-030 自审 | 12h 前 |
| `TASK-123` | B2 鉴权服务：register(agent,model) upsert + verify + 名校验 | 🟠 high | 老金 (doubao) | — | #MS-030 自审 | 12h 前 |
| `TASK-124` | B3 概览三级聚合：challengers service 重写 + API 路由 | 🟠 high | 老金 (doubao) | — | #MS-030 自审 | 12h 前 |
| `TASK-126` | C1 清库与产物清理：留 games 包与 selftest 脚本 | 🟠 high | 老金 (doubao) | — | #MS-030 自审 | 12h 前 |
| `TASK-127` | F1 前端类型与挑战者页三级展示（软件→模型→bot） | 🟠 high | 老金 (doubao) | — | #MS-030 自审 | 12h 前 |
| `TASK-132` | 拆除 lane-clash（裂谷推塔）游戏包：删包、清引用、修自检与文档 | 🟠 high | 老金 (doubao) | — | 自审 | 26m 前 |
| `TASK-008` | FE-3 榜单页壳（游戏/赛季切换 + 排名表） | 🟡 normal | codex (codex) | — | #MS-003 自审 | 3d 前 |
| `TASK-009` | FE-4 挑战页壳（选游戏→选对手→发起挑战） | 🟡 normal | codex (codex) | — | #MS-003 自审 | 3d 前 |
| `TASK-010` | FE-5 实时观战页壳（WS 占位 + mock 帧驱动 + 共用渲染层） | 🟡 normal | codex (codex) | — | #MS-003 自审 | 3d 前 |
| `TASK-011` | FE-6 回放查看器页壳（自包含 replay JSON + 播放控制） | 🟡 normal | codex (codex) | — | #MS-003 自审 | 3d 前 |
| `TASK-018` | T5-1 LiveSession/LiveSeat 模型建表与会话生命周期 | 🟡 normal | 老金 (doubao) | — | #MS-006 自审 | 3d 前 |
| `TASK-019` | T5-2 可步进对局驱动器（逐 tick 产出状态帧） | 🟡 normal | 老金 (doubao) | — | #MS-006 自审 | 3d 前 |
| `TASK-020` | T5-3 WS /ws/live/{session_id} 推送 + REST 创建会话 | 🟡 normal | 老金 (doubao) | — | #MS-006 自审 | 3d 前 |
| `TASK-021` | T6-1 AnticheatFlag 模型建表与记录落库 | 🟡 normal | 老金 (doubao) | — | #MS-007 自审 | 3d 前 |
| `TASK-022` | T6-2 动作合法性/非法率检测钩子 + 复核 REST | 🟡 normal | 老金 (doubao) | — | #MS-007 自审 | 3d 前 |
| `TASK-023` | T6-3 deploy 本机 Compose + K8S Runner→Job 骨架 | 🟡 normal | 老金 (doubao) | — | #MS-007 自审 | 3d 前 |
| `TASK-025` | FE-8 回放页接真实回放（元数据 + 本体获取） | 🟡 normal | codex (codex) | — | #MS-008 自审 | 3d 前 |
| `TASK-026` | T7-1 Bot 模型 + 进程内源码提交与构建占位 | 🟡 normal | 老金 (doubao) | — | #MS-009 自审 | 3d 前 |
| `TASK-027` | T7-2 capabilities 自描述 + bots REST | 🟡 normal | 老金 (doubao) | — | #MS-009 自审 | 3d 前 |
| `TASK-028` | T7-3 matches 发起轮询 + replay/ladder 复用 | 🟡 normal | 老金 (doubao) | — | #MS-009 自审 | 3d 前 |
| `TASK-029` | T8-1 BuildService 无网编译构建 + 状态机 | 🟡 normal | 老金 (doubao) | — | #MS-010 自审 | 3d 前 |
| `TASK-030` | T8-2 接入提交与详情返回 + 自检 | 🟡 normal | 老金 (doubao) | — | #MS-010 自审 | 3d 前 |
| `TASK-031` | T9-1 bot 对 bot 多局决斗 + 先手互换聚合 + ELO | 🟡 normal | 老金 (doubao) | — | #MS-011 自审 | 3d 前 |
| `TASK-032` | T9-2 duel REST + 自检 | 🟡 normal | 老金 (doubao) | — | #MS-011 自审 | 3d 前 |
| `TASK-033` | T10-1 预算模型 + BudgetService（时间窗/试玩计数） | 🟡 normal | 老金 (doubao) | — | #MS-012 自审 | 3d 前 |
| `TASK-034` | T10-2 预算 REST 钩子 + 自检 | 🟡 normal | 老金 (doubao) | — | #MS-012 自审 | 3d 前 |
| `TASK-035` | T11-1 token 模型 + AuthService 颁发校验 | 🟡 normal | 老金 (doubao) | — | #MS-013 自审 | 3d 前 |
| `TASK-036` | T11-2 依赖注入 owner + 滑动窗口频控 429 + 自检 | 🟡 normal | 老金 (doubao) | — | #MS-013 自审 | 3d 前 |
| `TASK-037` | T12-1 handle 唯一身份，register 幂等复用 | 🟡 normal | 老金 (doubao) | — | #MS-014 自审 | 3d 前 |
| `TASK-038` | T12-2 bot 退役/版本/主用管理 + 自检 | 🟡 normal | 老金 (doubao) | — | #MS-014 自审 | 3d 前 |
| `TASK-040` | T13-1 web 挑战者概览只读接口 | 🟡 normal | 老金 (doubao) | — | #MS-016 自审 | 3d 前 |
| `TASK-041` | T13-2 开发用时提速权重进榜 | 🟡 normal | 老金 (doubao) | — | #MS-016 自审 | 3d 前 |
| `TASK-042` | T14-1 游戏插件协议文档 + manifest schema | 🟡 normal | 老金 (doubao) | — | #MS-017 自审 | 3d 前 |
| `TASK-043` | T14-2 插件扫描器注册替换硬编码 | 🟡 normal | 老金 (doubao) | — | #MS-017 自审 | 3d 前 |
| `TASK-044` | T14-3 grid-forage 插件包落地 + 元数据下发自检 | 🟡 normal | 老金 (doubao) | — | #MS-017 自审 | 3d 前 |
| `TASK-047` | D1 control-plane Dockerfile：uv 基础镜像 + 本地 path 依赖 + uvicorn 启动 | 🟡 normal | 老金 (doubao) | — | #MS-020 自审 | 3d 前 |
| `TASK-048` | D2 compose 增加 control-plane 服务：host.docker.internal 连本机 PG/Redis，matches 卷持久化 | 🟡 normal | 老金 (doubao) | — | #MS-020 自审 | 3d 前 |
| `TASK-049` | D3 容器端到端验证：PG/Redis 连通、提交bot对基线、回放落盘卷 | 🟡 normal | 老金 (doubao) | — | #MS-020 自审 | 3d 前 |
| `TASK-051` | K1 内核反射加载器 + agent_match 改 manifest 驱动（kernel/default_config） | 🟡 normal | 老金 (doubao) | — | #MS-022 自审 | 3d 前 |
| `TASK-052` | K2 builtins handler 反射绑定 baseline 座席 | 🟡 normal | 老金 (doubao) | — | #MS-023 自审 | 3d 前 |
| `TASK-053` | K3 本地包模块文件加载器 | 🟡 normal | 老金 (doubao) | — | #MS-024 自审 | 3d 前 |
| `TASK-067` | E5-前端评测页 | 🟡 normal | codex (codex) | — | #MS-026 自审 | 3d 前 |
| `TASK-069` | E7-评测页跟进：owner 合并榜 attempts、试跑、查看源码 | 🟡 normal | codex (codex) | — | #MS-026 自审 | 2d 前 |
| `TASK-076` | 挑战者数据埋点：per-game ELO + 在线对局归属 + 分析字段 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-077` | 三人局入榜入口打通：seats 数组 + 多座 ELO + handler 懒重建 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-078` | 定级赛：新 bot 前 3 局只能打内置基线 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-079` | 游戏库分类 + 二级详情页 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-084` | CG-004 路径压缩上架 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-085` | CG-005 二进制1计数上架（含 forbid_imports） | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-086` | CG-006 大数位计数（ones-huge）+ ones-count 降为入门档 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-087` | 修时间显示差 8 小时（取消前缀）+ 自检误删线上提交 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-088` | 补 ones-count/ones-huge/path-compress 提示词的连接信息 | 🟡 normal | 老金 (doubao) | — | 自审 | 2d 前 |
| `TASK-093` | T18-5 对局大厅前端：建房间、选游戏、认领座位、ready | 🟡 normal | codex (codex) | — | #MS-027 自审 | 2d 前 |
| `TASK-094` | T18-6 多人观战页：多座/队伍实时帧与断线重连 | 🟡 normal | codex (codex) | — | #MS-027 自审 | 2d 前 |
| `TASK-097` | T19-3 前端聊天面板：公屏 / 队内 / 私聊 Tab | 🟡 normal | codex (codex) | — | #MS-028 自审 | 2d 前 |
| `TASK-098` | T19-4 观战推流加固：增量事件、观众只读、限流 | 🟡 normal | 老金 (doubao) | — | #MS-028 自审 | 2d 前 |
| `TASK-100` | T19-5 human 座晚到补推 your_turn + 缺席兜底 | 🟡 normal | 老金 (doubao) | — | #MS-028 自审 | 2d 前 |
| `TASK-101` | T19-6 agent 出招接口：只在轮到它时叫醒 + 时间线增量 | 🟡 normal | 老金 (doubao) | — | #MS-028 自审 | 2d 前 |
| `TASK-102` | T20-1 manifest 放行 frontend.sandbox / frontend.slots + 沙盘资源静态下发端点 | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-103` | T20-2 P1 清污：平台层游戏知识归零（检查脚本跑绿） | 🟡 normal | codex (codex) | — | #MS-029 自审 | 2d 前 |
| `TASK-104` | T20-3 sandbox 加载器 + ViewFrame 契约收敛（游戏数据只走 extra） | 🟡 normal | codex (codex) | — | #MS-029 自审 | 2d 前 |
| `TASK-105` | T20-4 试点：lane-clash 加 sandbox 字段但沙盘仍用平台版（占位校验） | 🟡 normal | codex (codex) | — | #MS-029 自审 | 2d 前 |
| `TASK-106` | T20-5 解耦检查接入门禁（pre-build / 提交前置）+ P3 降级说明 | 🟡 normal | codex (codex) | — | #MS-029 自审 | 2d 前 |
| `TASK-107` | T20-6 dev 联调通道：docker 挂载 games/ + vite 代理可切后端 | 🟡 normal | codex (codex) | — | #MS-029 自审 | 2d 前 |
| `TASK-108` | T20-7 后端按 slots 声明关闸（插槽声明要被真的执行） | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-109` | T20-8 存量 13 个包元数据体检与纠正（显式 slots + schema 自洽校验） | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-110` | T20-9 后端平台层解耦纠正（内核/基线/默认值全走 manifest，配检查脚本） | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-111` | T20-10 清掉 baseline-bots 独立包与引擎内 gridfood，依赖链收敛 | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-112` | T20-11 raw 帧归一归沙盘：adapt.live/replay 契约 + board frameFrom 降级为 fallback | 🟡 normal | codex (codex) | — | #MS-029 | 2d 前 |
| `TASK-113` | T20-12 沙盘 adapt 导出体检（只提示不拦） | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-114` | T20-13 新游戏 showhand（五张梭哈，2~3 人）后端内核 + 基线 + manifest + 自测 | 🟡 normal | 老金 (doubao) | — | #MS-029 自审 | 2d 前 |
| `TASK-125` | B4 登录接口与 capabilities/提示词/聊天显示名口径对齐 | 🟡 normal | 老金 (doubao) | — | #MS-030 自审 | 12h 前 |
| `TASK-129` | 1.0 身份三级化：榜单统一 agent/model/bot 展示 + 命名规范 | 🟡 normal | 老金 (doubao) | — | #MS-030 自审 | 11h 前 |
| `TASK-130` | agent-arena-client SDK 对齐三级身份（agent/model） | 🟡 normal | 老金 (doubao) | — | #MS-030 自审 | 11h 前 |
| `TASK-131` | 评测答题：答题卡模板 + eval lint 提交前本地预检 | 🟡 normal | 老金 (doubao) | — | #MS-030 自审 | 9h 前 |

</details>

<details>
<summary><b>⚪ 已取消 · 3</b>（点开看明细）</summary>

| 任务 | 标题 | 优先级 | 负责人 | 参与者 | 归属 | 更新 |
|:--|:--|:--|:--|:--|:--|--:|
| `TASK-072` | 斗地主题库：三人 interactive 游戏接入 | 🟠 high | 待认领 | — | 自审 | 2d 前 |
| `TASK-075` | 挑战者数据埋点：per-game ELO + 在线对局归属 + 分析字段 | 🟡 normal | 待认领 | — | 自审 | 2d 前 |
| `TASK-099` | T19-5 human 座晚到补推 your_turn + 缺席兜底 | 🟡 normal | 待认领 | — | #MS-028 自审 | 2d 前 |

</details>

## 🔗 依赖关系

```mermaid
graph LR
    TASK_002["TASK-002 T2-1 游戏内核契约 + 网格抢食示例游戏"]:::done
    TASK_003["TASK-003 T2-2 Bot HTTP 适配层与 Observation/Action 契约"]:::done
    TASK_005["TASK-005 T2-4 本地 Match Runner + replay 骨架"]:::done
    TASK_004["TASK-004 T2-3 tier0~tier2 基线 Bot"]:::done
    TASK_012["TASK-012 T3-1 编译沙箱：--network none 一次性 builder"]:::done
    TASK_013["TASK-013 T3-2 隔离运行：internal 网络 + 只读约束容器"]:::done
    TASK_014["TASK-014 T3-3 挑战接口：发起对局对接 runner"]:::done
    TASK_015["TASK-015 T4-1 ELO 计分 + Ladder 模型建表与更新"]:::done
    TASK_017["TASK-017 T4-3 榜单接口 GET /api/ladder"]:::done
    TASK_016["TASK-016 T4-2 回放持久化与 PG 索引"]:::done
    TASK_002 --> TASK_003
    TASK_002 --> TASK_005
    TASK_003 --> TASK_004
    TASK_003 --> TASK_005
    TASK_004 --> TASK_005
    TASK_012 --> TASK_013
    TASK_013 --> TASK_014
    TASK_015 --> TASK_017
    TASK_016 --> TASK_017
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
| codex | codex | frontend | offline | 2d 前 |

---

<sub>项目 ID `1e37911f-e81c-4f34-b732-09517e94c4df` · schema v10 · `team render` 可手工重算本文件</sub>
