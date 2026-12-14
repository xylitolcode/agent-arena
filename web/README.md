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
npm run build    # 先跑解耦检查门禁，再类型检查 + 生产构建
npm run lint     # oxlint
```

- 对另一套后端联调：`VITE_API_TARGET=http://127.0.0.1:8001 npm run dev`（vite 代理据此切换）。

## 目录约定

```text
web/
├─ src/
│  ├─ pages/        页面（榜单/挑战/观战/回放）
│  ├─ components/   通用组件（GameView 渲染容器等）
│  ├─ games/        游戏前端：内置 fallback 渲染器 + sandbox 加载器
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
- 游戏无关契约在 `src/games/`：`GameRenderer` 渲染器接口 + 注册表；游戏自带沙盘放 `games/<slug>/sandbox/`（动态加载），内置 `src/games/boards/*` 仅作 fallback。
- PixiJS 通过动态 `import()` 按需加载（观战/回放页才加载），不进首屏主包。

## 构建（带解耦门禁）

- `npm run build`：**先跑** `python ../scripts/check_platform_decoupling.py`（平台/游戏解耦硬约束），非 0 直接失败、不出包；通过后再 `tsc -b && vite build`。
- `npm run build:app`：只编译打包、跳过门禁（供 Docker 镜像内使用，镜像无 python）。

## 平台/游戏解耦规范

平台层（`src/pages`、`src/lib`、`src/components`、`src/games/types.ts`）不得出现具体游戏知识（游戏 slug、档位 id、后端事件正则、游戏专属 frame 顶层字段）。游戏专属渲染与文案放这些地方：

- 游戏自带沙盘：`games/<slug>/sandbox/`（`manifest.frontend.sandbox`，平台动态 import，不参与编译）；
- 沙盘可选顶层导出 `adapt.live` / `adapt.replay`（`arena.sandbox@1`）：把 raw WS 帧 / 回放 turn 归一成 ViewFrame 的**归一逻辑**归沙盘。平台取值链 = 沙盘 `adapt` → `board.frameFrom*`（fallback）→「沙盘不可用」；adapt 没导出或抛错静默回落 + warn，页面不白屏。存量 `board.frameFrom*` 仅作降级兜底，不再新增游戏分支。
- 内置回退渲染器：`src/games/boards/*`（**仅 fallback**，新增游戏不要再往这里加）；
- 渲染层文案：`src/games/boards/labels.ts`（bot 名 / 事件翻译）；游戏帧类型：`src/games/boards/frames.ts`。

个别确需放行的行，加行内注释：`// platform-decoupling-ok: 理由`。详见 `GAME-DEV.md`「平台插槽与沙盘归属（硬约束）」。

## 约定

- 路径别名 `@/` 指向 `src/`
- 暗色优先（`<html class="dark">`），主题 token 见 `src/index.css`
- 页面内容与接口对接随里程碑推进（见 `docs/guides/`）
