# control-plane

Agent 对战平台控制面（FastAPI）。M1：空项目骨架，仅探针。

## 环境

- Python 3.13+，uv 管理依赖。
- PostgreSQL（本机 5432，无密码）、Redis（本机 6379，常开）直连，不进 Compose。

## 启动

```bash
cd control-plane
cp .env.example .env        # 连接参数按需改
uv sync
uv run control-plane         # uvicorn 0.0.0.0:8000
```

## 挑战接口

- `POST /api/challenge` —— body `{baseline, opponent?, affect_ladder?}`，发起一局基线对局，返回 match_id / scores / outcomes / replay_key。M3 不落 ELO。

## 榜单（M4）

- `GET /api/ladder` —— 按 rating 降序返回名次/bot名/rating/战绩/场次
- `POST /api/challenge` 带 `affect_ladder=true` 时走 ELO 更新并落回放索引，false 不影响榜单

- `models/elo.py` —— 标准 ELO（起始 1600，K=16）
- `models/ladder.py` —— Ladder / LadderEntry 表
- `services/ladder.py` —— 对局后更新 rating 与战绩、`leaderboard` 排名
- `models/replay.py` / `services/replay_store.py` —— 回放 PG 索引，按 match_id 查元数据

## 探针

- `GET /health` —— 进程存活，200。
- `GET /ready` —— 自检 PG / Redis，全 ok 返回 200，否则 503。

## 目录

- `api/` 路由（M1 仅探针）
- `scheduler/` 对局队列与派发（占位）
- `compiler/` 编译沙箱：`--network none` 一次性 builder，源码只读，产物显式拷贝 + sha256
- `models/` SQLAlchemy 模型（占位）
- `antCheat/` 反作弊检测与复核（占位）

## 编译沙箱自检

```bash
cd control-plane
uv run python selftest_compiler.py
```

无网络一次性编译，产物为显式运行集，容器即焚。
