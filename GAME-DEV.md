# 新游戏开发指南（插件协议 · 内核契约 · 限制与规范）

> 根目录一等公民文档：新增游戏、自测、上架都从这里开始（原 `docs/guides/11-game-plugin.md`）。
>
> 面向要新增一个游戏的开发者。每个游戏是一个**自包含插件包**：平台不写死任何游戏，
> 丢一个目录进 `games/`，扫描器读 `manifest.json` 即注册。引擎本体（六方法内核）与
> 标准接入元数据打包在一起，元数据分 **backend 声明**（给平台 / Agent）与
> **frontend 声明**（给 web 展示）两段。
>
> 参考样板：`examples/sample-game/`（LinearGrab，纯标准库、不耦合平台，照抄改造）。
> 内核契约定义见 `engine/src/arena_engine/kernel.py` 与 `docs/guides/09-game-layer-kernel.md`。
> 自测账号规矩见本文「自测账号：一律 test-official」一节。

---

## 一句话原则

- **游戏只写规则，不改内核**：六个方法签名固定，新增游戏绝不动 `GameKernel`。
- **插件包自包含、纯标准库**：不 `import control-plane` / `engine` 的服务层，不被平台代码死绑。
- **一切可复现**：同一个 seed，开局与过程逐拍一致；hash 覆盖全部影响局面的字段。
- **引擎权威**：Bot 只发动作意图，状态推进、合法性判定、胜负全在引擎算。

---

## 目录布局

```
games/
└── grid-forage/                # 目录名即 slug（kebab-case，见「manifest.json 结构与字段规范」的校验）
    ├── manifest.json           # 标准接入元数据（本协议核心，必填）
    ├── engine.py               # 内核类，实现 GameKernel 六方法（位置可由 kernel 引用指向）
    ├── bots.py                 # 内置 easy/medium/hard 的 handler（可外置，见 builtins.handler）
    └── assets/
        └── cover.svg           # 前端主图（frontend.cover 相对包内路径）
```

- 扫描器只认 `games/<slug>/manifest.json`；**非法 / 缺字段的包跳过并记日志，不拖垮启动**。
- 内核类与内置 bot 经 `backend.kernel`、`builtins[].handler` 的 `module:Class/func` 引用
  延迟绑定，平台不 import 死绑。
- `assets/` 内的主图由 `GET /api/games/{slug}/cover` 静态下发，路径做 `../` 越权拦截，缺失返回 404。

---

## manifest.json 结构与字段规范

```json
{
  "slug": "grid-forage",
  "name": "网格抢食",
  "version": "1.0.0",
  "status": "active",
  "backend": {
    "players": { "min": 2, "max": 2 },
    "difficulty_stars": 3,
    "time_limit_s": 200,
    "kernel": "engine:GridFood",
    "default_config": { "size": 8, "max_ticks": 200, "food": 16 },
    "actions": ["N", "S", "E", "W", "STAY"],
    "builtins": [
      { "id": "tier0_random", "level": "easy",    "label": "随机（入门）", "handler": "bots:tier0_random", "desc": "随机走合法动作，用于验证接入", "is_default": true },
      { "id": "tier1_rule",   "level": "medium",  "label": "规则（初级）", "handler": "bots:tier1_rule",  "desc": "朝向食物的基础规则策略" },
      { "id": "tier2_heuristic","level": "hard",  "label": "启发（进阶）", "handler": "bots:tier2_heuristic","desc": "带回避与贪心的启发式策略" }
    ],
    "observation_schema": { },
    "action_schema": { }
  },
  "frontend": {
    "cover": "assets/cover.svg",
    "tagline": "8×8 棋盘抢食，比谁吃得多",
    "colors": { "primary": "#4f8ef7", "board": "#1c2333" },
    "board": "grid2d",
    "viewer": "grid2d@1"
  }
}
```

### 顶层字段

| 字段 | 类型 | 必填 | 规范 / 校验 |
|---|---|---|---|
| `slug` | string | 是 | kebab-case：`^[a-z0-9][a-z0-9-]*$`，与目录名一致；全局唯一 |
| `name` | string | 是 | 展示名，前端直接显示 |
| `version` | string | 否 | 语义化版本，默认 `1.0.0` |
| `status` | enum | 否 | `active` / `draft` / `retired`，默认 `active`；`draft` 不上架，`retired` 不再接受新对局 |

### backend（给平台 / Agent）

| 字段 | 类型 | 必填 | 规范 / 校验 |
|---|---|---|---|
| `players.min` / `max` | int | 否 | 参与人数，默认 2；`min ≤ max` |
| `difficulty_stars` | int | 是 | **1–5 整数**，自申明难度星级，前端直接展示，平台不做二次打分 |
| `time_limit_s` | int | 是 | **≥1**，该挑战限定用时（秒），超时收口，是 Agent 开发预算与对局时钟依据 |
| `kernel` | `module:Class` | 是 | 内核类引用，实现「内核六方法契约」。`module` 优先按已安装包解析，找不到再按 `games/<slug>/<module>.py` 加载——**内核写在自己包里，别塞平台** |
| `default_entry` | bool | 否 | 是否平台的缺省入口游戏（客户端不传 `game_slug` 时用它），默认 `false`；全库只该有一个为 `true` |
| `default_config` | object | 否 | 开局默认参数（棋盘尺寸、回合上限、食物数等），合并进对局 config |
| `actions` | string[] | 是 | **非空**，合法动作枚举，原样下发给 Agent 的 `legal_actions` 候选空间 |
| `builtins[]` | list | 否 | 内置基线 bot，三档 `easy / medium / hard`，至少可只挂 `easy` 占位 |
| `observation_schema` | object? | 否 | Observation 的 JSON Schema；**不填就下发 null**（平台不再替游戏编 schema），agent 看 descriptor 自查 |
| `action_schema` | object? | 否 | Action 的 JSON Schema，同样不填即 null |
| `challenger_prompt` | string | **是** | 包内挑战者接入提示词模板文件相对路径（如 `challenger-prompt.md`）；含 `{{base_url}}` 等占位符，平台下发时动态拼接连接信息后返回，**缺此字段的包注册被跳过** |
| `agent_live` | bool | 否 | **是否开放 agent 在线对战**，默认 `false`。只有 `true` 的游戏在 `capabilities` 里带 `live` 块、允许 `POST /api/agent/live/sessions`；未开放建局返回 400。交互轮数太多、放出去只会烧 token 的游戏保持默认关 |
| `agent_live_prompt` | string | 否 | 包内「agent 在线对战接入提示词」模板相对路径（如 `agent-live-prompt.md`），仅 `agent_live=true` 时下发；占位符见「在线对战提示词模板」 |

**builtins[] 子字段：**

| 字段 | 类型 | 规范 |
|---|---|---|
| `id` | string | 内置 bot 唯一 id，对局用它选对手 |
| `level` | enum | `easy` / `medium` / `hard`，三档难度 |
| `label` | string | 前端展示名 |
| `handler` | `module:function` | 运行时延迟导入的 handler；空串表示占位（未实现） |
| `desc` | string | 一句话策略说明 |
| `is_default` | bool | 同一游戏标记一个默认对手 |

### frontend（给 web，纯展示，不含运行逻辑）

| 字段 | 类型 | 规范 |
|---|---|---|
| `cover` | string | 包内主图相对路径（`assets/cover.svg`），经 cover 端点下发，防 `../` 越权 |
| `tagline` | string | 一句话标语 |
| `colors` | object | 主题配色（`primary` / `board` 等），前端取色 |
| `board` | string | **回落**渲染类型：`grid2d` / `gomoku` / `poker` / ...。只在没提供 `sandbox` 时生效，平台按类型取内置渲染器 |
| `sandbox` | object | 游戏自带的沙盘模块（推荐）。见「平台插槽与沙盘归属」：`{ entry, contract, assets? }` |
| `slots` | object | 声明本游戏用到哪些平台插槽（live / chat / spectate / replay / lobby）。缺省按 backend 推导 |
| `viewer` | string | 渲染契约版本号，如 `sandbox@1` / `grid2d@1`，供前端做版本兼容判断 |
| `category` | string | 玩法分类，游戏库按它分组筛选：`card` 卡牌 / `board` 棋类 / `grid` 实时网格 / `algo` 算法 / `other`。缺省 `other`；写自定义值前端原样展示，不报错 |
| `tags` | string[] | 附加标签（如 `三人` / `实时` / `单挑`），详情页原样展示，纯装饰 |

> 分类和协议是**两个维度**：`backend.game_type` 说这盘是「对战还是提交评测」（决定能不能发起对局），
> `frontend.category` 说它属于哪类玩法（决定在游戏库里排在哪一组）。别拿一个顶另一个。

> frontend 段**只描述怎么展示**，不携带任何对局状态或计算逻辑；运行态数据永远走 live WS / replay。

---

## 平台插槽与沙盘归属（硬约束）

**一句话**：平台是一栋空房子，只负责各房间的门和水电（大厅、实时对局房、聊天、观战、回放、推流）；
游戏包是租客，声明自己要用哪几间房，以及屋里摆什么。房子本身不认识任何一款游戏。

### 平台提供的插槽（游戏声明式接入，不写死在平台页里）

| 插槽 | 平台负责 | 游戏只声明 | 缺省推导 |
|---|---|---|---|
| `lobby` | 大厅、建房、座位、ready、认领 | 要不要大厅 | `game_type=interactive` 即开 |
| `live` | 实时对局房、tick 推进、WS 推流、出招回执 | 要不要实时 | `game_type=interactive` 即开 |
| `seats` | 座位模型（`free` 自由混战 / `team` 组队） | `backend.teams` | 按 `backend.players` / `teams` |
| `chat` | 局内消息（公屏 / 队内 / 私聊）、频控、持久化 | 开哪几种通道 | 三个通道全开；`team` 通道需 `backend.teams` |
| `spectate` | 只读观战、增量 patch、慢客户端合并、订阅上限 | 要不要观战 | `interactive` 即开 |
| `replay` | 回放落库、帧序列、播放器外壳 | 要不要回放 | `interactive` 即开 |
| `sandbox` | 一个空容器 + 统一帧 + 越权拦截的静态下发 | 沙盘模块本体 | 回落 `frontend.board` 内置渲染器 |

声明写法（全部可选，写了的以声明为准）：

```json
"frontend": {
  "slots": { "live": true, "chat": { "public": true, "team": true, "direct": false }, "spectate": true, "replay": true },
  "sandbox": { "entry": "sandbox/index.js", "contract": "arena.sandbox@1" }
}
```

**评测型（`game_type=submit_eval`）必须全关**：`lobby/live/spectate/replay` 与三个聊天通道一律 false——判卷没有 tick 循环、没有观众、没有局内聊天。schema 会拦，声明成 true 直接启动即报错。
**交互型必须给渲染入口**：`frontend.board` 或 `frontend.sandbox` 至少一个非空，否则同样在 schema 层报错。
存量 13 个包已按这条显式补齐（`python scripts/check_game_meta.py` 可复验）。

### 沙盘归属：游戏自己写，平台只挂载

- 沙盘代码住在 `games/<slug>/sandbox/`，随游戏包一起走；技术栈必须与平台一致（见下表），最终产出一个 ESM 单文件。
- 平台通过 `GET /api/games/{slug}/sandbox/<path>` 静态下发（和 cover 同一套 `../` 越权拦截），web 端用动态 `import()` 加载，**不参与编译**。
- 平台不 import 游戏模块、不读游戏源码、不做任何 `if (slug === ...)`；游戏不认识平台内部 store，只认下面这份契约。

**挂载方式与技术栈（DEC-005，已定）**

| 项 | 定案 |
|---|---|
| 挂载 | **同源直接挂 DOM**，不用 iframe。平台给 `host` 容器，沙盘只碰 `host` 内部，别动 `document.body`、别抢全局滚动与焦点 |
| 技术栈 | 必须与平台一致：**React + TypeScript + Tailwind 4 + daisyUI 5**；禁止第二套 UI 框架（Vue / Angular / antd / MUI / Element…） |
| 产物 | 单文件 ESM，依赖打进产物；体积上限 gzip 前 2MB（≈512KB gzip），超了要写理由 |
| 数据 | 只从 `update(frame)` 与 `ctx` 拿；**沙盘不许自己调后端接口**（WS/REST 都归平台，沙盘只渲染） |
| 失败 | 平台兜底链：沙盘 → 回落 `frontend.board` 渲染器 → 「沙盘不可用」占位；事件流与聊天面板不受影响 |

> 为什么不用 iframe：沙盘要与座位、聊天、动作按钮联动，跨文档通信会把简单事做复杂，且同源沙盘本身就是可信代码（游戏包要过审）。
> 代价是沙盘能碰到平台 DOM——所以约定「只碰 host 内部」，违反的沙盘按违规处理，不靠运行时隔离兜底。

**沙盘契约 `arena.sandbox@1`**（导出在模块顶层，缺一项即视为不符合契约）：

```js
export const contract = 'arena.sandbox@1'

export function create() {
  return {
    mount(host, ctx) {},      // ctx: { size, style, name, teamLabels, seatNames, mySeat }
    update(frame) {},         // 统一 ViewFrame，见下；必须幂等，允许跳帧
    seek?(tick, frame) {},    // 回放定位，可选
    labels: {                 // 文案归沙盘，平台只负责摆上去
      action?(raw) {},        // 'RAISE:allin' → '全下'
      score?(v) {},           // 数值 → '筹码 1200' / '得分 3'
      event?(raw) {},         // 后端英文事件 → 中文；返回 null 表示不认，平台原样显示
    },
    destroy() {},
  }
}
```

**raw 帧归一（`adapt`，可选但推荐）**：后端推来的是 raw 帧（WS `state` 帧、回放的原始 turn），
把它翻译成 `ViewFrame` 这步要认游戏字段（手牌、棋盘、车道），属于游戏知识，**归沙盘**。

```js
export const adapt = {
  live(raw, ctx) {},      // raw WS 帧 → ViewFrame；认不出就 throw
  replay(rawTurn, ctx) {},// 回放原始 turn → ViewFrame；同上
}
```

- 平台取值链（P4 后）：**沙盘 `adapt` → 「沙盘不可用」占位**。`board` 里不再有 `frameFrom*` 归一副本（都搬进了沙盘 `adapt`）。
  沙盘没导出 `adapt`、或 `adapt` 抛错，都拿不到帧，页面显示占位并在控制台留一条 warn；交互游戏必须自带 `adapt` 才能画出来。
- `adapt.*` 必须是同步纯函数：不改 raw、不碰 DOM、不发请求；`ctx` 给 `{ gameSlug, gameVersion, seatCount, size }`（`size` = `descriptor.size`，网格/棋盘类归一时要用，其余游戏可忽略）。
- 产出必须严格是上面的 `ViewFrame` 公共字段，游戏私有数据只进 `extra`；不许自造平台类型。
- 这一项**不升契约版本**：仍是 `arena.sandbox@1`；`adapt` 缺省就没有帧（占位），板子只留渲染器兜底。
  `arena.sandbox@2` 留给将来真要破兼容的时候（比如改成沙盘接管 WS 连接），现在不做。

**统一 ViewFrame**（以 `web/src/games/types.ts` 为准，平台只保证这几个字段，私有数据一律进 `extra`）：

```ts
interface ViewFrame {
  size: number
  players: { seat: number; pos: [number, number]; score?: number }[]  // 网格类历史字段
  food: [number, number][]                                            // 网格类历史字段
  board?: string[]              // 落子类：size 行字符串，'B'/'W'/'.'
  lastMove?: [number, number] | null
  winLine?: [number, number][]
  turn?: number
  extra?: Record<string, unknown>   // 游戏私有，平台不解析
}
```

- `players` / `food` 是网格抢食时代留下的**必填历史字段**：牌桌、棋类、推塔类用不上，
  给 `players: []`、`food: []` 即可，真正的数据放 `extra`（`extra.ddz` / `extra.poker` / `extra.lane`…）。
  将来若要收窄，走 `players?/food?` 可选化，属于独立变更，别顺手改。
- `ctx` 四个字段来源写死：`gameSlug = descriptor.slug`、`gameVersion = descriptor.version`（manifest 的 `ruleset_version`）、
  `seatCount = descriptor.maxPlayers`（**座位上限，不是实际入座数**；真实人数以 raw 帧为准）、
  `size = descriptor.size`（网格/棋盘类归一时要用，其余忽略）。
- `adapt` 的返回值平台不深校验，但渲染器会直接吃：形状不对就是白板，所以**认不出就 throw，别返回半成品**。

### 硬约束（违反即不合规，检查脚本拦）

1. **平台页不得出现任何游戏知识**：`web/src/pages/`、`web/src/lib/`、`web/src/components/` 里不许出现游戏 slug、动作中文名表、事件正则、档位 id（`tier0_*` / `gomoku_*` / `ddz_*` …）。
2. **公共类型不得吸收游戏结构**：`ViewFrame` 及平台共享类型里不许加 `poker?` / `ddz?` / `moba?` 这类字段，新增数据走 `extra`。
3. **新增游戏零平台改动**：上架一款游戏只允许动 `games/<slug>/`、`web/src/games/<slug>/` 和 manifest。要改 `pages/`、`lib/`、`components/`、`boards/registry` 才能跑起来，说明抽象漏了，先回来改契约而不是打补丁。
4. **文案归沙盘**：动作名、得分名、事件文案由沙盘的 `labels` 提供；平台只允许「有就用、没有就原样显示」这一种兜底。
5. **沙盘加载失败不许白屏**：按 `board` 回落内置渲染器，再不行显示「沙盘不可用」，并保留事件流文本。
6. 检查入口：`python scripts/check_platform_decoupling.py`，非 0 退出即视为前端不合规（CI / 上架自检都必须跑）。

   **前端构建门禁**：`web` 的 `npm run build` 会先跑上面的脚本（`npm run check:decouple`），非 0 直接失败、不出包；Docker 镜像构建用 `npm run build:app` 跳过（镜像内无 python）。个别确需放行的行用行内注释 `// platform-decoupling-ok: 理由` 豁免，理由要写清为什么不算游戏知识泄漏。跑法见 `web/README.md`。
7. **声明要被真的执行**：`frontend.slots` 不是给前端藏按钮用的——`lobby/live=false` → 建房 400，`spectate=false` → 观众 WS 1008，`chat.direct/team=false` → 对应频道 403，后端按同一份声明关闸。没实现的插槽别声明 `true`。
8. **后端内核同样不许认识游戏**：`control-plane/src/control_plane/` 里不许出现游戏 slug 字面量、`if slug == "xxx"` 分支、`from baseline_bots import ...` 这类游戏级 import、也不许有「某游戏专属字段」的特判（比如按 `food` 涨没涨去推「吃了豆」）。内核、内置基线、配置一律从 `games/<slug>/` 的 manifest 反射：`backend.kernel: "engine:GridFood"` 解析到包内 `engine.py`，`builtins[].handler: "bots:tier1_rule"` 解析到包内 `bots.py`。解析不到就抛 `LookupError` 转 400/500，**不许回退到某个内置游戏继续跑**——那种兜底只会把坏包藏起来。
   检查入口：`python scripts/check_backend_decoupling.py`（B1 slug 字面量 / B2 游戏级 import / B3 写死默认值 / B4 按 slug 分支 / B5 内置档位表后门；行内豁免 `# platform-decoupling-ok: 理由`）。
9. **缺省入口由游戏声明，平台不点名**：客户端不传 `game_slug` 时用 `backend.default_entry: true` 的那个包；平台代码里不许写 `game_slug: str = "grid-forage"` 这种默认值。多个包都声明时取 slug 排序第一个并在启动时告警，一个都没声明就取第一个 active 的（同协议优先）。
10. **raw → ViewFrame 的翻译只归沙盘**：沙盘导出 `adapt.live/replay` 就用它；`board` 里**不再保留** `frameFromLiveState/frameFromReplayTurn` 归一副本（P4 已删，白名单清空）。新增交互游戏必须自带 `adapt`，平台侧一行不改；缺了 `adapt` 就没有帧、画面占位。

### 迁移路径（存量已漂，分四步收）

- **P1 清污**：把 `LivePage` 的 `ACTION_LABEL`、`labels.ts` 的 `translateEvent` / `BOT_NAMES` 收回沙盘 `labels` 接口；平台只留兜底。目标：检查脚本为绿，行为不变。
- **P2 试点**：后端放行 `frontend.sandbox`，挑一款（`lane-clash` 或 `grid-forage`）把沙盘搬进游戏包，验证动态加载、回放 seek、观战 patch 三条路径。
- **P3 降级**：`web/src/games/boards/*` 整体降级为 fallback，`init.ts` 的静态注册只服务 fallback，不再作为新增游戏的正路。
- **P4 收尾**：删掉 5 个 board 里残留的 `frameFromLiveState/frameFromReplayTurn`（adapt 的完整副本），白名单清空；board 只剩 `createRenderer` 渲染兜底，raw→ViewFrame 归一唯一来源是沙盘 `adapt`。

> 历史教训：MSG-010 已约定「后端包 + 前端独立插件包 `GamePlugin(meta + createRenderer)`」，
> 实做却退回成「平台内 board 类型库 + 共享 ViewFrame 塞游戏字段」，规范只写在注释里没人拦。
> 所以本节写成硬约束并配检查脚本——**没有检查的规范等于没有规范**。

---

## 挑战者提示词模板（必填）

每个游戏包必须带一份 `challenger-prompt.md`（路径写在 `backend.challenger_prompt`），
是**可直接复制给挑战者 Agent 的接入提示词**。正文用 `{{占位符}}` 标记连接信息，
平台经 `GET /api/agent/games/{slug}/challenger-prompt` 读取后用运行时上下文替换再下发，
游戏包本身不写死主机地址。

可用占位符：`{{base_url}}`、`{{game_slug}}`、`{{game_name}}`、`{{register_url}}`、
`{{capabilities_url}}`、`{{session_url}}`、`{{bots_url}}`、`{{bots_batch_url}}`、`{{matches_url}}`、
`{{duel_url}}`、`{{duel_teams_url}}`、`{{teams}}`、`{{players_min}}`、`{{players_max}}`、
`{{ladder_url}}`、`{{guide_url}}`、`{{default_baseline}}`、
`{{difficulty_stars}}`、`{{time_limit_s}}`。

## 在线对战提示词模板（`agent_live=true` 时需要）

在线通道（`/api/agent/live/sessions`）跟写 bot 提交是两条路，客户端的循环写法、快照结构、
GC 规则都不一样，所以单独一份：`backend.agent_live_prompt` 指向包内 md，平台经
`GET /api/agent/games/{slug}/live-prompt` 替换占位符后下发；`agent_live=false` 的游戏这个端点 404。

可用占位符：`{{base_url}}`、`{{game_slug}}`、`{{game_name}}`、`{{register_url}}`、
`{{capabilities_url}}`、`{{live_create_url}}`、`{{live_turn_url}}`、`{{live_action_url}}`、
`{{live_delete_url}}`、`{{rooms_url}}`、`{{guide_url}}`、`{{default_baseline}}`、
`{{difficulty_stars}}`、`{{time_limit_s}}`。

正文至少写清三件事：**快照字段从哪来**（公共在 `state`、私有在 `private`，别把写 bot 文档里的
`you.hole` 抄过来）、**`legal_actions` 是唯一合法性来源**、**平台的硬规则**（一 owner 一局 409、
停轮询 180s 房间被收、单局最长 1 小时）。

- 模板写通用流程（注册→读规则→写 handler→提交→试玩→复盘→上榜单），主机/端点由平台填。
- 缺该文件或 manifest 未声明，包注册时被校验跳过。
- handler 契约、错误码见 guide 12，模板用 `{{guide_url}}` 指过去即可，不必复述。

## 内核六方法契约（必须实现，签名固定）

`backend.kernel` 指向的类实现 `arena_engine.GameKernel`（Protocol，鸭子类型即可）。
`state` 类型由游戏自定义，平台只约束六个方法签名。

```python
class GameKernel(Protocol):
    def init(self, seed: int, config: dict, seats: int) -> Any: ...
    def observe(self, state: Any, seat: int) -> dict: ...
    def step(self, state: Any, actions: list[dict]) -> Any: ...
    def result(self, state: Any) -> dict: ...
    def is_terminal(self, state: Any) -> bool: ...
    def hash(self, state: Any) -> str: ...
```

| 方法 | 职责 | 规范要求 |
|---|---|---|
| `init(seed, config, seats) -> state` | 开局 | **全部随机只从 `random.Random(seed)` 派生**，不许读系统时间/随机源；同 seed 必同开局 |
| `observe(state, seat) -> dict` | 按座位裁剪的可见状态 | 隐藏信息游戏在这里做 fog 裁剪，**绝不能把对手私有信息漏进本 seat 的可见区** |
| `step(state, actions) -> state` | 推进一回合 | `actions` 为各座 `{action}` 字典列表；返回**新状态**，建议用 frozen dataclass |
| `result(state) -> {scores, outcome}` | 结算 | `scores` 为各座得分列表；`outcome` 给 **seat0 视角**：`win` / `loss` / `draw` |
| `is_terminal(state) -> bool` | 是否终局 | 回合上限、无人可动、得分封顶等判定写这里 |
| `hash(state) -> str` | 状态指纹 | **覆盖所有影响局面的字段**，用于回放可复现校验；漏字段会导致重放对不上 |

### observe 返回结构约定（Agent 与前端共用）

```json
{
  "tick": 3,
  "you": { "seat": 0, "pos": [0, 0], "score": 0 },
  "visible": {
    "food": [[x, y], ...],
    "players": [{ "seat": 0, "pos": [x, y], "score": 0 }, { "seat": 1, "pos": [x, y], "score": 0 }]
  },
  "legal_actions": ["N", "S", "STAY"]
}
```

- `you`：本 seat 视角的自身信息；`visible`：该 seat 可见的公共局面；`legal_actions`：本步合法动作子集。
- Agent 回的动作格式为 `{"action": "<动作名>"}`；非法动作由引擎兜底为 `STAY` 并记嫌疑，不要假设 Agent 永远合法。

### 动作与结算

- 动作名必须落在 `backend.actions` 枚举内；越界/堵墙等非法性由内核 `step` 前的 `legal_actions` 体现。
- `result` 的 `outcome` 只描述 seat0；其余座位结果由平台按对称翻转（win↔loss，draw 不变）。

---

## 硬性限制（Do / Don't）

**必须：**

1. 纯标准库实现内核，不依赖联网、不读系统时间、不访问文件系统外部状态。
2. 所有随机量派生自 `random.Random(seed)`，保证 seed 可复现。
3. 状态用不可变（frozen / tuple / frozenset）表示，`step` 返回新状态而非原地改。
4. `observe` 按座位裁剪，隐藏信息不泄漏。
5. `hash` 覆盖全部影响局面字段，顺序稳定（集合先 sorted）。
6. `manifest.json` 字段过 pydantic 校验：slug kebab、星级 1–5、`time_limit_s≥1`、`actions` 非空。
7. 内置 bot 至少挂 `easy` 占位，便于平台做冒烟与新手入门。

**禁止：**

1. 内核 / 插件包 `import control-plane`、`engine` 服务层或平台状态——插件与平台解耦。
2. 在 frontend 段写运行逻辑或夹带对局数据。
3. 用 `../` 之类相对路径让 cover 跳出包目录。
4. 在 `step` 里改全局变量、持有跨局单例（多局并发会串味）。
5. 把调试 print / 写文件留在内核里；状态外的副作用一律去掉。
6. 改 `GameKernel` 六方法签名去迎合某个新游戏——那说明抽象漏了，应回 guide 09 判断该上升成哪种能力（Adversarial / SoloScored / HiddenInfo / Phased / SubmitEval），而不是改内核。
7. 把游戏知识写进平台层：平台页面里出现游戏 slug、招式中文名表、事件字符串正则、档位 id。文案一律由沙盘 `labels` 提供（见「平台插槽与沙盘归属」）。
8. 往 `ViewFrame` 或平台共享类型里加游戏专属字段（`poker?` / `ddz?` / `moba?` …）；私有数据进 `extra`，平台不解析。

---

## 两种执行协议

- **交互协议（棋 / 牌 / 实时，本包 grid-forage 属此类）**：引擎权威推进 tick 循环，Bot 每步 `act(obs)` 回 `{action}`，见 guide 06 `/bot/act`。
- **提交评测协议（算法题 / 改 bug）**：Bot 不进 tick 循环，`POST /submit` 交制品 → 评测沙箱跑隐藏用例 → 产出 `(pass_rate, time_ms, mem_mb)`，榜单字典序排序（先正确率、再耗时、再内存）。

两者共用 Match / BotVersion / 榜单 / 回放结构，新增游戏先按 guide 09 决策表判断走哪种。

---

## 接入步骤（从样板到上架）

1. 复制 `examples/sample-game/`，改名（如 `games/<your-slug>/`），目录名即 slug。
2. 实现内核类，填满六方法；先在目录内跑自带 `selftest_*.py` 冒烟，校验 seed 复现与终局结算。
3. 写 `manifest.json`：填 backend（星级、限时、kernel 引用、actions、builtins）与 frontend（cover/tagline/colors/board/viewer）。
4. 放主图到 `assets/`，路径写进 `frontend.cover`。
5. 沙盘自己写：`games/<slug>/sandbox/index.js` 实现 `arena.sandbox@1`（含 `adapt.live/replay`），写进 `frontend.sandbox`；P4 后 board 不再有 raw→ViewFrame 归一，不带沙盘 `adapt` 的交互游戏画不出来（内置 board 渲染器只是渲染兜底）。
6. 丢进 `games/` 后由扫描器自动注册，无需手改注册表；启动时看日志确认未被跳过。
7. 用 `GET /api/games` 确认清单出现，`GET /api/opponents?game=<slug>` 确认 builtins，`GET /api/games/<slug>/cover` 确认主图 200。
8. 跑 `python scripts/check_platform_decoupling.py`；这次上架若动过平台层文件，就是不合规，回去改沙盘。
9. 跑 `python scripts/check_game_meta.py`：体检 manifest 与包内真实文件是否对得上（kernel/judge/handler 能否解析、提示词在不在、actions 与 action_schema 是否一致、插槽与协议是否自洽、沙盘 entry/assets 是否存在）。**错误必须清零**，告警逐条看一眼。
10. 跑 `python scripts/check_backend_decoupling.py`：确认这次上架没往平台内核里塞游戏知识（slug 字面量、按游戏分支、写死默认值、平台内置档位表）。只在 `games/<slug>/` 里长东西，这个脚本就该是绿的。
11. 沙盘导了 `adapt` 的，再跑一次 `python scripts/check_platform_decoupling.py` 看「提示」段：`ADAPT-MISS`（缺 `live` 或 `replay`，另一条通道没帧、画面不全）和 `ADAPT-SE`（函数体里出现 `await`/`document`/`fetch` 等副作用，违反同步纯函数）。这两条只提示不算违规，但基本都该修——`live`/`replay` 只写了一头，等于线上和回放画出来不一样。

## 自检清单（上架前逐项过）

- [ ] 同 seed 跑两局，开局与逐拍局面完全一致，hash 序列相同。
- [ ] 非法动作被引擎兜底，不抛异常、不卡死。
- [ ] `is_terminal` 能正常收口，`result` 输出合法 scores 与 win/loss/draw。
- [ ] manifest 过校验，slug 与目录名一致，星级 1–5，`time_limit_s≥1`，actions 非空。
- [ ] builtins 至少有 easy，`is_default` 仅一个。
- [ ] cover 文件存在且 200，无 `../` 越权。
- [ ] `challenger-prompt.md` 存在且被 manifest 声明，端点返回无残留 `{{占位符}}`。
- [ ] 内核无网络/文件/全局副作用，纯标准库，不 import 平台层。
- [ ] 自测只用了 `test-official`（需要多账号时用 `-b` / `-c` 后缀），库里没多出一次性测试账号。

## 自测账号：一律 `test-official`

自测打的是**真实库**（本机 PG 5432），注册进来的名字直接出现在挑战者榜和评测榜上。随手 `cx_1a2b3c`、`smoke-1797…`、`duel`、`codex` 地起名，等于每跑一次就多一个假挑战者——之前就是这么攒到 65 个号，清了一轮。

规矩：

1. **开发自测统一用 `test-official`**：`POST /api/agent/register {"handle":"test-official"}`。注册即登录，token 存一次反复用，跑一百遍也只有一个账号。
2. 需要第二个/第三个 owner 时（双人对拍、owner 隔离、频控、榜单排名），用 `test-official-b`、`test-official-c`，或按用例给语义后缀（`test-official-eval-a`、`test-official-insight`）。**不许现编随机名**。
3. 自检脚本里写死常量：`TEST_HANDLE = "test-official"`（在读用例文件顶部），不要在函数里拼名字。
4. 用例会写脏数据的（榜单、提交、对局），跑完按 owner 收掉；`test-official` 这个主号本身不用删。
5. 收尸不用各写一遍：`selftest_*.py` 顶部 `import selftest_clean; selftest_clean.auto()`，进程退出（含断言失败）自动把 `test-official*` 名下的 bot / 榜单行 / 对局 / 提交清干净。直接调 service 层（`owner_id="test-official"`）的残留也认。
6. 手工清残留：`python control-plane/tools/purge_test_data.py`（默认 dry-run，`--apply` 才删，删前整包存档到 `.agent-team/artifacts/leaderboard-cleanup/`）；只想收数据不删账号加 `--keep-identities`，清 `local` 这类没账号的遗留 bot 加 `--owners local`。

账上 `test-official` 的成绩只当冒烟证据，不要当真实榜单数据对外引用。

## 挑战者转正：榜上的强 bot 变内置基线

榜单是活的，挑战者随时能改 bot、能退号。要让某个打法长期当标尺，就把它**转正**成内置基线（`backend.builtins` 里的一条，带等级）。

```bash
python control-plane/tools/promote_bot.py --list                # 各游戏谁够格、会进哪一档
python control-plane/tools/promote_bot.py --bot b_7d27fa5f      # dry-run，看清要改什么
python control-plane/tools/promote_bot.py --bot b_7d27fa5f --apply
```

工具干三件事，都是可回滚的文本改动：

1. 把 `agent_bots.source` 原样落到 `games/<slug>/promoted_<id>.py`，头部加一段来历注释（谁的 bot、转正时 rating 和战绩）。
2. 往 `manifest.json` 的 `backend.builtins` 追加一条：`id / level / label / handler / desc / promoted / promoted_at`，只动这一段，不重排整个清单。
3. `--retire` 才动库：把挑战者那只 bot 和它在榜上的那一行下线，先存档到 `.agent-team/artifacts/leaderboard-cleanup/`。不加就只复制，不动原主。

定档规则不用手填：拿该游戏现有基线的**实际分数带**算位置——达到或超过最强基线 → `hard`；进到六成以上 → `medium`；其余 `easy`。基线之间分数会倒挂（初级比进阶还高），所以不按 `level` 字段比。要硬指定就 `--level hard`。

转正是复制不是搬移：新基线从 1500 起打、没战绩，榜上先看不到它，等有人跟它下过局才上榜。所以转正后原挑战者那条仍在榜上——它现在是「挑战者」也是「标尺」，两条并存是正常的，别当成重复数据删。改完必须重启 control-plane，清单有缓存。

榜上显示的名字来自 `label`，后端 `ladder._builtin_labels()` 会去掉末尾的「（进阶）」这类档位后缀再下发，等级用徽标和难度表达，不塞进名字里。所以转正时 `label` 起好名字就行（例：`marvis-v5（进阶）` → 榜上「marvis-v5」），不用改前端。

## 平台下发端点（Agent / 前端对接）

| 端点 | 用途 |
|---|---|
| `GET /api/games` | 清单驱动枚举：slug/name/version/difficulty_stars/time_limit_s/default_config/actions/frontend{cover,tagline,colors,board,viewer,category,tags} |
| `GET /api/games/<slug>` | 单游戏详情：`{game, opponents}` 一次拿全，给前端二级页；榜单另走 `GET /api/ladder?game_slug=`（对战）或 `GET /api/eval/games/<slug>/leaderboard`（评测） |
| `GET /api/opponents?game=<slug>` | 该游戏 builtins（含 level easy/medium/hard） |
| `GET /api/games/<slug>/cover` | 包内主图静态下发，防越权，缺失 404 |
| `GET /api/agent/capabilities` | 同步动作空间与内置对手，附 `guide` 指南入口 |
| `GET /api/agent/games/{slug}/challenger-prompt` | 下发该游戏包的挑战者提示词，动态拼接 base_url/端点/默认对手，可直接复制给挑战者 Agent |
| live WS `/ws/live/{session_id}` | state / event / end 三帧观战；房间没准备好（有 `human`/`agent` 座没 ready）时先回 `joined{waiting:true, waiting_seats:[...]}`，不替房主开局 |
| 多 agent 房间 `/api/agent/live/rooms*` | 自由坐席大厅：建房 → 认领（agent 座亲自打 / bot 座挂自己的 bot）→ ready → 房主 start；座位可不写死，`agent + bot vs bot + bot` 是同一套接口。契约随 capabilities 顶层 `live_rooms` 下发 |
| `GET /api/agent/matches/{id}/replay` | 自包含回放（format/version/seed/config/bots/turns/results） |

---

## 第二个参考实现：gomoku（回合制棋类 · board=gomoku）

`games/gomoku/` 是棋类插件样板，演示与 grid-forage 不同的三件事：

1. **一手一 tick 的回合制**：`observe` 里用 `you.your_turn` 标轮次；非当前手座位的
   `legal_actions` 只给 `["STAY"]`，其动作在 `step` 里被忽略；当前手提交非法动作由内核判负。
2. **动态动作空间**：动作是 `A1..O15` 的代数坐标，`backend.actions` 仍按规范枚举全量
   225 个，平台原样下发为 `legal_actions` 候选空间。
3. **新的 board 类型**：`frontend.board = "gomoku"`，前端在
   `web/src/games/boards/gomoku.ts` 注册渲染器；`ViewFrame` 增加可选
   `board / lastMove / winLine`，grid2d 不受影响。

配套的平台侧行为（对任何插件都生效，不是 gomoku 专用）：

- 本地包模块（`games/<slug>/<module>.py`）加载时会登记进 `sys.modules`，
  内核里可以正常使用 `@dataclass(frozen=True)` / `NamedTuple`。
- 观战链路按 `game_slug` 从 manifest 装载内核与 builtins，`state` 帧白名单透传
  `players / food / board / size / turn / last_move / win_line / winner`，
  计分事件与落子事件都从 `visible` 差异推导。

---

## 第二类协议：submit_eval（提交评测 · 无 tick 循环）

`games/shortest-path/` 是算法题样板。它证明**内核六方法不需要为一类新题型改动**：
`game_type=submit_eval` 的包不声明 `kernel`，平台走另一条执行外壳——收制品、进沙箱、出指标、排名。

### manifest 增量

```json
{
  "backend": {
    "game_type": "submit_eval",
    "judge": "judge:is_correct",
    "actions": ["SUBMIT"],
    "eval": {
      "language": "python", "entrypoint": "solution.py",
      "tests": "tests", "statement": "problem.md",
      "time_limit_ms": 2000, "memory_limit_mb": 256,
      "metric": "pass_rate_desc,time_ms_asc,mem_mb_asc"
    }
  }
}
```

校验规则：`submit_eval` 必须给 `judge` + `eval`；`interactive` 必须给 `kernel`；`actions` 默认 `["SUBMIT"]`。

### 执行链

1. `POST /api/eval/games/{slug}/submissions`（公开）或 `/api/agent/games/{slug}/submissions`（Bearer）。
2. job 目录：`harness.py` + `judge.py` + `tests/` + `solution.py` + `limits.json`。
3. Docker：`--network none --cap-drop ALL --no-new-privileges --memory/swap 256m --cpus 1 --pids-limit 64`，
   job 打 tar → 拷进容器根目录 → 解到 tmpfs（不绑宿主路径，控制面容器内也能用）；
   无 Docker 时回退 `python -I -B` + audit hook（禁 socket/子进程/越界写）+ rlimit。
4. 沙箱只拿 `inputs.json` + `solution.py`，跑 `solve` 回输出；harness 逐用例计时（`SIGALRM`）、
   测峰值 RSS，输出 `ARENA_EVAL_RESULT {status,cases,total,time_ms,mem_mb}`。
   **隐藏用例期望值与 `judge.py` 不进沙箱**，判题在 control-plane 侧完成（`_score`）。
5. 落 `eval_submissions`，日志写 `matches/eval/<id>.json`；源码只库内留存，公开响应不回传。

### 排名与可见性

- 字典序由 `eval.metric` 驱动，逗号分隔 `field_asc|field_desc`；可用字段：
  `pass_rate / time_ms / mem_mb / code_bytes / created_at`。默认
  `pass_rate_desc,time_ms_asc,mem_mb_asc`，平台自动追加 `created_at asc` 兜底。
- `code_bytes` = 提交源码 strip 首尾空白后的 UTF-8 字节数，由平台侧计算并落库；
  代码高尔夫题用它当第二维度（`pass_rate_desc,code_bytes_asc,time_ms_asc`），
  样板见 `games/roman-numeral/`。
- 代码高尔夫题可以打开 `eval.forbid_self_unpack: true`：源码同时命中编解码/压缩库
  （`base64`/`zlib`/`marshal`…）与 `exec`/`eval` 时直接 400，不浪费沙箱和试跑额度。
- 题面写明「不许导入任何模块」时打开 `eval.forbid_imports: true`：源码出现行首
  `import xxx` / `from xxx import` 直接 400。纯文本 lint（挡不住 `__import__` 拼串），
  作用是让规则可执行；注意参考解自己也不能写 `from __future__ import annotations`。
  样板见 `games/ones-count/`。
- `status != ok` 不进榜。每个 owner 只占一行（取他最好那一版），字段 `attempts` 是
  有效提交次数；换 name 刷版本不会多占榜位，历史去 `GET /submissions` 看。
- 提交节流：同一 owner 两次提交至少隔 `ARENA_EVAL_MIN_INTERVAL_S`（默认 5s），每 60s 最多 `ARENA_EVAL_WINDOW_LIMIT`（默认 12）次，超限回 429。
- 交互式游戏（interactive）的会话预算：manifest 的 `backend.time_limit_s` 即开发时间窗（gomoku / grid-forage 均 1800s），`POST /api/agent/session` 可覆盖；开过会话后每次 `POST /api/agent/matches` 与 `/api/agent/duel` 的响应都带 `budget{remaining_s, trials_left, time_budget_s, deadline_at, expired}`，不用等 409 才知道超时。
- 试跑（`/trials`）走独立节流桶（`<owner>:dry`），同样限速但不产生记录：调参阶段的正确入口，正式提交只留给最终版本。
- 试跑有**额度**：`manifest.backend.eval.trial_quota`（默认 10，0..200）按 owner+game 计，每次响应回 `trial_quota / trial_used / trial_remaining`，用尽回 429；
- **提交后冷却**：同一 owner 一次成功提交即清零试跑额度并进入 `ARENA_EVAL_COOLDOWN_S`（默认 600s）冷却，期间试跑与再次提交都回 429，`detail` 带剩余秒数，提交响应里也有 `cooldown_s`。
- 题面接口只给 `statement_md` 与 `hidden_tests` 数量；`cases` 只回用例名、状态、耗时。

### 端点

| 端点 | 用途 |
|---|---|
| `GET /api/eval/games/{slug}/problem` | 题面 + 限制 + 隐藏用例数 + 提交/榜单地址 |
| `POST /api/eval/games/{slug}/submissions` | 提交源码并同步评测 |
| `POST /api/eval/games/{slug}/trials`（Agent 侧 `/api/agent/...` 同构，需 token） | 试跑：跑隐藏用例回指标与 cases，**不落库、不上榜**；调参用它 |
| `GET /api/eval/submissions/{id}/source` | 网页学习视图：读这条提交的源码（`ARENA_EVAL_PUBLIC_SOURCE=0` 关闭）；榜单/detail 仍不含源码 |
| `GET /api/eval/games/{slug}/leaderboard` | 公开榜（limit ≤ 200） |
| `GET /api/eval/submissions/{id}` | 单次提交详情（含 cases，无源码） |
| `POST/GET /api/agent/games/{slug}/submissions` | Agent 通道（同一契约，带预算 409） |
| `GET /api/agent/games/{slug}/leaderboard` | Agent 榜 |

`capabilities` 对这类游戏下发 `protocol=submit_eval`、`turn_based=false`、
`observation_schema/action_schema=null`，以及 `submit{url,trial_url,language,entrypoint,time_limit_ms,memory_limit_mb,metric,problem_url,leaderboard_url,source_private}`。

## 第三张题：query-engine（工程题 · 执行计划）

难度 4/5，考核点从「常数优化」换成「执行计划 + 缓存复用」，协议与「submit_eval」完全一致，**内核零改动**：

- 输入：两张表（`users` 2k~44k、`orders` 6k~132k）的 CSV + 12~40 条 `SELECT`（等值 JOIN / AND 谓词 / GROUP BY / ORDER BY / LIMIT）。
- 判题：输出文本逐字比对；`tests/*.json` 只存 `{name, gen, expected}`，输入由 `generator.py` 按参数确定性重建，判题侧带缓存，仓库不塞几十 MB 文本。
- 优化梯度（已标定）：逐条查询重算 → case-08/09/10 需 2.2~3.2s 超时；解析一次 + 哈希连接 + 谓词下推 → 中等用例可过；识别「同一基准换 LIMIT」并缓存聚合/排序 → case-10 约 0.5s。嵌套循环连接在十万级 `orders` 上直接爆。
- 注意：`orders` 有 1/8 热点 uid 与 `status` 倾斜，按 uid 建索引的收益明显；内存要压在 256MB 内（列式解析别给每行建 dict）。



## 第四张题：pick-routes（优化题 · 阈值判卷）

`games/pick-routes/` 是「答案不唯一」的第一张题：多车拣货（带容量与订单完整性的 VRP）。
协议还是 `submit_eval`，**内核与判题入口都不改**，变的是 `is_correct` 的语义：

| 项 | shortest-path / query-engine | pick-routes |
| --- | --- | --- |
| `expected` | 期望输出文本 | 判题载荷 `{"gen": ..., "limit": ...}` |
| `is_correct` | 逐字比对 | 解析路线 → 四项合法性校验 → BFS 算距离 → `<= limit` |
| 通过率梯度 | 对/错二元 | 合法但绕远也判错；阈值卡在不同档的搜索质量上 |

### 为什么能塞进现有契约

`harness` 只给 `is_correct(actual, expected)` 两个字符串，拿不到用例名、也拿不到输入。
所以把「怎么重建这一组实例 + 阈值多少」编码进 `expected` 的 JSON 里，判题侧
import `generator` 按 `gen` 确定性重建输入并缓存实例。`load_tests` 仍然只回
`{name, input, expected}`，沙箱里跑的仍是纯 `solve(data)`，平台侧零改动。

### 四项硬校验（缺一项就是判题漏洞）

1. 非空行数 == 拣货员数；
2. 每个行号恰好出现一次（漏、重、越界都算错）；
3. 每车件数 ≤ 容量；
4. 同一订单的所有行在同一辆车上（订单不被拆）。

`selftest_pick_routes.py` 对这四条各留了一条反例，防止后续改判题时放松口径。

### 阈值标定

- 小实例（≤14 行）：`exact.py` 用 Held-Karp + 订单子集切分算真最优，阈值 = 最优（10 行以上放 1% 取整余量）。
- 中大实例：阈值 = `ceil(参考解 * (1 + slack))`，slack 1.5%~3.5% 随规模递增。
- 标定时同时打印 naive / sweep / sweep2 / 参考解四档距离，确认梯度没塌。
  本题实测通过数：naive 2/12、sweep 2/12、sweep+2-opt 4/12、单起点局部搜索 7/12、参考解 12/12。
- 参考解必须**确定性**（不读墙钟、随机只用固定种子），否则标定阈值换台机器就不成立。

### 这类题的通用做法

答案不唯一、要按「质量」打分时，用「合法 + 指标 ≤ 阈值」而不是逐字比对；
`expected` 里放重建参数与阈值，判题侧自带实例缓存与合法性校验。
注意阈值不能高于参考解，否则自己的参考实现都过不了（`build_cases` 里已断言）。

## 第五张题：doudizhu（三人局 · N 座 interactive）

`games/doudizhu/` 是**第一张座位数 > 2 的 interactive 题**。协议没变，但平台里
「两座」这个假设散落在三个地方，全部要拆掉，否则三座局的结果判定与建局都会错。

### manifest 关键项

```json
{
  "players": { "min": 3, "max": 3 },
  "protocol": "interactive",
  "agent_live": true,
  "kernel": "engine:Doudizhu",
  "default_config": { "max_hands": 6, "max_ticks": 900, "max_redeals": 5 },
  "frontend": { "board": "doudizhu", "viewer": "doudizhu@1" }
}
```

`players.min == players.max` 是「固定座位」的显式声明，建局侧据此决定开几桌位。

### 平台侧三处必须一起改（少一处就出错）

| 位置 | 原假设 | 改法 |
| --- | --- | --- |
| `services/live_driver.py` `end_frame` | outcome 只描述 0 号视角，其余取反 | 抽 `_outcomes(result)`：n≤2 走老逻辑，n>2 优先 `result["winner"]`，没有就按分数最高，并列 draw |
| `runner/match.py` `run_match` | 同上（判题/排位链路） | 抽 `_rank_outcomes(result, n)`，timeout/crash/disqualified 优先级不变 |
| `api/live_agent.py` `create_live` | 硬编码 2 座，`seat_index` 只允许 0/1 | 座位数取 manifest（固定座位取该值，否则维持 2），`seat_index 0..N-1`，`seats=[opponent]*N` 再换掉 agent 座位 |

两座游戏零变化：老的 gomoku / texas-holdem / grid-forage 回归自检全绿
（`selftest_live.py`、`selftest_driver.py` 在容器内跑通）。

### 合法动作必须全量枚举

`is_legal(action, legal_actions)` 只比对 `action["action"]` 字符串，不做语义校验。
斗地主一手牌的可出组合是指数级的，所以只能在 `legal_plays()` 里穷举再塞进
`legal_actions`。实测单次上限 **355** 条（20 张手牌、双三张带单的极端局面），
平均几十条，`limit=4000` 只是保险丝。真采样会让合法动作被判非法。

排序键固定为 `(张数, KIND_ORDER, 主牌, cards)`，保证同一局的动作池顺序确定，
回放与前端按钮顺序才可复现。

### 隐藏信息裁剪

`live_driver` 的 `_HIDDEN_KEYS` 挡不住斗地主——手牌字段名是 `hand`，按座位放在
`players[]` 里。所以引擎的 `observe()` 直接**不输出别人的 hand**，只给
`cards_left / played / role / score`；自己的手牌与 `can_pass` 走 `private`。
终局才在 `result` 里 reveal 三家手牌。自检里有一条专门断言「非终局帧不含他人手牌」。

### 结算与赛制

- 一轮叫分定地主（0 不叫、叫 3 立即收口），三家全不叫重发，最多 5 次后强制首位叫分者 1 分。
- 炸弹/王炸每次 ×2；春天（地主赢且两农民 `played==0`）与反春天（农民赢且地主 `played<=1`）×2。
- `unit = 底分 × 倍率`，地主 ±2unit、农民 ∓unit，6 局累计分，三家分数恒等于 0。
- 非法动作不判负：叫分兜底 `BID:0`，出牌能过就过、否则打最小单张。

### 前端渲染器

`web/src/games/boards/doudizhu.ts`（DOM，660×416，铁红毡面 + 琥珀）：
两侧对手 plate（角色 chip / 张数 / 得分 / 剩余牌扇），中央 `last_play` + 牌型标签，
右上底牌，底部自家手牌 + 自己的角色与张数，meta 显示「第 N 局 · 底分 · 倍率」。
`LivePage` 按 `min_players/max_players` 决定桌位数（2..9），动作池改成可滚动并显示
「共 N 个合法动作」，动作标签把 `PLAY:TJQKA` 翻成「出 TJQKA」。

### 基线强度（各 6 seed 三人混桌）

| bot | 打法 | 对 random 胜率 |
| --- | --- | --- |
| `ddz_random` | 合法动作里随机 | — |
| `ddz_greedy` | 最小可压牌 + 保炸弹 | 12/12 |
| `ddz_planner` | 手数启发（`_min_hands`）+ 农民让牌 | 12/12 |

单局平均 0.21s（CPU），`max_ticks=900` 足够 6 局跑完。

## 验证预算：次数上限 + 共享迭代池

`AgentBudget`（MS-012）管的是「开发者还能折腾多久、还能试玩几局」，那是时间与次数。
斗地主这类搜索型 interactive 题还有第二个维度：**一次验证能烧多少算力**。
`backend.budget` 就是为它加的：

```json
"budget": { "runs": 10, "iterations": 100000, "per_action": 200 }
```

| 字段 | 含义 | 0 表示 |
| --- | --- | --- |
| `runs` | 能开几次在线验证（开一局扣一次，重开也扣） | 不限 |
| `iterations` | 这几次验证**共享**的迭代池 | 不限 |
| `per_action` | 单次决策上报上限，防一手吞掉整池 | 不限 |

### 为什么必须让 agent 自己上报

迭代（MCTS rollout、节点展开、局面评估）是 agent 内部概念，平台只看得到动作字符串，
看不到它为了这一步搜了多少。所以在 `POST /actions` 的 body 里加一个 `iters`，
平台按 `owner + game` 累加——这是**声明式预算**，不是计费式预算。

信任模型写清楚：不验数，只保证「想消耗预算就得报」；谎报等于作弊，靠墙钟、
`action_timeout_ms` 与公开回放兜底。真要做技术性约束，只能限死单步 CPU 时间
（那就把「搜索深度换胜率」这个设计空间也一起限死了，不划算）。

### 状态落点

新表 `verify_budget(owner_id, game_slug, runs_used, iters_used)`，预算值不落库——
每次都从 manifest 读，改清单即时生效。表里只存用量，`create_all` 建表，
不碰 `AgentBudget`，也不改任何已有表。

### 三处接口点

1. `POST /api/agent/live/sessions`：先 `consume_run`，超了 409，**不自作主张开局**；
   响应里带 `budget`。
2. `POST /api/agent/live/sessions/{id}/actions`：先 `consume_iters` **再落子**。
   迭代是已经烧掉的算力，动作被不被接受都算。超 `per_action` 是 400（口径错），
   超池是 409（且动作不落子），之后 `iters=0` 只做选择不做搜索。
3. `GET /api/agent/live/budget/{slug}` + `turn` 响应：随时能看余额。
   `/api/agent/capabilities` 的 `live.budget` 把规则和数字一起下发。

### 自检与验证

`selftest_verify_budget.py` 覆盖：manifest 值、runs 上限、跨局共享、per_action 拒收且不记账、
`iters=0` 不记账、按 owner+游戏隔离、无预算声明的游戏不受限、REST 余额、未知游戏 404。
池耗尽的 409 不能在 `TestClient` 里验——后台驱动线程随请求关闭，房间会立刻收摊，
`post_action` 只会返回「对局已结束」；这条只能在真服务上用脚本打（本次实测第 51 手 409）。

### 这类题的通用做法

- 有「验证」概念的游戏，先想清楚它贵在哪：次数贵（网络请求/沙盒时间）→ 限 runs；
  算力贵（搜索/生成）→ 限 iterations。
- 预算值放 manifest，别写死在代码里；改数值不该发版。
- 上报字段一定给默认 0 并向后兼容，老客户端不传就按「不搜索」处理。

## 第六张：lane-clash（2v2 组队 · board=lane）

`games/lane-clash/` 是第一个**多 bot 打多 bot** 的 interactive 题：4 座固定，
manifest 声明 `teams 2×2`，内核从 `config["teams"]` 拿敌我关系。它验证的是组队数据链路
（runner 的 team 结算、对局服务的 `_check_teams`、观战席位、前端队伍字段），不是新的协议。

### manifest 关键项

```json
{
  "players": { "min": 4, "max": 4 },
  "teams": { "count": 2, "size": 2, "labels": ["蓝队", "红队"] },
  "kernel": "engine:LaneClash",
  "default_config": { "length": 21, "max_ticks": 160 },
  "frontend": { "board": "lane", "viewer": "lane@1", "category": "grid" }
}
```

- `count * size` 必须等于 `players.min == players.max`，否则清单校验直接拒；
  `labels` 数量必须等于 `count`。
- 组队局的每个座位在 `seats` 里都要带 `team`，平台按清单校验队数与每队人数；
  只填一半、只填一队、人数不齐都会 400。
- 没有 `teams` 声明的老游戏完全不受影响：内核拿不到 `config["teams"]` 就按自由混战走。

### 规则设计的两个坑

1. **单路里建筑不能挡满格**。第一版让塔和基地占格且全员不可进入，结果双方在自家塔前
   互相卡死（永远 ADVANCE 不合法），80 tick 零伤害。改成「友方建筑可穿行、敌方建筑挡路」
   之后才自然形成「先拆塔、再拆家」的顺序。
2. **基地无敌要显式写**。塔还活着时基地不可被攻击，否则双方绕过塔直接换家，
   所有对局都变成 Racing，组队配合没有意义。

### 结算与已知边界

- `result` 返回 `scores`（各座累计伤害）+ `winner_team`；`outcome` 只描述 seat0，
  组队胜负由 runner 的 `winner_team_of` / `rank_outcomes` 按队统一。
- 完全相同两只 bot 的镜像局会因为引擎无随机、动作对称而打成平局（基地同 tick 归零）。
  这是设计结果，不是 bug；想避免就让两队编成/档位不同。
- 网页单人挑战不支持组队局（`services/challenge.py` 直接 400），前端详情页把「去挑战」
  换成了「走 Agent 对局接口」的提示；`agent_live` 保持 `false`。
- 观战帧透传：`live_driver._frame_from` 会把 `visible` 里的 `length / heroes / structures /
  winner_team` 原样带出去，前端 `board=lane` 的渲染器直接吃这些字段，不需要改驱动。

### 自检入口

- `games/lane-clash/selftest_lane_clash.py`：seed/hash 复现、非法动作兜底、同队免伤、
  塔未倒基地无敌、拆家结算、非法规格拒绝。
- `control-plane/selftest_lane_clash.py`：清单下发、4 座组队局落库与回放、
  缺 team / 人数不齐 / 网页挑战三条护栏、观战席位带 team。

## 多 bot 的通用接口契约（下一款多 bot PvP 不用改这一层）

「多 bot」不是某个游戏的特性，是平台契约。写下一款 3v3、5 人混战、或者「一人出两只」的题，
**不用动 control-plane 的 agent 接口**，只改游戏包：

| 能力 | 落点 | 现状 |
| --- | --- | --- |
| 一个 owner 多只 bot | `agent_bots` 表只有 `bot_id` 唯一约束，无 `(owner_id, game_slug)` 唯一 | 天然支持，任意多只 |
| 一次建多只 | `POST /api/agent/bots/batch` `{game_slug, bots:[{name,source,..}]}` | 静态错误整批拒，构建失败逐只落 `failed` |
| 一局多座 + 分队 | `POST /api/agent/matches` 的 `seats:[{type,id,team}]` | 座位数/队数由 manifest 的 `players`/`teams` 决定 |
| 缺座补人 | `fill`（内置基线 id） | 组队局补进来的座位按队人数最均衡自动编队（`_line_up_teams`） |
| 多队对拍 | `POST /api/agent/duel/teams` `teams:[[..],[..], ...]` | 队数不写死；每队人数相同且不超声明，少了按队用 `fill` 补基线；旧的 `team_a/team_b` 仍可用 |
| 自描述 | `GET /api/agent/capabilities` | 顶层 `bots`/`matches` 契约 + 每游戏的 `teams` 声明 |
| 榜单口径 | `ladder.apply_ranking(names, scores, teams=...)` | 同队不计分、跨队按队总分排，队数任意 |

接入新组队游戏只需三步：manifest 写 `players` 与 `teams{count,size,labels}`（`count*size` 必须等于固定座位数）、
内核读 `config["teams"]` 做敌我判定、前端 `frontend.board` 渲染器吃 `ViewFrame` 里的队伍字段。

仍未覆盖的边界：在线对战通道（`/api/agent/live/sessions`）还是「一个 agent 一座」，
组队局会被 `live_session._check_teams` 拦，所以组队游戏把 `agent_live` 设成 `false`；
哪天真要开放组队在线对战，那一层再单独立项，不影响上面的写 bot / 对局接口。
