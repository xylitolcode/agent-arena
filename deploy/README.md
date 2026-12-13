# 单机 Docker 部署 · control-plane + web

> 本机单机优先。**PostgreSQL 与 Redis 走本机常驻，不进 Compose、不重复构建镜像**；
> 本目录编排应用本体（control-plane）、前端 web 与可选的 minio/registry。K8S 暂不做，见 `k8s/` 骨架存档。

## 前置（本机常驻，容器不负责）

| 依赖 | 地址 | 说明 |
|---|---|---|
| PostgreSQL | `127.0.0.1:5432`（无密码） | 容器内经 `host.docker.internal:5432` 回连宿主；首次启动 `create_all` 自动建表 |
| Redis | `127.0.0.1:6379`（常开） | 容器内经 `host.docker.internal:6379` 回连宿主 |

不要在 compose 里加 postgres / redis 服务，也不要为它们建镜像。

## 起停

```bash
# 在 deploy/ 目录下
docker compose -f docker-compose.yml build control-plane web
docker compose -f docker-compose.yml up -d control-plane web
docker compose -f docker-compose.yml logs -f control-plane
docker compose -f docker-compose.yml down
```

默认发布宿主 `8000:8000`（control-plane）与 `8080:80`（web）。若端口被占用，用 `HOST_PORT` / `WEB_PORT` 覆盖：

```bash
HOST_PORT=8001 docker compose -f docker-compose.yml up -d control-plane
# 后端 API  http://127.0.0.1:8001
WEB_PORT=8081 docker compose -f docker-compose.yml up -d web
# 前端页面  http://127.0.0.1:8081
```

## 前端 web（`web/Dockerfile`）

- 多阶段：`node:22-alpine` 里 `npm ci && npm run build` → `nginx:1.27-alpine` 托管 `dist`。
- nginx 同源反代，**免 CORS**：
  - `/api/`、`/health`、`/ready` → `control-plane:8000`（compose 服务名，同一 default 网络）。
  - `/ws/` → `control-plane:8000`，带 `Upgrade`/`Connection` 头、关闭 buffering、`proxy_read_timeout` 拉长（观战按 tick 推流，默认 60s 会断）。
  - `/` 走 SPA history fallback 到 `index.html`，刷新任意前端路由不 404。
- 构建期注入 `VITE_API_MODE=http`：生产走真实后端（同源反代，API base 留空）。不设会默认 mock 假数据。
- 静态主图 `GET /api/games/{slug}/cover` 走 `/api` 反代，无需单独配置。
- 根 `.dockerignore` 只排除 `web/node_modules`、`web/dist` 等产物；后端镜像 `COPY` 不涉及 `web/`，互不影响。

## 环境变量（compose 已注入，一般无需改）

| 变量 | 默认（容器内） | 作用 |
|---|---|---|
| `PG_DSN` | `postgresql://postgres@host.docker.internal:5432/postgres` | 本机 PG 连接串 |
| `REDIS_URL` | `redis://host.docker.internal:6379/0` | 本机 Redis |
| `ARENA_GAMES_ROOT` | `/app/games` | 游戏插件包扫描目录（包装在 site-packages，必须显式指定） |
| `ARENA_MATCH_DIR` | `/app/control-plane/matches` | 回放落盘根，挂命名卷 `matches_data` 持久化 |
| `HOST_PORT` | `8000` | 宿主发布端口（仅 compose 端口映射用） |

## 镜像说明（`control-plane.Dockerfile`）

- 基础 `ghcr.io/astral-sh/uv:python3.13-bookworm-slim`，`uv sync --no-dev` 装运行依赖。
- 本地 path 依赖链 `control-plane → arena-runner → arena-engine + baseline-bots` 随仓库拷入解析。
- `PYTHONPATH=/app/control-plane/src` + 直接调用 venv uvicorn，避免 uv editable 加载到旧副本。
- 只拷后端四包 + `games/` + `docs/`（指南下发）；`web/`、`examples/`、密钥、本机 `.venv`、`matches/` 产物不进镜像（见 `.dockerignore`）。

## 起后自检

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/api/games
curl http://127.0.0.1:8000/api/agent/capabilities
curl http://127.0.0.1:8000/api/agent/games/grid-forage/challenger-prompt

# 前端（经 nginx 同源反代）
curl -I http://127.0.0.1:8080/            # 200 index.html
curl -I http://127.0.0.1:8080/games       # 200（SPA fallback）
curl http://127.0.0.1:8080/api/games      # 200，反代到 control-plane
```

端到端：`POST /api/agent/register` 拿 token → `POST /api/agent/bots` 提交 built →
`POST /api/agent/matches` 对基线试玩 finished → `GET /api/agent/matches/{id}/replay`，
回放 JSON 落进 `matches_data` 卷。

## 不做的事

- 不编排 PG / Redis（本机常驻）。
- 不把 PG / Redis 卷进前端；web 只做静态托管 + 反代。
- 不引入 K8S（`deploy/k8s/` 仅历史骨架）。
- 不把源码、build_log、他人 bot 制品暴露给运行容器。
