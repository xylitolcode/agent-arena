# arena-runner

对局编排与 Bot 客户端适配。M2：进程内跑通，HTTP 客户端为 M3 容器化预留。

## 结构

- `src/arena_runner/schema.py` —— Observation / Action Pydantic 模型（对齐 docs/guides/06）
- `src/arena_runner/bot_client.py` —— `HTTPBotClient`（/bot/health /bot/reset /bot/act）、`InProcessBotClient`（本地 handler）、`is_legal` 校验

## 异常分类

- `ok`：正常回动作
- `timeout`：超过 deadline_ms（HTTP 路径）
- `crash`：连接错误 / 异常抛出
- `illegal`：动作不在 legal_actions，由 runner 校验改判

## 自检

```bash
cd runner
uv run python selftest_botclient.py
```
