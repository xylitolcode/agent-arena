# Agent Arena · Web 前端

Agent 对战平台的观战面前端。当前为 **M2 阶段空工程骨架**：工程 / 路由 / 布局 / 主题就绪，具体页面与后端接口尚未接入。

## 技术栈

- React 19 + TypeScript + Vite 8
- Tailwind CSS v4（`@tailwindcss/vite` 插件，CSS-first 配置）
- shadcn/ui 基础就绪（`components.json` + `src/lib/utils`，Radix 生态）
- 对局渲染：PixiJS v8（已安装，待接入）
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
│  ├─ components/   通用组件（含 GameView 渲染容器、PagePlaceholder）
│  ├─ games/        游戏前端插件包：games/<slug>/ 实现 GamePlugin(meta+createRenderer)
│  ├─ lib/          API client（api/：MockApi/HttpApi）、catalog 等
│  ├─ mocks/        mock 数据（榜单/对手/回放/实时帧）
│  ├─ types/        领域类型（对齐 docs 03/04/06）
│  ├─ App.tsx       应用外壳 + 路由
│  ├─ main.tsx      入口
│  └─ index.css     Tailwind v4 + shadcn 主题 token
├─ components.json  shadcn 配置
└─ vite.config.ts   别名 @ -> src
```

## 数据层与接口切换

- 统一数据访问面在 `src/lib/api/`（`ApiClient` 接口 + `MockApi` + `HttpApi`）。
- 默认 `mock`（内置假数据，接口未就绪也能跑）；接口就绪后设 `VITE_API_MODE=http` 并配 `VITE_API_BASE` 切到真实后端，调用方代码不变。
- 游戏无关契约在 `src/games/`：`GameRenderer` 渲染器接口 + 注册表；每个游戏在 `src/games/<slug>/` 做独立插件包（如 grid-forage 用 PixiJS），在 `games/init.ts` 注册，平台公共层只喂帧（见 docs 09）。
- PixiJS 通过动态 `import()` 按需加载（观战/回放页才加载），不进首屏主包。

## 约定

- 路径别名 `@/` 指向 `src/`
- 暗色优先（`<html class="dark">`），主题 token 见 `src/index.css`
- 页面内容与接口对接随里程碑推进（见 `docs/guides/`）
