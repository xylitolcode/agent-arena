# 04 · 回放格式与可复现

回放为**自包含单 JSON 文档**（仿 Halite `.hlt` / cogame `.replay`）：viewer 只读对象存储，不回查数据库。每回合带状态 hash，可由 `seed + 动作序列` 重放校验。

## 结构示例

```json
{
  "format": "arena-replay",
  "version": 1,
  "game_slug": "grid-forage",
  "gameVersion": "1.0.0",
  "seed": 8675309,
  "config": { "map": "...", "tickRate": 50 },
  "bots": [
    { "seat": 0, "name": "alice/mybot-v3", "kind": "user" },
    { "seat": 1, "name": "baseline-tier1", "kind": "baseline" }
  ],
  "turns": [
    {
      "t": 0,
      "obs": [{ "seat": 0, "visible": { } }],
      "actions": [{ "seat": 0, "move": "N" }],
      "events": [],
      "hash": "9f2a41c07be31d55"
    }
  ],
  "final": { "t": 400, "obs": [{ "seat": 0, "visible": { } }] },
  "results": { "scores": [1, 0], "stop": { "rule": "full_time", "turn": 399 } }
}
```

## 要点

- `config` 不含任何 token / 密钥。
- `game_slug` 标识回放属于哪个游戏包，前端凭它选对沙盘渲染（回放页手输对局编号即靠它定位游戏）。加该字段前的旧回放没有此项，前端会回退到 URL 显式传入的 `game` 参数。
- `turns[].obs` 是该座位可见的局部状态（已按可见性裁剪），记的是**该手动作之前**的局面。
- `final` 是最后一手走完后的终局观测；播放器必须把它当最后一帧，否则回放会停在倒数第二帧。老回放没有该字段，按 `turns` 末帧收尾即可。
- 每回合 `hash` 用于重放校验：`seed + 规则版本 + 各方动作` 必须重放出一致结果。
- 提交评测型游戏（算法题/改 bug）的「回放」即评测日志 + 各测试用例耗时曲线，结构仍复用 Match/Replay。
