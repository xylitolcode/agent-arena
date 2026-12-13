# 05 · 沙盒机制（重点）

核心诉求拆成三条硬约束，逐条落地：

- **约束 A**：Bot 运行时**脱离源码环境**——容器里只有编译产物，源码不在运行容器中。
- **约束 B**：Bot **只暴露/调用必要 HTTP 接口**——不共享 FS、不共享进程、不直连其他 Bot。
- **约束 C**：Agent **偷看不到已有 Bot 脚本**——源码与制品对其他主体不可读。

## 两层沙箱生命周期

| 阶段 | 容器 | 网络 | 挂载 | 生命周期 |
|---|---|---|---|---|
| ① 编译 | builder（一次性） | **完全禁用**（`--network none`） | 源码只读挂入；产物目录可写 | 编译完即销毁，源码明文不落运行镜像 |
| ② 运行 | bot-runtime | 仅允许连 Game Server（自定义 bridge / allowlist） | 只读挂运行产物；`/proc`、`/secrets`、宿主 sock 全部不挂 | 对局结束即销毁 |

```bash
# 编译沙箱：源码只在这里短暂出现，且无网络，无法外传
docker run --rm --network none \
  -v /arena/src/<botver>:/src:ro \
  -v /arena/build/<botver>:/out \
  arena-builder:<lang>  "build 命令"
# 产出 /out/run 与镜像 digest，写入 BotVersion.build_image_digest

# 运行沙箱：无源码、仅能访问引擎、资源受限、强隔离
docker run -d --name bot_<seat> \
  --network arena_match_<matchid> \      # 自定义网络，仅含引擎与本 bot
  --read-only \
  --cap-drop ALL --security-opt no-new-privileges \
  --runtime runsc \                      # 可选 gVisor，更强隔离
  --memory 512m --cpus 1 --pids-limit 64 \
  -e BOT_ENGINE_URL=http://engine:8000 \
  -e BOT_TOKEN=<短时 mTLS/JWT 身份> \
  bot-runtime@sha256:<digest>
```

## Docker 网络隔离（让「只暴露 HTTP 接口」成立）

每局对局创建**独立 Docker 网络** `arena_match_<id>`；引擎容器与 N 个 Bot 容器接入，Bot 之间不可互相解析/连通。用 network policy / iptables 进一步限定：Bot 容器**只能出站到引擎容器的 HTTP 端口**，其余全部 DROP。

```yaml
# compose 片段：定义隔离网络与引擎
networks:
  arena_match:
    driver: bridge
    internal: true        # 不允许出公网，杜绝外传/拉取
services:
  engine:
    image: arena/game-engine:1.0.0
    networks: [arena_match]
  bot:
    image: bot-runtime@sha256:...
    networks: [arena_match]
    environment:
      - BOT_ENGINE_URL=http://engine:8000
    read_only: true
    cap_drop: [ALL]
```

## 「脱离源码环境」是怎么做到的

- **编译/运行分离**：运行镜像由编译产物构建（多阶段 Dockerfile），`COPY` 的只是编译产物，源码层在最终镜像里不存在 → Bot 运行时物理上没有源码可读。
- **制品内容寻址**：BotVersion 用 `build_image_digest` 引用镜像，不暴露源码包 key 给运行容器。
- **运行容器只读文件系统**：`--read-only`，仅挂临时 `tmpfs`，Bot 无法写入更无法读邻容器。

> **防偷看的关键**：源码包（`source_bundle_key`）加密存对象存储；列表/榜单/对局 API **永不返回**他人源码、二进制、build log（build log 仅 owner 自见）。任何运行时、Observation、HTTP 头里都不出现其他 Bot 的标识或内容。这样即使两个 Bot 同局，也拿不到对方任何字节。

## 反作弊与异常检测（检测兜底，不指望防住全部）

- **动作校验**：引擎校验每个动作的合法性（合法动作集、冷却、边界、序列递增），拒绝即记 `suspect`。
- **统计检测**：异常胜率、动作时序、非法率、系统调用越阈（gVisor/auditd）、出口流量尝试 → 命中标 `suspect` 进人工复核。
- **延迟处置**：确认作弊后 `disqualify` + 回溯重算受影响对局与榜单。
- **可达性约束**：运行镜像禁止外联（`internal: true` 网络）、禁挂宿主 docker.sock；构建阶段做镜像扫描。

> 现实定位：**「Bot 源码不被读到」可以强保证**（靠两层沙箱 + 网络隔离）；**「Bot 通过行为蒸馏出对手风格」无法完全避免**，这是公开回放的固有代价——AI Arena / sc2bench 都选择公开回放（glass ladder），平台把它当特色而非漏洞。
