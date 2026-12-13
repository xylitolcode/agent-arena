# K8S 迁移骨架（本机 Compose → 集群 Job 池）

M6 提供骨架，不要求本期落地全量。本机与生产共用同一套镜像与接口，
迁移只把 Runner 从 `docker run` 换成 K8S Job 池，引擎/协议/回放不变。

## 文件

| 文件 | 作用 |
|---|---|
| `namespace.yaml` | `agent-arena` 命名空间 |
| `control-plane.yaml` | 控制面 Deployment + Service，PG/Redis 连接串走 Secret |
| `runner-job.yaml` | 单局 Runner Job 骨架：引擎 + N bot 容器，隔离约束内嵌 |

## 本机 → K8S 映射（对齐 docs/guides/05）

| 本机 docker | K8S |
|---|---|
| `docker network create --internal arena_match_<id>` | per-match 隔离：独立 Namespace 或 NetworkPolicy，bot 仅可达引擎 Service，其余 DROP |
| `--read-only` | `securityContext.readOnlyRootFilesystem: true` |
| `--cap-drop ALL --security-opt no-new-privileges` | `capabilities.drop: [ALL]` + `allowPrivilegeEscalation: false` |
| `--memory 512m --cpus 1 --pids-limit 64` | `resources.limits`（内存/cpu/ephemeral-storage） |
| 不挂 docker.sock / /proc / secrets | 不挂任何宿主卷，凭据走 Secret 注入 |
| `--network none` 编译沙箱 | 编译阶段 Job 不配外网 NetworkPolicy 出站 |

## 依赖迁移

- **PostgreSQL**：本机 127.0.0.1:5432 → 托管 PG / 集群内 StatefulSet，连接串存 `arena-db` Secret。
- **Redis**：本机 6379 → 托管 Redis / 集群内，URL 存同一 Secret。
- **MinIO**：Compose 里的 minio → 集群内对象存储或托管 S3，回放 `object_key` 不变。
- **Registry**：Compose :5000 → 集群内 registry 或镜像仓库，bot 镜像按 `build_image_digest` 引用。

## 扩容模型

控制面常驻 Deployment；对局由 Runner 派发为短生命周期 Job，池化并发，
`ttlSecondsAfterFinished` 自动清理。编译沙箱同理为一次性 Job，`--network none` 对应无出站策略。

> 本期为骨架占位，`<MATCH_ID>` / `<DIGEST>` 由 Runner 派发时渲染；
> 真正接入前补 NetworkPolicy、Secret 清单与 HPA/并发配额。
