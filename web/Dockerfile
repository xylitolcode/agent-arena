# 前端 web 多阶段镜像：Node 构建 Vite 产物 → nginx 静态托管 + 反代 API/WS。
# 构建上下文 = 仓库根（compose 中 context: ..），dockerfile: web/Dockerfile。

FROM node:22-alpine AS build
WORKDIR /app

# 先装依赖，利用层缓存（lock 未变不重装）
COPY web/package.json web/package-lock.json ./
RUN npm ci

# 再拷源码构建。生产走同源 nginx 反代（见 nginx.conf），无需额外环境变量。
COPY web/ ./
# 镜像内没有 python，跳过解耦检查门禁（build:app）；门禁在本地/CI 的 npm run build 里跑。
RUN npm run build:app

FROM nginx:1.27-alpine AS runtime
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
