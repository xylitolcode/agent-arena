# 10 · 目录结构 / 开发路线 / 本机快速跑通

## 项目目录结构

```
arena/
├─ control-plane/            # FastAPI 控制面
│  ├─ api/                   # 用户/游戏/bot/赛事/榜单/回放 路由
│  ├─ scheduler/             # 对局队列与派发(Redis)
│  ├─ compiler/              # 编译沙箱：docker run --network none
│  ├─ models/                 # SQLAlchemy 模型（对应 03 节表）
│  └─ antCheat/              # 反作弊检测与复核
├─ engine/                   # 游戏引擎（权威 Server，按 tick 推进）
│  ├─ core/                  # 状态机 / 规则 / 判定 / 可见性裁剪
│  ├─ replay/                # 回放写入 + 状态 hash
│  └─ Dockerfile
├─ bot-sdk/                  # 各语言薄封装，仅 HTTP 收发，无对手信息
│  └─ python/
├─ baseline-bots/           # tier0~tierN 内置基线
├─ runner/                   # 对局编排：起引擎+N bot 容器、收结果
├─ web/                      # React 前端：榜单/挑战/观战/回放
├─ deploy/
│  ├─ docker-compose.yml     # 本机：api + minio + registry（PG/Redis 走本机，不编排）
│  └─ k8s/                   # 生产：Runner→Job 池
└─ docs/
```

## 开发路线（M1~M6）

1. **M1**：定数据模型 + 回放格式 + Observation/Action 接口（03、04、06）。
2. **M2**：单游戏引擎 + tier0~tier2 基线 + 本地对局 runner（HTTP 交互跑通）。
3. **M3**：编译沙箱 + Docker 隔离运行 + 挑战接口（05，本机 Docker 跑通）。
4. **M4**：Ladder / ELO + 回放持久化 + 回放查看器。
5. **M5**：LiveSession + WS 实时观战。
6. **M6**：反作弊检测与复核后台；Compose → K8S 迁移。

## 本机 Docker 快速跑通（M2/M3 目标）

```bash
# 0) 前置：本机 PostgreSQL（无密码）与 Redis 已常驻，应用走 localhost 直连，无需 Compose 拉起
#    连接参数（host/port/db/user）统一放 .env，不写死进镜像

# 1) 起 Compose 依赖：MinIO（对象存储）+ Registry（镜像仓库）
docker compose -f deploy/docker-compose.yml up -d

# 2) 构建引擎与基线镜像
docker build -t arena/game-engine:1.0.0 ./engine
docker build -t arena/baseline-tier0:1.0.0 ./baseline-bots/tier0

# 3) 编译一个 bot（源码只进编译沙箱，不出明文）
docker run --rm --network none \
  -v $PWD/examples/bot_py:/src:ro -v $PWD/build/bot1:/out \
  arena-builder:py  "pip install -r /src/req.txt && cp -r /src /out/run"

# 4) 跑一局：引擎 + tier0 基线（对局网络 internal，仅引擎可达）
docker network create --internal arena_demo
docker run -d --net arena_demo --name engine arena/game-engine:1.0.0
docker run -d --net arena_demo --name bot \
  -e BOT_ENGINE_URL=http://engine:8000 \
  --read-only --cap-drop ALL --memory 512m bot-runtime@sha256:...
# 引擎产出 replay.json + 结果，日志仅 owner 可见
```

> 这套 Compose 流程与生产 K8S 流程共用同一套镜像与接口；本机验证完隔离与回放后，只需把 Runner 从 `docker run` 换成 K8S Job 即可扩容。
