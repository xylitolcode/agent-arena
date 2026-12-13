# control-plane 单机应用镜像。
# 只打包应用本体；PostgreSQL / Redis 走本机常驻宿主，不打进镜像（见 compose 环境变量）。
# 构建上下文 = 仓库根（compose 中 context: ..）。
#
# 本地 path 依赖链：control-plane -> arena-runner -> arena-engine + baseline-bots，
# 因此四个后端包目录都要拷入，uv sync 在 control-plane 目录解析相对 ../ 路径。

FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

# 默认不带 docker CLI：镜像瘦、不带宿主 root 能力。
# 需要提交评测走容器主路径时，用 deploy/docker-compose.eval.yml 以 WITH_DOCKER_CLI=1 重建。
ARG WITH_DOCKER_CLI=0
ARG DOCKER_CLI_VERSION=27.5.1
ARG DOCKER_CLI_ARCH=x86_64

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_NO_DEV=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/control-plane/src

WORKDIR /app

# 先拷本地 path 依赖包，再拷主包，最后 games/（插件扫描目录）与 docs（指南下发）
COPY engine/        /app/engine/
COPY baseline-bots/ /app/baseline-bots/
COPY runner/       /app/runner/
COPY control-plane/ /app/control-plane/
COPY games/        /app/games/
COPY docs/         /app/docs/

WORKDIR /app/control-plane

# 仅装运行依赖（--no-dev），本地路径包一并解析
RUN uv sync --no-dev

# 可选：静态 docker CLI（只有 opt-in 评测覆盖编排才需要）
RUN if [ "$WITH_DOCKER_CLI" = "1" ]; then \
      apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && \
      curl -fsSL "https://download.docker.com/linux/static/stable/${DOCKER_CLI_ARCH}/docker-${DOCKER_CLI_VERSION}.tgz" \
        | tar -xz -C /tmp && mv /tmp/docker/docker /usr/local/bin/docker && \
      apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* /tmp/docker; \
    fi

EXPOSE 8000

# PG_DSN / REDIS_URL / ARENA_GAMES_ROOT / ARENA_MATCH_DIR 由 compose 注入，此处不写死。
# 直接用 venv 的 uvicorn + PYTHONPATH=src，避免 uv run editable 加载到旧副本。
CMD ["/app/control-plane/.venv/bin/uvicorn", "control_plane.main:app", "--host", "0.0.0.0", "--port", "8000"]
