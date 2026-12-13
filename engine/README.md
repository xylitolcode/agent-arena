# arena-engine

权威游戏引擎（薄内核 + 示例游戏）。M2：本地进程内跑通，Docker 隔离属 M3。

## 结构

- `src/arena_engine/kernel.py` —— `GameKernel` 薄内核契约（init/observe/step/result/is_terminal/hash 6 方法）
- `src/arena_engine/gridfood/` —— 示例游戏「网格抢食」：完全信息 1v1，吃豆计分，固定 tick 结束，seed 可复现
- `selftest_gridfood.py` —— 可复现与结算自检

## 跑自检

```bash
cd engine
uv run python selftest_gridfood.py
```

同 seed 两次运行结果与每回合 hash 序列必须完全一致。
