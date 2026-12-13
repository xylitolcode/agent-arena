# 新游戏开发样板 · examples/sample-game

> 这是**开发新游戏的参考示范**，不是平台内置游戏。
> 它自包含、纯标准库，**不被 engine / control-plane 包 import，也不注册进 challenge**，
> 照抄改造即可，别把它耦合进平台代码。

样板实现一个极简双人回合制游戏「一维赛道抢点 LinearGrab」，完整演示平台薄内核的六个方法。
契约定义见 `docs/guides/09-game-layer-kernel.md` 与 `engine/src/arena_engine/kernel.py`。

## 文件

| 文件 | 作用 |
|---|---|
| `sample_game.py` | 样板游戏本体，六个内核方法 + 私有规则辅助 |
| `selftest_sample.py` | 本地冒烟，不依赖平台，直接驱动六方法跑一局、校验 seed 复现 |

## 六个内核方法（必须实现，签名固定）

| 方法 | 职责 |
|---|---|
| `init(seed, config, seats) -> state` | 按 seed/config/seats 生成初始状态；seed 必须决定全部随机，保证可复现 |
| `observe(state, seat) -> dict` | 按座位裁剪的可见状态；隐藏信息游戏在这里做 fog 裁剪，别泄漏给对手 |
| `step(state, actions) -> state` | 推进一回合，`actions` 是各座 `{action}`，返回**新状态**（建议 frozen dataclass） |
| `result(state) -> {scores, outcome}` | 结算；`outcome` 给 seat0 视角：`win/loss/draw` |
| `is_terminal(state) -> bool` | 是否终局 |
| `hash(state) -> str` | 状态指纹，覆盖所有影响局面的字段，用于回放可复现校验 |

`state` 类型由游戏自定义，平台只约束这六个方法的签名。

## 本地跑通

```bash
cd examples/sample-game
python selftest_sample.py
```

## 照抄做新游戏

1. 复制本目录，改名（如 `examples/my-game/`）。
2. 把 `LinearGrab` 换成你的游戏，重写 `init/observe/step/result/is_terminal/hash`，私有规则辅助自己加。
3. 改 `selftest_sample.py` 为你自己的冒烟，先在目录内独立跑通。
4. 确认你的游戏**不需要改内核六个方法**——需要改说明抽象漏了，先回 09 节判断该上升成哪种能力（Adversarial / SoloScored / HiddenInfo / Phased / SubmitEval…）。

## 接入平台（样板本身不做这步）

样板刻意不 `import arena_engine`。真正接入按**插件清单协议**（完整规范见 `docs/guides/11-game-plugin.md`）：

1. 把成品游戏目录放进 `games/<your-slug>/`，目录名即 slug，内核类实现六方法即可（鸭子类型满足 `GameKernel` 签名，无需继承）。
2. 写 `manifest.json`：backend 声明 kernel 引用 / 难度星级 / `time_limit_s` 限时 / actions / builtins，frontend 声明 cover / tagline / colors / board / viewer。
3. 放进 `games/` 后由扫描器自动注册，**无需手改注册表**；启动日志确认未被跳过。
4. 交互型走 tick 回合循环（06 节 `/bot/act`）；提交评测型（算法题/改 bug）走 `POST /submit` 沙箱评测，不进 tick 循环（见 09、11.5）。

> 新增游戏只写规则与 manifest，不动内核；样板与平台代码保持隔离。硬性限制、字段校验与自检清单见 11 号指南。
