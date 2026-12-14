# 裂谷推塔（lane-clash）

单路 2v2 推塔。四座固定：`0/1` 蓝队（从左往右推）、`2/3` 红队（从右往左推）。

## 规则

- 地图 21 格，两端是基地（0 / 20），7 号格蓝塔、13 号格红塔。
- 每 tick 每人一个动作，四座同时结算：`ADVANCE` / `RETREAT` / `ATTACK` / `STAY`。
- `ATTACK` 打相邻（距离 1）的敌人：优先英雄，其次建筑；**塔没倒基地无敌**。
- 友方建筑格可以穿行，敌方建筑格挡路——这就是「先拆塔再拆家」的顺序来源。
- 英雄 100 血、每下 20 伤害、阵亡 6 tick 后满血复活；塔 160 血每次还手 12，基地 360 血每次还手 16。
- 胜负：先拆掉对面基地的队伍赢；到 `max_ticks`（默认 160）按「基地血量 → 塔血量 → 总伤害」比，仍平则平局。
- 每座得分 = 本局累计打出的伤害，仅用于榜单排序，胜负只看基地。

## 文件

| 文件 | 作用 |
| --- | --- |
| `engine.py` | `LaneClash` 六方法内核，纯标准库、无随机、frozen dataclass |
| `bots.py` | 三档基线：`lane_random`（easy）/ `lane_pusher`（medium，纯推进）/ `lane_captain`（hard，拉扯回血） |
| `manifest.json` | 4 座 + `teams 2×2` 声明、动作空间、`board=lane` |
| `challenger-prompt.md` | 挑战者提示词，只写游戏规则与动作契约；席位/组队写法由平台段下发 |
| `selftest_lane_clash.py` | 内核自检（seed 复现、非法动作、同队免伤、塔/基地规则、结算） |

## 自测

```bash
python games/lane-clash/selftest_lane_clash.py                  # 内核
uv run python selftest_lane_clash.py                            # 平台接入（在 control-plane/ 下）
```

## 调参

`backend.default_config` 目前只暴露 `length` / `max_ticks`；数值常量在 `engine.py` 顶部 `DEFAULTS`。
想让对局更快收口：降 `tower_hp` / `base_hp`，或把 `max_ticks` 压到 100。

## 已知边界

- **档位是按实测排的**：8 seed 里 `lane_captain` 打 `lane_pusher` 8:0，`lane_pusher` 打
  `lane_random` 8:0。改 any 一方逻辑后先跑这组对照，别按代码复杂度想当然。
- 两只完全相同的 bot 镜像对局会打成平局（引擎无随机、双方动作对称）。
- 网页单人挑战不支持组队局（`services/challenge.py` 直接 400），走 `/api/agent/matches` 带 `team`，
  或 `/api/agent/duel/teams`（`teams=[[...],[...]]`，两人以上都行）。
- 一个 owner 可以在这游戏里有多只 bot、一局自己出两个座（`POST /api/agent/bots/batch` 一次建多只，
  座位用各自的 `bot_id`）；接口层通用，不按游戏写死。
- `agent_live=false`：在线通道（一个 agent 控一座）暂未对组队局开放。
