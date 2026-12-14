# 09 · 游戏层设计（薄内核 + 能力混入 + 各游戏钩子）

核心取舍：**不用一个万能 Game 基类塞下所有游戏，也不让每个游戏完全各写各的**。采用第三条路——**薄内核契约 + 能力（Capability）混入 + 各游戏自己的钩子**；继承只到一层，组合优先于继承。

> 先承认差异是结构性的：下棋/打牌是**交互对局**（tick 回合循环），算法题/改 bug 是**提交评测**（交制品→沙箱评测→指标排名）。硬把算法题塞成 tick 循环是设计灾难。所以平台支持**两种执行协议，共用一个生命周期外壳**。

## 四维分类（为什么一刀切会崩）

| 游戏 | 对抗结构 | 信息模型 | 时间模型 | 胜负判定 |
|---|---|---|---|---|
| 下棋 | PvP 零和 | 完全信息 | 回合制 | 胜/负/和 |
| 多人打牌 | PvP 非零和 | **隐藏信息+阶段** | 回合制 | 积分排名 |
| 算法题 | **PvE 单人** | 题面全公开 | 一次性提交 | **字典序指标**（正确→耗时→内存） |
| 改 bug | PvE 单人 | 代码库全公开 | 一次性提交 | 测试通过率+性能 |

## 薄内核契约（所有游戏必须实现的最小集，仅 6 个方法）

```ts
interface GameKernel {
  init(seed, config, seats) -> state          // 开局
  observe(state, seat) -> observation        // 按座位裁剪的可见状态
  step(state, actions) -> state              // 推进一回合（交互型）
  result(state) -> { scores, outcome }       // 结算
  is_terminal(state) -> bool
  hash(state) -> str                         // 可复现校验
}
```

**组队局（多打多）不改这 6 个方法**：平台把队伍编成放进 `config["teams"]`
（如 `["0","0","1","1"]`，下标 = 座位，值 = 队标签），自由混战时该键不出现；
`result()` 仍返每座 `scores`，需要非比分胜负时额外返回 `winner_team`。
平台侧按队聚合名次、按队算 ELO，见 `runner.match.rank_outcomes` 与
`ladder.apply_ranking(..., teams=...)`。

## 能力混入（Capability / Trait，按需声明，不强制实现）

| 能力 | 含义 |
|---|---|
| `Adversarial` | 多席位对抗，outcome=排名/胜负 |
| `SoloScored` | 单席位，按指标排名（算法/bug 挂这个） |
| `HiddenInfo` | 有隐藏信息 → 引擎裁剪 observation + 防泄漏 |
| `TurnBased` / `Realtime` | 回合制 / 按 tick 实时推进 |
| `Phased` | 有阶段机（打牌：发牌→叫分→出牌） |
| `SubmitEval` | 提交制品型 → 走评测沙箱，不走 tick 循环 |
| `Deterministic` | 可 seed 复现（下棋天然，牌局靠 shuffle seed） |

各游戏独特行为只在内核不够时才写成钩子：打牌的阶段机、算法题的评测器+指标排序、改 bug 的 `git apply` + 测试集。

## 两种执行协议

- **交互协议（棋/牌/实时）**：复用第 06 节 `POST /bot/act` 回合循环，引擎权威推进。
- **提交评测协议（算法/改 bug）**：Bot 不进 tick 循环，而是 `POST /submit` 交制品（源码 或 diff patch）→ 丢进**评测沙箱**（复用第 05 节隔离机制）跑隐藏测试用例 → 产出 `(pass_rate, time_ms, mem_mb)`。榜单按**字典序**排：先正确率、再耗时、再内存。改 bug 题额外 `git apply patch` + 编译 + 跑测试集。

> 两种协议共享 `Match` / `BotVersion` / 榜单 / 回放结构——算法题的「回放」即评测日志 + 各测试用例耗时曲线。

## 加新游戏时动什么（决策表）

| 要加的游戏 | 动内核？ | 动能力？ | 动钩子？ |
|---|---|---|---|
| 另一种棋 | 否 | 否（复用 Adversarial+TurnBased） | 只写规则钩子 |
| 另一种牌 | 否 | 否（复用 HiddenInfo+Phased） | 写阶段机 |
| 新算法题 | 否 | 否（复用 SoloScored+SubmitEval） | 只配题面+测试用例 |
| 全新类型（实时射击） | 否 | 组合 Realtime+Adversarial | 写引擎 step |

> 判断标准：新游戏**没让你改内核 6 个方法 → 抽象是对的**；若每加一个游戏都要动内核，说明抽象漏了，应把该共性上升成能力。
