# Agent 解说席 + 裁判席 · 开发文档 v1

> 状态：设计定稿，待拆任务
> 目标仓库：`C:\develop\workspace\agent-arena`（HEAD `beaa079`）
> 适用范围：LiveSession 对局（interactive 协议）、赛后裁决（全模式）
> 实施顺序：**先解说席（P0），后裁判席（P1）**

---

## 0. 结论摘要

> **平台核心思想（本文档一切设计的前提）**：平台是空房子，插槽是房间，游戏只声明住哪几间。
> 这句不是我定的规则，是仓库里已经写着的原则——原文见 `plugins/manifest.py::SlotsDecl` 的 docstring：
> 「平台=空房子：插槽是房间，游戏只声明住哪几间，房子里摆什么归游戏自己。」
>
> 所以解说席和裁判席都必须是**平台提供的能力，而不是平台强加的流程**：
> **默认关，游戏 manifest 显式声明才开。** 一个只有 submit 通道的算法题（`pick-routes`、`shortest-path`）永远不该有解说席，
> 一个 1 人判分测验（`chem-quiz`）也不需要裁判席——给它们装上只是噪音，还会白烧 token。
> 全文凡出现「默认」二字，一律指**能力存在、开关关闭**。

| 项 | 结论 |
| --- | --- |
| 解说席是什么 | LiveSession 里的一个**只读座位**，`kind=cast`，不进 `legal_actions`、不进胜负判定、不阻塞开局与 GC；**由游戏 `frontend.slots.cast=true` 声明启用** |
| 解说席最大风险 | 阻塞 tick（外网 LLM 延迟）、信息污染（看到隐藏信息）、垃圾话刷屏 |
| 解说席解决办法 | 异步队列 + 单 worker + latest-wins 丢帧；输入只走 `_spectator_visible()`；事件驱动 + 最小间隔 + 每局预算 |
| 裁判席是什么 | **Match 生命周期之外**的赛后服务，读 replay 出裁决报告，不改对局、不改 ELO；**由游戏 `backend.referee=true` 或运营配置声明启用** |
| 谁能决定开不开 | 游戏作者（manifest）+ 运营（环境变量）。**平台代码里不写任何"某游戏该有解说"的硬编码** |
| 裁判席最大风险 | 事后误判（把弱 AI 判成作弊）、成本失控、拖慢榜单 |
| 裁判席解决办法 | 三级判定 L0 硬校验 / L1 信号 / L2 LLM 复核，只对命中项花钱；报告只作证据，降权靠人工或阈值 |
| 两条线共用的东西 | LLM 客户端（超时/重试/计量）、prompt 文件放游戏包内、埋点、权限分层 |
| 改动面估算 | 解说席：座位模型 + 驱动外挂 + 1 个 WS 帧类型 + 前端一栏；裁判席：新表 + 新服务 + 3 个端点 |

一句话讲清两者关系：**解说席在解说比赛，裁判席只翻录像。**

---

## 1. 现状核对（写文档前逐个查过的，别照着老设计稿写）

以下为仓库实况，后续所有改动都以此为准。

### 1.1 座位模型

`control-plane/src/control_plane/models/live.py`

- `LiveSession`：`session_id / game_slug / status / seed / max_players / tick_rate_ms / action_timeout_ms / visibility / owner_id / agent_seat / opponent`，埋点列一批（`self_actions / self_accepted / self_fallbacks / iters_used / decision_ms_*`）。
- `LiveSeat`：`session_id / seat_index / bot_name / kind / ref / owner_id / ready / team / status`，唯一键 `(session_id, seat_index)`。
- `kind` 是 `String(16)`，**加新 kind 不需要迁移**，只需改常量与校验。
- `LiveMessage`：对局内聊天，`scope in {public, team, dm}`。

### 1.2 座位校验与生命周期

`services/live_session.py`

- `VALID_KINDS = {"baseline", "bot", "agent", "human"}`——**加 `cast` 必须改这里**。
- `CLAIMABLE_KINDS = {"bot", "agent", "human"}`——`readiness()` 用它筛「必须 ready 才能开局」的座位，`cast` **不要**加进去（解说席开放未就位也得能开局）。
- `create_session()`：`max_players=len(parsed)`——**所有座位都算进 max_players**。加 cast 后必须改成「玩家座数」，否则 manifest 的 `backend.players.min/max` 校验会误判。
- `_check_teams()`：`if any(t is None for t in teams): raise`——**cast 座位 `team=None` 会直接把这个函数炸掉**。必须在 `teams` 计算里跳过 cast 座。

### 1.3 插槽（slots）关闸

`plugins/registry.py::_slots_view()` 目前输出：

```json
{ "lobby": bool, "live": bool, "seats": "ffa|team", "chat": {"public","team","direct"}, "spectate": bool, "replay": bool, "sandbox": bool }
```

原则已经确立：**前端藏按钮不算关闸，后端每个通道都要按 slots 拒**（见 `live_chat.post_message` 里的插槽判断、`api/live.py::_require_slot`）。新增 `cast` 插槽必须沿用同一套。

### 1.4 驱动器

`services/live_driver.py::SteppedMatch`

- `_HIDDEN_KEYS = {"deck","deck_pos","holes","all_holes"}`，`_spectator_visible()` 负责剔隐藏信息。
- `spectator_frame()` 产出**公共帧**，含 `events / acts / intents`（`_intents_view()`）。
- `submit_action_detail()` 内部有 `intent` 通道，`sanitize_intent()` 限 80 字——**解说席可以直接借用这套"意图文本"作为解说素材**，不必另造。
- `replay()` 产出 `turns[{tick, actions, hash, ...}]`——裁判席的 L0 复算就吃这个。

### 1.5 房间与推帧

`services/live_room.py`

- `Sub.__slots__` 含 `queue / seat / claimed / own_view / patch / last_state / ...`；`_push()` / `_push_state()` / `_broadcast()` 三档推送。
- `HISTORY_MAX=240`、`TIMELINE_MAX=40`、`QUIET_MERGE=5`——时间线**只留最近 40 条且会合并静默段**。**解说帧不能塞进 `_history` 走 timeline 下发，会被截断**，必须独立通道。
- `_finalize()` → `_persist()`：写 `matches/{session_id}.json` + `replay_store.record_replay()`。

### 1.6 WS

`api/ws_live.py`：`/ws/live/{session_id}`，首帧参数 `role / seat / patch / guest`，`explicit_seat` 决定是「某人视角」还是「公共盘面」。

### 1.7 赛后链

- `services/replay_store.py::record_replay()`：落盘文件 + PG 索引，`hash_val` 取 `turns[-1]["hash"]`，**只有规则状态参与 hash**（这点很重要，解说帧天然不进 hash，不会破坏可复现性）。
- `services/ladder.py::apply_result / apply_ranking`：ELO 落地。
- `services/anticheat.py` 已存在（反作弊信号），裁判席**复用而不重造**。
- `models/agent_match.py::AgentMatch`：`match_id / game_slug / seats / teams / scores / outcomes / turns / rating / status ...`

> **核对结论（记一笔，别再照旧稿写）**：`AgentMatch` **没有 `mode` 列**，全仓库也搜不到 `ladder|challenge|live|tournament` 的模式字面量。之前口头的"Match.mode 区分四种模式"**未落地**。裁判席若要按来源分策略，需先补 `mode` 列（见 §3.10）。

### 1.8 缺口清单

| 缺口 | 位置 | 影响 |
| --- | --- | --- |
| 无 `cast` kind | `live_session.VALID_KINDS` | 建座直接 ValueError |
| `max_players` 含全部座位 | `create_session()` | 人数校验误判 |
| `_check_teams` 不容 `team=None` | `_check_teams()` | 组队局加 cast 座直接崩 |
| 无 `cast` 插槽 | `_slots_view()` | 前后端无开关（新增字段 fallback 必须是 `False`，见 §2.10） |
| timeline 会截断 | `live_room._fold_timeline()` | 解说不能挂 timeline |
| 无 `mode` 列 | `AgentMatch` | 裁判席无法按来源分流 |
| 无 LLM 客户端 | — | 两条线都缺，需先建 |

---

## 2. 解说席（Cast Seat）

### 2.1 定位：它是什么，明确不做什么

**是**：一个坐在座位表上的旁白，读公共信息，说人话，产出可回放的解说流。

**不做**（这五条写进代码注释，防后人手滑）：

1. **不进 `legal_actions`**——`observe()` 对 cast 座永远不调用，动作提交端点直接 403。
2. **不进胜负判定**——`result()` 的 `scores` 与 cast 无关；`_finalize()` 排 `outcomes` 时按玩家座索引映射。
3. **不阻塞开局**——不在 `CLAIMABLE_KINDS`，不参与 `readiness()`。
4. **不阻塞 tick**——它的 LLM 调用绝不出现在 `SteppedMatch.step()` 的同步路径里。
5. **不自动装配**——平台不在任何地方"顺手给所有游戏开解说"。开关只有一个来源：游戏 manifest 的 `frontend.slots.cast`。改平台代码不该影响任何游戏是否开解说，反之亦然（见 §2.10.1）。

### 2.2 座位模型改造

#### 2.2.1 常量

```python
# services/live_session.py
VALID_KINDS = {"baseline", "bot", "agent", "human", "cast"}
CLAIMABLE_KINDS = {"bot", "agent", "human"}      # cast 不在此列，别改
WATCHER_KINDS = {"cast"}                          # 新增：旁听类，不参与人数与组队校验
```

#### 2.2.2 `max_players` 语义修正

```python
player_seats = [s for s in parsed if s["kind"] not in WATCHER_KINDS]
max_players=len(player_seats)      # 原来是 len(parsed)
```

同时 `_parse_seat()` 里给 cast 座强制：`team=None`、`ready=True`、`owner_id` 允许空（允许开放解说席由任意人认领）。

#### 2.2.3 `_check_teams` 跳过旁听座

```python
teams = [s["team"] for s in parsed if s["kind"] not in WATCHER_KINDS]
```

不改这一行，`two-kingdoms`、`mini-civ-2v2`、`guangdong-mahjong` 这些组队局加解说席会当场抛 `ValueError`。

#### 2.2.4 建座接口

不新增端点，复用现有 `POST /api/live/rooms`（人房）与 `POST /api/agent/live/rooms`（agent 房），`seats[]` 里传：

```json
{ "type": "cast", "name": "解说·老K", "id": "cast_tpl_default", "team": null }
```

`_seat_specs()` 已支持 dict，无需改签名。

### 2.3 输入层：解说能看到什么

**铁律：解说只能看观众能看到的。** 一句话——隐藏信息喂给解说，等于把牌面直播给对手。

统一入口：

```python
def cast_context(driver: SteppedMatch, cast_seat: int, recent: int = 6) -> dict:
    """解说输入。只读，不碰 game.observe 的私有层。"""
    spec = driver._spectator_visible() or {}          # 已剔 deck/holes 等
    return {
        "game": driver.game_slug,
        "tick": driver._state.tick,
        "visible": spec,                               # 公共盘面
        "seats": [{"seat": i, "name": driver.name_of(i), "kind": driver.specs[i].get("kind")}
                  for i in range(driver.n_seats())
                  if driver.specs[i].get("kind") != "cast"],
        "recent_acts": driver._recent_acts(limit=recent),   # 近 N 步动作+意图
        "recent_said": _last_cast_texts(cfg),               # 自己最近说的话，防复读
        "mode": "live" | "replay",
    }
```

需要注意的三点：

1. **`recent_acts` 目前没有现成方法**。`step()` 内部有 `self._history`（供 `_fold_timeline` 用），需要暴露一个轻量 `_recent_acts()`，只取 `events/acts`，不取全帧。
2. **意图文本是稀缺素材**：`submit_action_detail()` 里 `sanitize_intent()` 已经限了 80 字，agent 自己写的「我要堵这个点」比任何盘面分析都好看。解说 prompt 里必须显式鼓励读取 `intent`。
3. **隐藏信息处理**：麻将类（`guangdong-mahjong` / `waxizi-mahjong`）的 `_HIDDEN_KEYS` 已覆盖 `deck/holes`。若某游戏新增私有字段，**必须同步加进 `_HIDDEN_KEYS`**，否则解说会说漏——这是安全边界，不是功能问题。

### 2.4 输出层：CastFrame 契约

```json
{
  "type": "cast",
  "seq": 17,
  "tick": 42,
  "seat": 2,
  "speaker": "解说·老K",
  "text": "黑棋这里堵上路，白棋右边的三连断不掉了。",
  "mood": "tense",
  "refs": { "move": ["M8"], "seats": [0, 1] },
  "ts": 1766300000000,
  "source": "llm"
}
```

约束：

| 字段 | 约束 |
| --- | --- |
| `text` | ≤ 120 字（中文），单段，无 Markdown，无列表 |
| `mood` | 枚举 `calm / tense / shocked / dry`，前端只用于轻微色差，不做情绪动画 |
| `refs` | 结构化引用，便于前端高亮落子；**允许为空**，不许编造不存在的坐标 |
| `source` | `llm` / `template`（兜底） |
| `seq` | 会话内单调递增，前端去重与断线补齐用它 |
| 禁止 | 预测未公开信息、公开建议某一方怎么走、出现"提示/建议/你应该" |

### 2.5 权限隔离

| 通道 | cast 座位权限 |
| --- | --- |
| `POST /api/agent/live/sessions/{sid}/actions` | **403**（cast 不是玩家座） |
| `POST /api/agent/live/rooms/{sid}/seats/{i}/actions` | **403** |
| `GET .../turn`、`wait_for_turn` | **403**（等不到自己的回合，因为永远轮不到） |
| WS `/ws/live/{sid}` | 只读，`role=viewer` 强制；`role` 若传 `player` 且座位是 cast → 降级为 viewer |
| 聊天 `scope=team` | **403**（不在任何队，`_teams_of()` 天然返回空） |
| 聊天 `scope=public` | 允许（解说可以公屏说话，但要走 §2.6 的同一套频控） |
| `scope=dm` | 允许（和观众互动是卖点之一），仍受"双方必须在座"约束 |

实现位置：`api/live_agent.py::post_action` 与 `api/live_arena.py::room_action` 各加一行判断：

```python
if seat_kind_of(session_id, seat_index) in WATCHER_KINDS:
    raise HTTPException(403, "解说席不能提交动作")
```

### 2.6 节流：不许它把麦占了

三层节流，从粗到细：

**第一层 · 事件触发**（决定"什么时候该说"）

只在以下事件发生时排队，其余 tick 安静：

- 开局（`tick == 0`，必说，一句定调）
- 首次有效落子 / 首次吃子 / 首次得分
- 局势突变：`spectator_frame().events` 非空（引擎已给语义事件）
- 连续 3 步动作分值差大于阈值（翻盘感）
- 某座位 fallback 触发（`pick_fallback` 路径，说明 AI 卡了）
- 终局（必说，收尾一句）

**第二层 · 最小间隔**

```python
CAST_MIN_GAP_MS = 1500        # 两条解说最小间隔
CAST_TICK_BUCKET = 5          # 同一 bucket 内最多一条（tick_rate 200ms → 1 秒桶）
```

**第三层 · 每局预算**

```python
CAST_BUDGET_PER_GAME = 40     # 一局最多 40 条
CAST_BUDGET_TOKENS = 60000    # 或按 token 封顶，先到先停
```

超预算**静默停止**，不出"电量不足"之类的废话。

### 2.7 延迟与背压：绝不能让 tick 等解说

核心结构：**独立 asyncio 队列 + 单 worker + latest-wins**。

```python
class CastWorker:
    def __init__(self, room, cfg):
        self.q: asyncio.Queue[dict] = asyncio.Queue(maxsize=2)
        self.room = room
        self.cfg = cfg
        self.fail_streak = 0

    def offer(self, ctx: dict) -> None:
        """tick 侧调用，绝不 await。满了就丢最旧的（latest-wins）。"""
        if self.q.full():
            try: self.q.get_nowait()          # 丢旧
            except asyncio.QueueEmpty: pass
            self.cfg.metrics["cast_drop"] += 1
        self.q.put_nowait(ctx)

    async def run(self) -> None:
        while not self.room.closed:
            ctx = await self.q.get()
            t0 = time.monotonic()
            try:
                frame = await asyncio.wait_for(self._speak(ctx), timeout=self.cfg.timeout_s)
            except (asyncio.TimeoutError, Exception) as e:
                self.fail_streak += 1
                frame = self._template_fallback(ctx)   # 模板兜底，不占 LLM
                self.cfg.metrics["cast_lag_ms"] = int((time.monotonic() - t0) * 1000)
            if frame:
                self.room.emit_cast(frame)
```

参数：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `CAST_TIMEOUT_S` | `8.0` | 单次 LLM 调用上限；超时即兜底，绝不重试等第二次 |
| `queue maxsize` | `2` | 只有 2 格，天然限压 |
| 失败熔断 | 连续 `5` 次失败 | 自动关闭本局解说，写 `cast_disabled_reason` |

**为什么不是每 tick 一个任务**：`tick_rate_ms=200` 意味着 5 次/秒。开协程池会在 225 tick 的五子棋里堆出上百个 in-flight 请求，且绝大多数会被后来的帧覆盖。单 worker + latest-wins 是唯一能保证「解说永远说当前局势」且「成本可控」的形态。

### 2.8 失败降级

模板兜底（不是 LLM，纯规则拼装，0 成本 0 延迟）：

```python
TEMPLATES = {
  "open":   "{p0} 对 {p1}，{tagline}",
  "move":   "第 {tick} 手，{name} 走了 {move}。",
  "swing":  "{name} 这一手把局面拉回来了。",
  "end":    "{winner} 拿下这局。",
}
```

模板话术要**干**，别装。宁可少说，不要说错。

### 2.9 回放数据链

```
SteppedMatch (tick) ──► CastWorker.offer(ctx)
                              │
                              ▼
                        CastFrame ──► ① WS 实时推送
                                  ├──► ② room._casts 内存环（供 timeline 接口补拉）
                                  └──► ③ _persist() 时写进 replay.json 的 `casts` 数组
```

`replay.json` 新增顶层字段：

```json
{ "casts": [ {"seq":1,"tick":0,"text":"...","mood":"calm","refs":{}} ] }
```

三条必须守住的：

1. **`casts` 不进 `turns[*].hash`**。hash 只算规则状态（`replay_store` 取 `turns[-1]["hash"]`），解说参与 hash 会让"同一 seed 同一动作"不可复现——这是项目根基，不能动。
2. `casts` 按 `tick` 升序，同 tick 多条按 `seq` 排。
3. 老回放没有 `casts` 字段 → 前端按空数组处理，不做版本判断。

### 2.10 插槽与 manifest（**默认关，声明才开**）

`plugins/manifest.py::SlotsDecl` 加字段：

```python
cast: bool | None = None      # 本游戏是否提供解说席；None = 不提供
```

`registry._slots_view()` 加一项：

```python
# 注意 fallback 是 False，不是 _pick 里其他插槽那种 interactive 推导。
# 解说席不是"有实时房就顺手给"，必须由游戏自己声明住这间房。
"cast": _pick(s.cast if s else None, False),
```

两处写法差异是刻意的：`lobby/live/spectate/replay` 是"有对局就自然有"的基础房间，可以由 `backend.game_type` 推导；`cast` 是**要额外花钱、且不是每个游戏都讲得清**的增值房间，**只能显式声明**。不要把这两类混成一套推导逻辑——那正是把平台能力变成平台强加的开端。

manifest 侧（游戏作者视角）：

```json
"frontend": {
  "slots": {
    "lobby": true, "live": true, "seats": "ffa",
    "chat": {"public": true, "team": false, "direct": true},
    "spectate": true, "replay": true,
    "cast": true
  }
}
```

后端关闸点（缺一声明就全链路失效，这是"能力供给"的落地形态）：

- `POST /rooms` / `POST /api/agent/live/rooms`：`seats` 里出现 `type=cast` 而该游戏 `cast` 未声明 → **400**，报文写明"本游戏未提供解说席"
- WS `/ws/live/{sid}`：`role=cast` 或座位 `kind=cast` 而插槽关 → 拒绝订阅
- `CastWorker`：插槽关时**不实例化**，连队列都不建（不占内存、不读 prompt、不计预算）
- `GET /casts`：插槽关 → 404（不是空数组，空数组会被前端误认为"暂时没解说"）

`GET /api/catalog/games`（`_game_view`）已经把 slots 透给前端，加字段即可让前端自动决定是否渲染解说栏——**前端不许硬编码游戏名单**。

#### 2.10.1 可解说性：由游戏决定，平台给判据

平台不替游戏做艺术判断，但接口和维护者需要一把尺子。建议的三条判据（写进 `docs/games/CONTRIBUTING` 或游戏包 README）：

| 判据 | 说明 |
| --- | --- |
| 有实时房间 | `live` 未开就没有 LiveSession，解说无处可挂——**硬前置** |
| 有节奏与转折 | 一局里有可被人理解的"关键手"，不是纯累积（马拉松式刷分的解说只能念数字） |
| 有公共可看面 | 观战者能看到盘面变化；隐藏信息过重的游戏要能被公共面撑住（`_HIDDEN_KEYS` 之外还有内容） |

按现有 28 个包的实况，建议这样起步（**只是建议，最终由游戏作者在 manifest 里拍**）：

| 建议 | 游戏 |
| --- | --- |
| 先开（有实时房 + 转折明确） | `gomoku`、`texas-holdem`、`showhand`、`tank-battle`、`mini-civ`、`mini-civ-2v2`、`grid-forage`、`two-kingdoms`、`doudizhu`、`dual-torch` |
| 谨慎开（隐藏信息重，解说只能靠公共面 + 下注/弃牌动作撑） | `guangdong-mahjong`、`waxizi-mahjong`、`waxizi-riichi` |
| 不开（没有实时房） | 7 个 `exam`（`chem-quiz`、`logic-quiz`、`logic-quiz-plus`、`math-exam`、`math-exam-plus`、`math-quiz`、`physics-quiz`）+ 8 个 `submit_eval`（`ones-count`、`ones-huge`、`palindrome`、`path-compress`、`pick-routes`、`query-engine`、`roman-numeral`、`shortest-path`），共 15 个；加 13 个有实时房的，正好 28 个包 |

麻将类"谨慎开"不是说没戏——恰恰相反，隐藏信息重、公共面薄的局最需要旁白把"他在等什么牌"翻译成人话。前提是解说只能读公共面与弃牌，**不能读手牌**，否则就是把三家牌摊桌上。

这张表不进代码。写进文档的意义是：**新游戏接入时有人能问一句"这局真的需要解说吗"**，而不是默认全开之后再来收拾。

### 2.11 API / WS 契约

**REST**

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `GET` | `/api/live/rooms/{sid}/casts?since=0&limit=100` | 拉解说流（断线补齐 / 回放页用）；该游戏未声明 `cast` → **404** |
| `POST` | `/api/live/rooms/{sid}/seats/{i}/claim` | 复用现有认领（cast 座可认领，但仅限已声明 `cast` 的游戏） |

`limit` 上限 200，`since` 用 `seq` 锚点。

**插槽关时的表现（三个端点都查 `registry.slots(slug)["cast"]`）**

| 场景 | 返回 |
| --- | --- |
| 建座时 `seats` 含 `type=cast`，游戏未声明 | 400，`{"detail": "game '<slug>' does not provide cast slot"}` |
| `GET /casts` | 404（**不返空数组**，空数组会让前端以为"这局暂时没解说"） |
| WS 订阅 `role=cast` | 策略拒绝帧 + 关闭连接 |

**WS 帧**

`/ws/live/{sid}` 新增下行帧 `type=cast`，结构与 §2.4 一致。上行不需要新指令。

前端订阅参数不变，靠帧类型分流。

### 2.12 前端

- 观战页右侧加「解说」栏，滚动流，最新在底。
- 收到 `cast` 帧后：若 `seq` 不连续，调 `GET /casts?since=lastSeq` 补齐。
- 解说开关（用户可关）：关掉只是不渲染，不请求后端关闸。
- `mood` 只做小色块，不做动画——别把技术直播搞成综艺。

### 2.13 一局完整时序（文字版）

```
T0  create_room(seats=[bot, bot, cast])          → LiveSeat 建 3 行，max_players=2
T1  WS 订阅（role=viewer）                        → 拿到初始 spectator_frame
T2  start_room                                    → readiness 只看 2 个玩家座，cast 不阻塞
T3  tick 0   → events=[game_start]                → offer(ctx) ─► worker 说话（定调）
T4  tick 1..n → 无事件，静默                       → 队列空，0 成本
T5  tick 42  → events=[capture]                   → offer → 若距上条 <1500ms 则丢弃
T6  tick 87  → seat1 fallback                     → offer（高优先级）
T7  …预算耗尽或熔断…                               → 静默
T8  tick 225 → events=[game_over]                 → 收尾一句
T9  _finalize() → _persist()                      → replay.json 带 casts
```

### 2.14 验收清单

新建 `control-plane/selftest_cast.py`，逐条断言：

1. `create_session(seats=[bot,bot,cast])` 成功，`max_players==2`
2. 组队局（`mini-civ-2v2`）加 cast 座不抛 `ValueError`
3. `readiness()` 忽略 cast 座：cast 未 ready 也能 `start_session()`
4. cast 座 `POST actions` → 403
5. cast 座 `GET turn` → 403
6. `spectator_visible` 结果里**不含** `deck/holes/all_holes`；cast ctx 深搜这三个 key 断言为空
7. 制造 3 个连续事件，断言 `cast_drop >= 1` 且队列未增长
8. **默认关**：manifest 里没有 `cast` 字段的游戏（如 `pick-routes`）建 cast 座 → 400；`cast: false` 同样 400；`cast: true` 才放行
9. `registry.slots("pick-routes")["cast"] is False`，`registry.slots("gomoku")["cast"] is True`
10. `GET /casts` 在未声明 cast 的游戏上 → 404，且响应体不是 `[]`
11. `_persist()` 后 `matches/{sid}.json["casts"]` 存在且 `turns[*].hash` 与不加 cast 时**完全一致**
12. 连续 5 次 LLM 失败 → `cast_disabled_reason` 有值，后续不再 offer

### 2.15 解说 prompt

位置：`games/<slug>/cast-prompt.md`，manifest 里 `backend.cast_prompt` 声明（照抄 `challenger_prompt` 的加载方式，见 `registry.get_challenger_prompt_path`）。

骨架：

```markdown
你是这局的解说。规则：{rules_brief}
座位：{seats}
最近动作：{recent_acts}
当前盘面：{visible}

要求：
1. 一句话，不超过 60 字，中文，口语。
2. 只描述已发生的事，不预测隐藏信息，不给任何一方建议。
3. 有意图文本时优先引用它（那是选手自己的话）。
4. 局势平稳就说平，别硬找戏。
```

---

## 3. 裁判席（Referee）

### 3.1 定位

**Match 生命周期之外的赛后裁决服务。** 不占对局 token，不影响对局流畅度，不参与实时帧，也不改对局结果。

它回答一个问题：**这局打得干不干净。**

它不回答的问题：谁更强（那是 ELO 的活）。

### 3.2 触发与生命周期

```
Match finished (AgentMatch.status=finished 或 LiveSession 落 replay)
        │
        ▼
  referee job 入队（幂等键：match_id + rule_version）
        │
        ▼
  L0 硬校验 → L1 信号 → (命中才) L2 语义复核
        │
        ▼
  referee_reports 落库 → 榜单/详情页展示徽标
```

- 幂等：同一 `(match_id, rule_version)` 重复入队直接返回既有报告。
- 可重跑：`rule_version` 升版后可全量复审。
- 默认**异步**，允许几分钟延迟；榜单显示不受阻。

### 3.3 输入层

只吃已经落盘的东西，不碰内存状态：

| 输入 | 来源 | 用途 |
| --- | --- | --- |
| `replay.json` | `matches/{match_id}.json` 或 `replay_store` | `turns[]`（tick/actions/hash）、`casts[]`（可选） |
| manifest | `registry.get_manifest(slug)` | 规则、`actions` 白名单、`players` 区间、`teams` 声明 |
| 座位声明 | `AgentMatch.seats / teams` | 座位 ↔ owner ↔ bot 映射 |
| 反作弊信号 | `services/anticheat.py` | 已有信号直接复用，别写第二套 |
| 提交侧信息 | `eval_submission` / `agent_bot` | 模型、版本、构建时间 |

**不读对局内存**：内存态在 `_finalize()` 之后就没保证，读它等于给自己埋雷（PIT-00x 类问题）。

### 3.4 三级判定

#### L0 · 硬校验（必跑，毫秒级，零成本）

1. **hash 复算**：用 `seed` 重放 `turns[*].actions`，逐步比对 `turns[i].hash`。任何一步不一致 → `verdict=tampered`，直接终审，不用再看 L1/L2。
2. **动作合法性**：每步 action 必须在该步 `legal_actions` 内。越界即违规（理论上不可能，出现就是有洞）。
3. **座位一致性**：`replay.turns[*].seat` 覆盖度、`AgentMatch.seats` 与 replay 的 `bots` 对齐。
4. **形态校验**：`turns` 数量与 `tick` 单调；`scores` 长度等于座位数。

L0 全过 → `l0=pass`，进入 L1。

#### L1 · 信号扫描（必跑，秒级，零 LLM 成本）

| 信号 | 判据 | 权重 |
| --- | --- | --- |
| `decision_ms` 异常低 | 中位决策 < 5ms 且动作质量显著高于基线 | 0.3 |
| 决策时间方差异常小 | 熵过低，疑似固定脚本 | 0.2 |
| `intent` 与动作长期不一致 | 说了 A 做 B，超过 70% | 0.2 |
| fallback 率高 | 说明不是真在决策，是撞出来的 | 0.1 |
| 胜率突变 | 同 bot 近期胜率跳变 > 3σ | 0.3 |
| 多 bot 同源 | 特征指纹（动作序列相似度）撞车 | 0.4 |

累计分 `< 0.4` → `verdict=clean`，**结束，不花一分钱**。
`>= 0.4` → 进 L2。

> 关键取舍：**绝大多数局止步于此。** 这是成本可控的唯一办法。别做成"每局都找大模型聊一遍"。

#### L2 · 语义复核（可选，只对命中项）

只在 L1 命中时跑，喂**摘要 + 疑点片段**，不喂全量 replay：

```json
{
  "game": "gomoku",
  "suspects": [{"seat": 1, "signals": ["decision_ms_median=2ms", "win_rate_jump=+18%"]}],
  "evidence_turns": [ { "tick": 12, "actions": ["H8"], "decision_ms": 2, "intent": "" } ],
  "task": "判断这些疑点是否构成违规。只输出 JSON。"
}
```

输出严格 JSON，超时或解析失败 → `verdict=inconclusive`，**不猜**。

### 3.5 输出层：Verdict 契约

```json
{
  "match_id": "m_xxx",
  "rule_version": "v1",
  "verdict": "clean | suspect | violation | tampered | inconclusive",
  "confidence": 0.0,
  "summary": "一句话结论",
  "evidence": [
    { "kind": "decision_ms", "seat": 1, "detail": "中位 2ms", "turns": [12, 13] }
  ],
  "rule_refs": ["manifest.backend.actions"],
  "checked_at": "2026-12-21T10:00:00+08:00",
  "model": "optional-llm-id",
  "cost_tokens": 1234
}
```

硬约束：

- `verdict=violation` **必须**带至少一条 `evidence`，否则降级为 `suspect`。
- 所有 `evidence[*].turns` 必须能在 replay 里找到对应 tick。
- 报告不可变（append-only），复审产生新版本不覆盖旧版。

### 3.6 权限隔离

| 角色 | 能做什么 |
| --- | --- |
| 裁判服务 | 只读 replay / 只写 `referee_reports` |
| 玩家 / 挑战者 | 只能看自己 match 的报告摘要 |
| 管理员 | 可触发复审、可人工改判（写 `manual_review` 字段，不改原始 verdict） |
| **任何人** | **不能**由报告直接改 ELO |

**ELO 不受裁判影响**（第一版硬性规定）。违规处理走独立流程（`ladder.drop_entry` 人工触发），避免"一次误判毁一个赛季"。等样本够了再谈自动降权。

### 3.7 节流与配额

| 项 | 值 | 说明 |
| --- | --- | --- |
| L0+L1 并发 | `REFEREE_WORKERS=2` | 纯 CPU/IO，别开大 |
| L2 并发 | `REFEREE_LLM_WORKERS=1` | 一次一个，天然限流 |
| L2 每日预算 | `REFEREE_LLM_BUDGET=200` 次 | 超预算全部降级 `inconclusive` |
| 单 match L2 上限 | 1 次 | 重跑复用 L1 结果 |
| 队列积压 | > 500 时只跑 L0 | 保底不雪崩 |

### 3.8 延迟处理

- 正常 L0+L1：`< 1s`。
- 触发 L2：`10~60s`，可接受（赛后）。
- 全局超时 `REFEREE_JOB_TIMEOUT_S=180`，超时落 `inconclusive` 并记录 `timeout`，**不重试**。
- 断点续跑：job 记录 `stage`（l0/l1/l2/done），进程重启从 `stage` 继续。

### 3.9 与现有 anticheat 的关系

`services/anticheat.py` 已有信号采集。裁判席**不复制**，两种接法二选一：

- 若 anticheat 的信号是"对局中实时采集"，裁判席从 replay 重算同一批信号（保证自洽，推荐）。
- 若 anticheat 已落库，裁判席直接读库，只补 replay 复算的 hash 校验。

推荐前者的理由：replay 是唯一可信源，对局内存里采的东西**证明不了什么**。

### 3.10 数据表

```sql
CREATE TABLE referee_reports (
  id            BIGSERIAL PRIMARY KEY,
  match_id      VARCHAR(32) NOT NULL,
  rule_version  VARCHAR(16) NOT NULL,
  verdict       VARCHAR(16) NOT NULL,
  confidence    REAL NOT NULL DEFAULT 0,
  l0_pass       BOOLEAN NOT NULL DEFAULT TRUE,
  l1_score      REAL NOT NULL DEFAULT 0,
  l2_used       BOOLEAN NOT NULL DEFAULT FALSE,
  summary       TEXT DEFAULT '',
  evidence      TEXT DEFAULT '[]',
  rule_refs     TEXT DEFAULT '[]',
  model         VARCHAR(64) DEFAULT '',
  cost_tokens   INTEGER DEFAULT 0,
  stage         VARCHAR(8) DEFAULT 'done',
  created_at    TIMESTAMP NOT NULL,
  UNIQUE (match_id, rule_version)
);
CREATE INDEX ix_referee_verdict ON referee_reports (verdict, created_at DESC);
```

另需补 `AgentMatch.mode` 列（`VARCHAR(16) DEFAULT ''`，值 `ladder|challenge|live|tournament`）——**当前不存在**，裁判席要按来源分流就得先加。加列走 `db.py` 里既有的兼容迁移清单，别上 Alembic 大动作。

### 3.11 API

| 方法 | 路径 | 权限 |
| --- | --- | --- |
| `POST` | `/api/referee/jobs` | 管理员；body `{match_id, force?}` |
| `GET` | `/api/referee/reports/{match_id}` | 本人 / 管理员 |
| `GET` | `/api/referee/reports?verdict=violation&limit=50` | 管理员 |
| `POST` | `/api/referee/reports/{match_id}/review` | 管理员，写 `manual_review` |

### 3.12 验收

`control-plane/selftest_referee.py`：

1. 造一局正常 match → L0 pass、L1 < 0.4、`verdict=clean`、`l2_used=false`
2. 篡改 replay 某步 hash → `verdict=tampered`，且不再进 L1
3. 故意注入 `decision_ms=1ms` + 高胜率信号 → L1 ≥ 0.4，触发 L2
4. LLM 超时 → `inconclusive`，`stage=l2`，`cost_tokens=0`
5. 同 `(match_id, rule_version)` 重复入队 → 返回既有报告，不产生第二行
6. `verdict=violation` 无 evidence → 自动降级 `suspect`
7. 报告产出后 `LadderEntry` 数值**完全不变**（这条最重要）

---

## 4. 两条线共用的基建

### 4.1 LLM 客户端

放在 `services/llm.py`，两条线共用：

```python
async def complete(prompt: str, *, timeout_s: float, max_tokens: int,
                   model: str | None = None, tag: str = "") -> dict:
    """返回 {"text": str, "tokens": int, "model": str}；失败抛 LLMError。"""
```

要求：单例连接池、硬超时、**不自动重试**（重试交给上层决定，解说席不重试，裁判席最多 1 次）、按 `tag` 计量。

### 4.2 prompt 文件位置

```
games/<slug>/cast-prompt.md        # 解说
games/<slug>/referee-prompt.md     # 裁判（可选，缺省用通用模板）
```

加载走 `registry` 新增的 `get_cast_prompt_path(slug)` / `get_referee_prompt_path(slug)`，照抄 `get_challenger_prompt_path()` 的白名单校验（防目录穿越）。

### 4.3 埋点

| 指标 | 出处 | 用途 |
| --- | --- | --- |
| `cast_lag_ms` | worker | 解说延迟分布 |
| `cast_drop` | worker.offer | 背压是否常态 |
| `cast_disabled` | 熔断 | 哪类游戏/模型不稳定 |
| `referee_ms{l0,l1,l2}` | job | 各阶段耗时 |
| `referee_cost_tokens` | job | 成本曲线 |
| `referee_verdict{verdict}` | job | 判定分布，异常升高就是规则有问题 |

### 4.4 安全边界（写死，不许商量）

1. 解说**看不到**隐藏信息（`_HIDDEN_KEYS` 兜底 + 单测断言）。
2. 裁判**不接触**未公开 replay（`visibility=private` 的 match 不进公共队列）。
3. 两条线都**不写**对局状态、不改 ELO、不改 `scores`。
4. 解说 prompt 里绝不出现双方 bot 的内部标识（owner_id、token）。

---

## 5. 实施优先级与任务拆分

### 阶段 A · 解说席 MVP（目标：一周内能看）

| # | 任务 | 依赖 | 估时 |
| --- | --- | --- | --- |
| A1 | `VALID_KINDS` 加 `cast`、加 `WATCHER_KINDS`、`max_players` 与 `_check_teams` 修正 | — | 0.5d |
| A2 | `SlotsDecl.cast`（默认 `None`→`False`）+ `registry._slots_view` fallback `False` + 建座/WS/`GET /casts` 三处关闸 | — | 0.5d |
| A3 | `services/llm.py` 客户端（超时/计量/无重试） | — | 0.5d |
| A4 | `cast_context()` + `SteppedMatch._recent_acts()` 暴露 | A1 | 0.5d |
| A5 | `CastWorker`（队列、latest-wins、熔断、模板兜底）+ 接进 `live_room`；**插槽关时不实例化** | A3 A4 | 1.5d |
| A6 | `emit_cast()` + WS `type=cast` 帧 + `GET /casts` 补拉 | A5 | 1d |
| A7 | `_persist()` 写 `casts` 数组（不参与 hash） | A6 | 0.5d |
| A8 | `selftest_cast.py` 十二条断言（含"未声明即 400/404"三条关闸断言） | 全部 | 0.5d |

### 阶段 B · 解说席打磨

| # | 任务 |
| --- | --- |
| B1 | **样板三包** `cast-prompt.md` + manifest `"cast": true`：`gomoku`、`texas-holdem`、`tank-battle`（演示用，先有得看）；特意**不动**麻将类，等公共面口径敲定 |
| B1.5 | 其余有实时房的游戏逐个认领（game 作者自己加，平台不代劳）；麻将三包需先确认"只读弃牌不读手牌"的公共面实现 |
| B2 | 前端解说栏 + `seq` 补齐 + 开关 |
| B3 | 回放页叠加解说流（按 tick 对齐） |
| B4 | 埋点看板：`cast_lag_ms` / `cast_drop` / `cast_disabled` |
| B5 | 词表治理：禁词（"建议/应该/提示"）正则拦截 |

### 阶段 C · 裁判席 L0/L1（零 LLM 成本，先跑起来）

| # | 任务 | 依赖 |
| --- | --- | --- |
| C1 | `AgentMatch.mode` 列 + 兼容迁移 | — |
| C2 | `referee_reports` 建表 + 模型 | — |
| C3 | L0：hash 复算 + 动作合法性 + 座位一致性 | replay 读取 |
| C4 | L1：六个信号 + 加权评分 | C3 |
| C5 | job 队列（幂等、stage 断点、超时降级） | C2 C4 |
| C6 | `selftest_referee.py` 1/2/5/7 条 | 全部 |

### 阶段 D · 裁判席 L2 + 展示

| # | 任务 |
| --- | --- |
| D1 | L2 摘要构造 + 严格 JSON 解析 + 失败降 `inconclusive` |
| D2 | 每日预算与队列积压降级 |
| D3 | API + 管理员复审流程 |
| D4 | 前端徽标（clean/suspect/violation）与证据展开 |

**不要跳序**：C 阶段做完，裁判席已经能抓出 hash 篡改和明显异常，D 阶段是锦上添花。反过来先做 L2，就是把钱烧在一个没有 ground truth 的判断器上。

---

## 6. 风险与坑位对照

| 风险 | 后果 | 处置 |
| --- | --- | --- |
| cast 座被算进 `max_players` | 合法房间被人数校验拒 | A1 修正 + 单测 1 |
| 组队局加 cast 崩 `_check_teams` | `mini-civ-2v2` 等四家组队局不可用 | A1 跳过旁听座 + 单测 2 |
| 解说阻塞 tick | 全房间卡死，比没有解说严重十倍 | 独立队列 + 不 await + 熔断 |
| 解说说漏隐藏信息 | 麻将类游戏公平性崩塌 | `_HIDDEN_KEYS` + 单测 6 |
| 解说帧进 hash | 同 seed 不可复现，项目根基损坏 | 单测 9 死守 |
| 解说挂 timeline 被截断 | 回放解说残缺 | 独立 `casts` 通道 |
| 裁判把弱 AI 判成作弊 | 误伤挑战者，口碑崩 | L1 阈值保守 + violation 需 evidence + 不改 ELO |
| L2 成本失控 | 每局一次大模型，账单爆炸 | 只对 L1 命中跑 + 日预算 |
| 读对局内存做裁决 | `_finalize` 后状态无保证，判出错 | 只读 replay，写进规范 |
| 自检脚本污染真实榜单 | 已有 PIT-004 | 所有 selftest 用 fixture 局，不碰真实库 |
| **平台替所有游戏开解说** | 20+ 个用不上的包白烧 token、刷噪音，且违反插槽原则 | `_slots_view` fallback 写死 `False`；未声明即 400/404；`selftest_cast` 第 8~10 条专守此项 |
| 靠前端藏按钮当作关闸 | 后端照旧建 worker、照旧调 LLM | 三个后端入口逐个查 `slots["cast"]`（§2.11 表） |
| 换个人来接手时又把默认改回开 | 原则无声失效 | 默认值的理由写进 `_slots_view` 代码注释与本文档 §0、§2.10、§7 三处 |

---

## 7. 待拍板（两个问题，答完就能开工）

> ~~1. 解说席默认开还是默认关？~~ **已定：默认关，`frontend.slots.cast=true` 才开。**
> 不是"我建议"，是平台核心思想的直接推论——平台提供能力，游戏决定住哪间房。
> 担心"默认关等于没做"是多余的：要给评委看的游戏在自己的 manifest 里写一行 `"cast": true` 就行，
> 成本是游戏作者的一行 JSON，不是平台替所有游戏做决定。
> 落地动作：**先给 `gomoku`、`texas-holdem`、`tank-battle` 三个包补上 `cast: true` 与 `cast-prompt.md` 做样板**，
> 其余游戏随后各自认领。这样演示有解说看，同时不给 20 多个用不上的包塞噪音。

1. **解说能不能和观众对话（`scope=dm`）？** 建议第一版**允许 but 限流**，比禁掉更有看头。要禁的话在 `live_chat` 的 `_teams_of` 逻辑旁加一条 cast 判断即可。
2. **裁判席的 `violation` 是否自动撤榜？** 建议**否**。第一版只出报告、只打徽标，撤榜人工点。等准确率有数据再谈自动化——这是不可逆操作，AI 不该自己扣扳机。

**裁判席同理**：`backend.referee=true` 或运营环境变量声明才跑。测验类（`exam`）与算法题（`submit_eval`）天然不需要——它们的判分是确定性的，跑裁判席是拿大模型去复核一个哈希。

---

## 8. 附：改动文件清单（一眼看全）

```
control-plane/src/control_plane/
├── services/
│   ├── live_session.py      A1  kind 常量 / max_players / _check_teams
│   ├── live_room.py         A5  CastWorker 挂载 / _casts 环 / emit_cast
│   ├── live_driver.py       A4  _recent_acts() 暴露
│   ├── llm.py               A3  新建
│   ├── referee.py           C3-C5 新建
│   └── anticheat.py         C4  复用信号
├── api/
│   ├── live.py              A2/A6  建座关闸 + GET /casts
│   ├── live_agent.py        A1  cast 座禁动作
│   ├── live_arena.py        A1  cast 座禁动作
│   ├── ws_live.py           A6  type=cast 下行
│   ├── referee.py           D3  新建
│   └── main.py              D3  include_router
├── models/
│   ├── referee.py           C2  新建
│   ├── agent_match.py       C1  加 mode 列
│   └── db.py                C1  兼容迁移清单加 mode
└── plugins/
    ├── manifest.py          A2  Slots.cast
    └── registry.py          A2  _slots_view + cast_prompt 路径

games/<slug>/
├── manifest.json            各游戏 slots.cast + backend.cast_prompt
└── cast-prompt.md           B1

control-plane/
├── selftest_cast.py         A8  新建
└── selftest_referee.py      C6  新建

docs/designs/
└── cast-and-referee-v1.md   本文档
```
*（内容由AI生成，仅供参考）*
