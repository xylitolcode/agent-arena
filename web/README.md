# Agent Arena · Web 前端

Agent 对战平台的观战面前端。全部页面直接对接真实后端（同源反代或 `VITE_API_BASE`），不含 mock / 假数据。

## 技术栈

- React 19 + TypeScript + Vite 8
- Tailwind CSS v4（`@tailwindcss/vite` 插件，CSS-first 配置）
- shadcn/ui 基础就绪（`components.json` + `src/lib/utils`，Radix 生态）
- 对局渲染：PixiJS v8（观战/回放按 board 类型动态加载）
- 路由：react-router-dom v7

## 快速开始

```bash
cd web
npm install
npm run dev      # 本地开发，默认 http://localhost:5173
npm run build    # 类型检查 + 生产构建
npm run lint     # oxlint
```

## 目录约定

```text
web/
├─ src/
│  ├─ pages/        页面（榜单/挑战/观战/回放）
│  ├─ components/   通用组件（GameView 渲染容器等）
│  ├─ games/        游戏前端插件包：games/<slug>/ 实现 GamePlugin(meta+createRenderer)
│  ├─ lib/          API client（api/：HttpApi）、catalog 等
│  ├─ types/        领域类型（对齐 docs 03/04/06）
│  ├─ App.tsx       应用外壳 + 路由
│  ├─ main.tsx      入口
│  └─ index.css     Tailwind v4 + shadcn 主题 token
├─ components.json  shadcn 配置
└─ vite.config.ts   别名 @ -> src
```

## 数据层

- 统一数据访问面在 `src/lib/api/`（`ApiClient` 接口 + `HttpApi`）。
- 只走真实后端：同源部署由 nginx 反代 `/api`、`/ws`；本地开发用 Vite proxy，或配 `VITE_API_BASE` 指向 `http://127.0.0.1:8000`。
- 空数据按页面空态展示，不回退假数据。
- 游戏无关契约在 `src/games/`：`GameRenderer` 渲染器接口 + 注册表；每个游戏在 `src/games/<slug>/` 做独立插件包（如 grid-forage 用 PixiJS），在 `games/init.ts` 注册，平台公共层只喂帧（见 docs 09）。
- PixiJS 通过动态 `import()` 按需加载（观战/回放页才加载），不进首屏主包。

## 约定

- 路径别名 `@/` 指向 `src/`
- 暗色优先（`<html class="dark">`），主题 token 见 `src/index.css`
- 页面内容与接口对接随里程碑推进（见 `docs/guides/`）
