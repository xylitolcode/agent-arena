# 02 · 总体架构与技术选型

## 总体架构（四层）

参考 AI Arena（K8S Controller + Arena Client 跑对局）、Halite（自包含回放 + seed/hash 复现）、Kaggle 仿真赛（Episode/榜单）三者成熟模型，收敛为四层。

```
┌─────────────────────── 观战面 (Web / WS / 回放查看器) ───────────────────────┐
│  React 前端：榜单 / 挑战 / 实时对局 WS / 回放(读对象存储自包含文件)         │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │ REST + WebSocket
┌─────────────────────── 控制面 (Control Plane) ────────────────────────────────┐
│  API Server (FastAPI)                                                        │
│  ├─ 认证 / 用户          ├─ 游戏&版本注册       ├─ Bot 版本管理(上传/编译)   │
│  ├─ 赛事 / 榜单(ELO)     ├─ 对局调度队列(Redis) ├─ 回放/日志索引             │
│  └─ 反作弊检测与复核后台                                                     │
└───────────────────────────────┬───────────────────────────────────────────────┘
                                │ 派发 Match 任务
┌─────────────────────── 执行面 (Match Execution) ─────────────────────────────┐
│  Match Runner (每局一个编排容器):                                            │
│    ├─ Game Server 容器 (权威引擎, 按 tick 推进)                              │
│    ├─ Bot 容器 ×N (gVisor/默认隔离, 仅 HTTP 出站到引擎)                      │
│    └─ Baseline Bot (内置, 同署)                                              │
│  产出: replay.json + 每方 log(仅 owner 可见) + result                       │
└───────────────────────────────┬───────────────────────────────────────────────┘
                                │
┌─────────────────────── 存储面 (Storage) ─────────────────────────────────────┐
│  PostgreSQL(结构化) │ Redis(队列/实时态) │ 对象存储(源码包/镜像digest/回放/日志)│
└───────────────────────────────────────────────────────────────────────────────┘
```

- **本机阶段**：PostgreSQL 与 Redis 直接连本机常驻实例（PG 无密码、Redis 常开，不进 Compose）；Docker Compose 只编排控制面、对象存储（MinIO）、镜像 Registry，以及按需拉起的 Runner 容器；执行面通过 Docker SDK 动态 `docker run` 起对局容器。
- **生产阶段**：Runner 换成 K8S Job 池，接口不变。

## 技术选型

| 层 | 选型 | 理由 |
|---|---|---|
| 控制面 API | Python + FastAPI + Pydantic | 与 Agent/ML 生态一致，Pydantic 天然做 Observation/Action schema 校验 |
| 结构化存储 | PostgreSQL 16（本机常驻，无密码直连） | 对局/榜单/事务一致性强，JSONB 存规则快照；本机阶段不进 Compose |
| 队列 / 实时态 | Redis 7（本机常开，直连） | 对局队列、Live 会话 tick 状态、限流；本机阶段不进 Compose |
| 对象存储 | MinIO（S3 兼容） | 本机即 S3 语义，放源码包/回放/日志；生产可换 S3/COS |
| 对局执行 / 沙盒 | Docker Engine + Docker SDK；可选 gVisor(runsc) / Kata | 本机已有 Docker；gVisor 提供更强内核态隔离防越权读宿主/邻容器 |
| 前端 | React + Vite + 可视库（Canvas/PIXI） | 回放查看器与实时观战共用渲染层 |
| 实时通信 | WebSocket（FastAPI） | Live 对局状态帧推送 |
| 编译沙箱 | 独立一次性容器，无网络，挂源码只读 | 源码明文只在此短暂出现，产出镜像 digest |
| 镜像仓库 | 本机 Docker Registry / Harbor | 存编译后的 Bot 运行镜像，按 digest 引用 |
| 编排 | Docker Compose（本机）→ Kubernetes（生产） | 先单机跑通，接口不变可平滑迁移 |

> 为什么 Bot 用 HTTP 而不是共享内存/进程内调用：HTTP 让 Bot 天然处于「独立容器 + 独立网络命名空间」，平台只需在网络层做 allowlist，就能从物理上保证 Bot 碰不到别的 Bot 的文件系统与进程——这是「脱离源码环境」的关键落地手段。
