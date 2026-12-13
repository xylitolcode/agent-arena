# 前端 web 多阶段镜像：Node 构建 Vite 产物 → nginx 静态托管 + 反代 API/WS。
# 构建上下文 = 仓库根（compose 中 context: ..），dockerfile: web/Dockerfile。

FROM node:22-alpine AS build
WORKDIR /app

# 先装依赖，利用层缓存（lock 未变不重装）
COPY web/package.json web/package-lock.json ./
RUN npm ci

# 再拷源码构建。VITE_API_MODE 不注入：生产走同源 nginx 反代（见 nginx.conf）。
COPY web/ ./
# 生产必须走真实后端（同源反代）；不设则 getApi() 默认 mock。
ENV VITE_API_MODE=http
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
