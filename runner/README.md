# arena-runner

对局编排与 Bot 客户端适配。M2：进程内跑通，HTTP 客户端为 M3 容器化预留。

## 结构

- `src/arena_runner/schema.py` —— Observation / Action Pydantic 模型（对齐 docs/guides/06）
- `src/arena_runner/bot_client.py` —— `HTTPBotClient`（/bot/health /bot/reset /bot/act）、`InProcessBotClient`（本地 handler，注入播种 RNG）、`is_legal` 校验
- `src/arena_runner/match.py` —— `run_match` 按 tick 循环编排，汇总 outcome，`write_replay` 落盘自包含 replay
- `src/arena_runner/isolation.py` —— `MatchSandbox`：每局 internal 网络，bot 容器只读 + cap-drop ALL + 限额，无敏感挂载

## 隔离自检

```bash
cd runner
uv run python selftest_isolation.py
```

校验 internal 网络、只读根fs、cap-drop ALL、memory/pids 限额、无 docker.sock 挂载。

## 异常分类

- `ok`：正常回动作
- `timeout`：超过 deadline_ms（HTTP 路径）
- `crash`：连接错误 / 异常抛出
- `illegal`：动作不在 legal_actions，由 runner 校验改判

## 跑 demo（一局 tier2 vs tier0，落盘 replay）

```bash
cd runner
uv run python run_demo.py
```

同 seed 两次运行结果与每回合 hash 序列一致。

## 自检

```bash
cd runner
uv run python selftest_botclient.py
```
