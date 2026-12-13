# 08 · 三种对局模式

三模式共用 `Match` + 回放 + 日志结构，仅 `mode` 与调度策略不同。

## Ladder（榜单）

系统按轮次把同分组 Bot 配队，影响 ELO（起始 1600，K=16 可参考 AI Arena）。

## Challenge（挑战）

手动指定对手，可选「影响榜单 / 不影响榜单」；对手可以是基线 Bot 或他人 Bot。

## Live（实时多人）

`LiveSession` 存在时，多 Bot 容器挂同一引擎按 tick 推进，前端 WS 订阅状态帧；同样落盘回放。

## 共用结构

- 三种模式都落 `Match`（`mode` 字段区分 `ladder | challenge | live | tournament`）。
- 每局产出 `replay.json` + 每方 log（仅 owner 可见）+ `result_json`。
- 榜单数据写 `Ladder` / `LadderEntry`，Live 会话用 `LiveSession` / `LiveSeat`。
