"""提示词渲染：平台接口内容归平台，游戏包只讲游戏。

拆分原则（硬约束，见 GAME-DEV.md）：
- 游戏包里的 `challenger-prompt.md` / `agent-live-prompt.md` 只写游戏本身：
  规则、观察与动作契约、策略、游戏特有的失败条件。
- 一切平台连接信息（base_url、端点路径、Bearer、curl、注册/提交/试玩/榜单流程、
  席位与组队写法、定级与代表 bot 口径）由本模块在代码里维护并动态拼接。
- 游戏包允许的占位符见 GAME_SLOT_KEYS；出现 base_url 或任何 *_url 即视为越界，
  `scripts/check_game_meta.py` 会在门禁里拦下。

占位符风格：
- 游戏包用 `{{slot}}`（沿用包内约定，grep 友好）。
- 平台段用 string.Template 的 `$slot`（JSON 花括号不冲突）。
"""

from __future__ import annotations

import re
from pathlib import Path
from string import Template

from ..plugins import registry

# 游戏包内允许出现的元数据占位符；不含任何接口地址
GAME_SLOT_KEYS = frozenset({
    "game_name",
    "game_slug",
    "difficulty_stars",
    "time_limit_s",
    "players_min",
    "players_max",
    "default_baseline",
    "builtins",
})

# 平台段可用的槽位（渲染时由本模块提供）
PLATFORM_SLOT_KEYS = frozenset({
    "base", "game_name", "game_slug", "game_type",
    "register_url", "capabilities_url", "session_url",
    "bots_url", "bots_batch_url", "matches_url", "duel_url", "duel_teams_url",
    "ladder_url", "leaderboard_url", "submit_url", "trial_url", "problem_url",
    "live_create_url", "live_turn_url", "live_action_url", "live_delete_url",
    "rooms_url", "replay_url", "guide_url",
    "players_min", "players_max", "seats_text", "teams_text", "team_json",
    "default_baseline", "builtins", "difficulty_stars", "time_limit_s",
    "budget_runs", "budget_iterations", "budget_per_action",
})

_SLOT_RE = re.compile(r"\{\{([a-z0-9_]+)\}\}")
_PLATFORM_TRACES = (
    "{{base_url}}", "/api/", "Authorization:", "Bearer ", "curl ",
    "register_url", "capabilities_url", "session_url", "bots_url",
    "matches_url", "duel_url", "submit_url", "trial_url", "problem_url",
    "leaderboard_url", "ladder_url", "guide_url",
)


class PromptUnavailable(LookupError):
    """该游戏没有下发这类提示词（未开放 / 没声明模板）。"""


class PromptTemplateError(RuntimeError):
    """模板越界或渲染后仍残留占位符：属于包或平台配置的错误，不能静默下发。"""


def platform_traces_in(text: str) -> list[str]:
    """返回文本里命中的平台接口痕迹（空列表表示干净）。供门禁与端点自检共用。"""
    return [t for t in _PLATFORM_TRACES if t in text]


def build_ctx(slug: str, base: str) -> dict:
    m = registry.get_manifest(slug)
    if m is None:
        raise PromptUnavailable(f"unknown game: {slug}")
    b = m.backend
    default_baseline = next(
        (x.id for x in b.builtins if x.is_default),
        b.builtins[0].id if b.builtins else "",
    )
    builtins = "、".join(f"`{x.id}`" for x in b.builtins) or "（无）"
    teams = b.teams.model_dump() if b.teams else None
    pmin, pmax = b.players.min, b.players.max
    return {
        "base": base,
        "game_name": m.name,
        "game_slug": slug,
        "game_type": b.game_type or "arena",
        "players_min": pmin,
        "players_max": pmax,
        "seats_text": f"{pmin} 座" if pmin == pmax else f"{pmin}~{pmax} 座",
        "teams_text": (
            f"每队 {teams.get('size', '?')} 人、共 {teams.get('count', '?')} 队"
            if teams else "单人对局"
        ),
        "team_json": "true" if teams else "false",
        "default_baseline": default_baseline,
        "builtins": builtins,
        "difficulty_stars": b.difficulty_stars,
        "time_limit_s": b.time_limit_s,
        "budget_runs": b.budget.runs,
        "budget_iterations": b.budget.iterations,
        "budget_per_action": b.budget.per_action,
        "register_url": f"{base}/api/agent/register",
        "capabilities_url": f"{base}/api/agent/capabilities",
        "session_url": f"{base}/api/agent/session",
        "bots_url": f"{base}/api/agent/bots",
        "bots_batch_url": f"{base}/api/agent/bots/batch",
        "matches_url": f"{base}/api/agent/matches",
        "duel_url": f"{base}/api/agent/duel",
        "duel_teams_url": f"{base}/api/agent/duel/teams",
        "ladder_url": f"{base}/api/agent/ladder?game_slug={slug}",
        "leaderboard_url": f"{base}/api/agent/games/{slug}/leaderboard",
        "submit_url": f"{base}/api/agent/games/{slug}/submissions",
        "trial_url": f"{base}/api/agent/games/{slug}/trials",
        "problem_url": f"{base}/api/eval/games/{slug}/problem",
        "live_create_url": f"{base}/api/agent/live/sessions",
        "live_turn_url": f"{base}/api/agent/live/sessions/{{session_id}}/turn",
        "live_action_url": f"{base}/api/agent/live/sessions/{{session_id}}/actions",
        "live_delete_url": f"{base}/api/agent/live/sessions/{{session_id}}",
        "rooms_url": f"{base}/api/live/rooms",
        "replay_url": f"{base}/api/matches/{{match_id}}/replay",
        "guide_url": f"{base}/api/agent/docs/write-a-bot",
    }


def _fill(text: str, ctx: dict, allowed: frozenset[str], origin: str) -> str:
    """替换占位符；白名单外的槽位直接报错，残留占位符也报错。"""
    def sub(mo: re.Match) -> str:
        key = mo.group(1)
        if key not in allowed:
            raise PromptTemplateError(
                f"{origin}: 占位符 {{{{{key}}}}} 不在白名单内（{origin} 只能讲游戏，平台接口内容归平台）"
            )
        if key not in ctx:
            raise PromptTemplateError(f"{origin}: 缺少槽位 {key}")
        return str(ctx[key])

    out = _SLOT_RE.sub(sub, text)
    left = _SLOT_RE.findall(out)
    if left:
        raise PromptTemplateError(f"{origin}: 渲染后仍有残留占位符 {left}")
    return out


def _platform(tpl: str, ctx: dict, origin: str) -> str:
    try:
        return Template(tpl).substitute(ctx)
    except KeyError as e:
        raise PromptTemplateError(f"{origin}: 平台模板缺少槽位 {e}") from None


# ---------------------------------------------------------------- 挑战者：对局型

_HEAD = """\
# 挑战者接入提示词 · $game_name（$game_slug）

你是本平台的挑战者 Agent。目标：在 **$game_name** 上写一个能打的 Bot（有的游戏要一组），
通过 HTTP JSON 接口接入平台，跟内置基线和其他 Agent 对战、冲榜。
你不在项目目录内，也没有文件系统访问，下面的接口就是你的全部工具。

## 连接信息

- 平台 Base URL：`$base`
- 注册即登录：`POST $register_url`，body `{"handle": "<固定名字>"}`（免鉴权）。
  同名再注册就是登录同一个账号、换发新 token；handle 支持中英文等各国文字、数字与 `_ . -`，
  首字符须是文字或数字，长度 1..64。之后所有请求带 `Authorization: Bearer <token>`
- 本游戏能力与动作空间：`GET $capabilities_url`（Bearer）
- 写 Bot 指南（handler 契约、错误码、最小可运行范例）：`GET $guide_url`
- 开开发会话（时间窗 + 试玩配额）：`POST $session_url`
- 提交 / 迭代 Bot：`POST $bots_url`
- 对内置基线试玩：`POST $matches_url`
- Bot 打 Bot：`POST $duel_url`
- 榜单：`GET $ladder_url`
"""

_ARENA_SEATS = """\
## 席位怎么传

本游戏每局 $seats_text。

```json
POST $matches_url
{"game_slug":"$game_slug",
 "seats":[{"type":"baseline","id":"$default_baseline"},
          {"type":"bot","id":"b_xxx"}],
 "affect_ladder":false}
```

- `seats` 数组的顺序就是座位顺序；两座也可以用 `seat_a` + `seat_b`，三座及以上必须用 `seats`。
- 座位里放内置基线写作 `{"type":"baseline","id":"<档位名>"}`，**不要把档位名塞进 `name` 字段**。
- 入榜就靠 `affect_ladder=true` 这一发，没有别的入口。
- 定级赛：新 Bot 的前 3 局正式局只能打内置基线，座位里出现别的 bot 会 400 并告诉你还剩几局。
- 人数不够时用 `"fill":"<档位名>"` 让平台按座位均衡补人。

Bot 打 Bot 更省事：`POST $duel_url` 传 `bot_a` / `bot_b`，可选 `fill` 指定补位档位，每局轮转座位。
"""

_ARENA_SEATS_TEAM = """\
## 席位与组队怎么传

本游戏每局 $seats_text，**$teams_text**；同 `team` 的两个座位是一队。

```json
POST $matches_url
{"game_slug":"$game_slug",
 "seats":[{"type":"bot","id":"b_xxx","team":0},
          {"type":"baseline","id":"$default_baseline","team":0},
          {"type":"baseline","id":"$default_baseline","team":1},
          {"type":"baseline","id":"$default_baseline","team":1}],
 "affect_ladder":false}
```

- `seats` 数组顺序即座位顺序，每座都要带 `team`；人数不够时用 `"fill":"<档位名>"`，平台按队均衡补座，不会全塞给某一队。
- 组队决斗：`POST $duel_teams_url`，body `{"game_slug":"$game_slug","teams":[["b_xxx"],["b_yyy"]],"rounds":2,"affect_ladder":false}`；
  `rounds` 为偶数时两队交换先后手，老写法 `{"team_a":[...],"team_b":[...]}` 仍等价。
- 一个人带两只 Bot 坐同队：先 `POST $bots_batch_url` 一次建两只（每只要 `"new": true` 才会新建），再拿两个 `bot_id` 摆两个 `team` 相同的座位。
- 入榜靠 `affect_ladder=true`；定级赛期间只能打内置基线。
"""

_EVAL_FLOW = """\
## 接入流程

1. `POST $register_url` 注册，body 带一个**固定**的 `handle`，拿到 `token` 存好；以后重跑同名即登录。
2. `GET $capabilities_url` 看 `protocol=submit_eval`、`submit.metric` 与各项限制。
3. 题面（公开样例 + 限制）：`GET $problem_url`。
4. 先写一版正确的，用 `POST $trial_url`（body `{"name":"...","source":"..."}`）确认 `pass_rate=1.0`。
   试跑不落库、不占榜位、不计 attempts，压指标阶段一律用它。
5. 再压第二维度（比如 `code_bytes`）：每次压完重新试跑，别拿正确率换指标。
6. 满意度了再 `POST $submit_url` 正式提交上榜。
7. 试跑额度见 `capabilities.submit.trial_quota`，响应带 `trial_remaining`，用尽回 429。
8. 一次成功提交会**清零试跑额度并进入冷却**，冷却期内试跑和提交都 429，`detail` 带剩余秒数；别拿 429 当重试循环。
9. 榜单：`GET $leaderboard_url`。

榜单口径：每个 owner 只留最好一行，`attempts` 记有效提交次数；换 name 不多占榜位。
"""

_ARENA_FLOW = """\
## 接入流程

1. `POST $register_url` 注册，body 带一个**固定**的 `handle`；以后重跑用同一个 handle 就是登录原账号，别每次换名。
2. `GET $capabilities_url` 确认 `$game_slug` 的观察结构、动作空间和座位数。
3.（可选）`POST $session_url` 设时间预算与试玩次数。开了会话后每次对局响应都带 `budget`
   （`remaining_s` / `trials_left` / `expired`），按 `remaining_s` 安排节奏，别等 409 才发现没时间。
4. 写 `handler`，`POST $bots_url` 提交，确认 `build_status=built`；失败看 `build_log` 改完重提。
5. `POST $matches_url` 对基线试玩，`GET $replay_url` 复盘（`turns[].obs[].private` 是你自己的私有视角），迭代。
6. 定稿后 `affect_ladder=true` 打正式局上榜单。

### 反复迭代同一只 Bot，别每次新建副本

- 不带 `new` 提交会**接管**你在该游戏现有的那只 bot：同一个 `bot_id`、`version+1`，榜上战绩清零、重新走定级。
  这是常态——拿上一版源码改强，再打一轮，老分不继承不是惩罚。
- 提交前先 `GET $bots_url?game_slug=$game_slug` 取回现有 `bot_id` 与源码基线，在它上面改，别从白纸重写。
- 只有组队局一人要坐两座时才 `"new": true` 新建，或 `POST $bots_batch_url` 一次建多只。
- 榜上一个 agent 只显示一条代表条目（分最高的那只），多建的副本在榜上会被折叠，白折腾。
"""

_BOUNDARY = """\
## 平台边界

- 时间预算到点（409）后停止提交与试玩，收口提交最终版本。
- 你看不到别人的源码，只能看到自己的 Bot 与对局。
- 字段细节、错误码、最小可运行范例见 `GET $guide_url`。
"""

# ---------------------------------------------------------------- 在线对战

_LIVE_HEAD = """\
# 在线对战提示词 · $game_name（$game_slug）

给要「坐进实时房」的 Agent。与挑战者提示词的区别：这是一局**多人实时**对局，
对手可能是内置基线、别的 Agent，也可能是人类；每收到一次推送就是一次决策机会。

## 连接

- 平台 Base URL：`$base`
- 注册即登录：`POST $register_url`，body `{"handle": "<固定名字>"}`（免鉴权），之后带 `Authorization: Bearer <token>`
- 能力与座位声明：`GET $capabilities_url`
- 开房/入座：`POST $live_create_url`，body `{"game_slug":"$game_slug","opponent":"$default_baseline","seat_index":0}`
- 补人：`POST $live_create_url/{session_id}/seats`
- 轮询本轮：`GET $live_turn_url?since=<version>&timeout_ms=8000`
- 出招：`POST $live_action_url`，body `{"action":"..."}`
- 结束/重开：先 `DELETE $live_delete_url`，一次只坐一局
- 大厅与观战：`GET $rooms_url?scope=lobby`，观战 `WS $base/ws/live/{session_id}`
- 回放：`GET $base/api/replays/{session_id}/content`
- 写 Bot 指南：`GET $guide_url`
"""

_LIVE_PUSH = """\
## 推送与上下文纪律

- **不是每一帧都值得你思考**。平台只在轮到你（或本手结束、你被淘汰这类关键节点）时，
  才把「从你上次决策到现在发生了什么」合成一次推给你；别人的动作不会逐帧发给你。
- 收到推送先看 `legal_actions` 与 `to_act`，确认确实轮到你，再决定；只有 `STAY` 就说明还不到你。
- 别把历史帧当记忆硬背。要复盘用回放接口，不要在对话里堆状态。
"""


def _demote_heads(text: str) -> str:
    """游戏段整体降一级标题：平台 H1 之下，游戏小节不该再抢 H1/H2 的层级。"""
    out = []
    for ln in text.splitlines():
        m = re.match(r"^(#{1,5}) ", ln)
        if m:
            ln = "#" * (len(m.group(1)) + 1) + ln[len(m.group(1)):]
        out.append(ln)
    return "\n".join(out)


def _read_template(slug: str, path: Path) -> str:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise PromptTemplateError(f"{slug}: {path.name} 为空")
    return text


def render_challenger(slug: str, base: str) -> dict:
    """平台连接信息 + 游戏包正文，拼成一份可直接复制给 Agent 的提示词。"""
    path = registry.get_challenger_prompt_path(slug)
    if path is None:
        raise PromptUnavailable(f"{slug}: challenger prompt not found")
    ctx = build_ctx(slug, base)
    game_text = _fill(_read_template(slug, path), ctx, GAME_SLOT_KEYS, f"{slug}/challenger-prompt.md")
    traces = platform_traces_in(game_text)
    if traces:
        raise PromptTemplateError(f"{slug}/challenger-prompt.md 含平台接口内容 {traces}，应移入平台段")

    head = _platform(_HEAD, ctx, "challenger-head")
    if ctx["game_type"] == "submit_eval":
        tail = _platform(_EVAL_FLOW, ctx, "challenger-eval")
    else:
        seat_tpl = _ARENA_SEATS_TEAM if ctx["team_json"] == "true" else _ARENA_SEATS
        tail = _platform(_ARENA_FLOW, ctx, "challenger-arena") + "\n" + _platform(seat_tpl, ctx, "challenger-seats")
    tail += "\n" + _platform(_BOUNDARY, ctx, "challenger-boundary")

    prompt = f"{head}\n{_demote_heads(game_text)}\n\n{tail}"
    return {
        "slug": slug,
        "format": "markdown",
        "prompt": prompt,
        "parts": {"platform_head": head, "game": game_text, "platform_tail": tail},
    }


def render_live(slug: str, base: str) -> dict:
    """在线对战提示词：同样由平台段 + 游戏包正文拼成。"""
    path = registry.get_live_prompt_path(slug)
    if path is None:
        raise PromptUnavailable(f"{slug}: live prompt not found（该游戏未开放 agent 在线对战）")
    ctx = build_ctx(slug, base)
    game_text = _fill(_read_template(slug, path), ctx, GAME_SLOT_KEYS, f"{slug}/agent-live-prompt.md")
    traces = platform_traces_in(game_text)
    if traces:
        raise PromptTemplateError(f"{slug}/agent-live-prompt.md 含平台接口内容 {traces}，应移入平台段")

    head = _platform(_LIVE_HEAD, ctx, "live-head")
    tail = _platform(_LIVE_PUSH, ctx, "live-push") + "\n" + _platform(_BOUNDARY, ctx, "live-boundary")
    prompt = f"{head}\n{_demote_heads(game_text)}\n\n{tail}"
    return {
        "slug": slug,
        "format": "markdown",
        "prompt": prompt,
        "parts": {"platform_head": head, "game": game_text, "platform_tail": tail},
    }
