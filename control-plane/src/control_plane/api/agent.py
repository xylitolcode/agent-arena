"""Agent 机器通道路由：/api/agent。

自描述、bot 提交与查询；matches 在 T7-3。owner 本期占位 local。
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..services import agent_bot, agent_meta, agent_match, agent_budget
from ..services import auth
from ..plugins import registry
from ..services.agent_budget import BudgetExhausted
from ..services.replay_store import get_replay_content
from ..services.ladder import leaderboard
from ..config import settings

router = APIRouter(prefix="/api/agent", tags=["agent"])

OWNER = "local"


def _attach_budget(owner: str, payload: dict) -> dict:
    """每次试玩/对局都附上会话预算快照，agent 随时知道还剩多少时间。"""
    s = agent_budget.get_session(owner)
    if s:
        payload["budget"] = {
            "status": s["status"],
            "time_budget_s": s["time_budget_s"],
            "remaining_s": s["remaining_s"],
            "deadline_at": s["deadline_at"],
            "trials_left": s["trials_left"],
            "expired": s["expired"],
        }
    return payload


async def current_owner(request: Request) -> str:
    """Bearer 鉴权 + 按 owner 频控；register 端点豁免。"""
    authz = request.headers.get("authorization", "")
    token = authz[7:].strip() if authz.startswith("Bearer ") else None
    try:
        owner = auth.verify(token)
        auth.check_rate(owner)
    except auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except auth.RateLimited as e:
        raise HTTPException(status_code=429, detail=str(e))
    return owner


class SeatSpec(BaseModel):
    type: str  # baseline | bot
    id: str
    # 组队局：整桌都填同一个标签体系（如 0/1 或 "red"/"blue"），全不填 = 自由混战
    team: int | str | None = None


class SubmitBotRequest(BaseModel):
    game_slug: str = ""
    name: str
    source: str
    language: str = "python"
    entrypoint: str = "bot.py"
    parent_id: str | None = None
    # 默认接管：这个游戏已有 bot 就替换它；要再养一只（2v2 摆两座）才传 true
    new: bool = False


class SubmitBotSpec(SubmitBotRequest):
    """批量提交里的单只：game_slug 可省，省了就用整批的默认值。"""
    game_slug: str | None = None


class SubmitBotsRequest(BaseModel):
    game_slug: str = ""
    bots: list[SubmitBotSpec]


class UpdateBotRequest(BaseModel):
    name: str | None = None
    is_primary: bool | None = None


class CreateMatchRequest(BaseModel):
    game_slug: str = ""
    # seats 是唯一正确的多人入口：三人局（斗地主）就传三座，顺序即座位顺序（第一个先手）。
    seats: list[SeatSpec] | None = None
    seat_a: SeatSpec | None = None
    seat_b: SeatSpec | None = None
    seed: int | None = None
    affect_ladder: bool = False
    # 座位不够 manifest 下限时用它补座（内置基线 id）；组队局会自动按队人数均衡编队
    fill: str | None = None


class DuelRequest(BaseModel):
    game_slug: str = ""
    bot_a: str
    bot_b: str
    rounds: int = 2
    seed: int | None = None
    affect_ladder: bool = False
    # 多人局缺的座位用它补（内置基线 id），不传则取该游戏第一个内置基线
    fill: str | None = None


class DuelTeamsRequest(BaseModel):
    game_slug: str = ""
    # 通用写法：teams=[[队0的 bot_id...],[队1...], ...]，2 队以上都行，每队人数相同；
    # 队数/每队人数要跟 manifest 的 teams 声明一致（没声明的游戏按总座位上限校验）
    teams: list[list[str]] | None = None
    # 兼容旧写法：等价于 teams=[team_a, team_b]
    team_a: list[str] | None = None
    team_b: list[str] | None = None
    rounds: int = 2
    seed: int | None = None
    affect_ladder: bool = False
    # 缺座用内置基线补，按队人数均衡分配
    fill: str | None = None


class SessionRequest(BaseModel):
    time_budget_s: int = 1800
    trial_budget: int = 10


class RegisterRequest(BaseModel):
    handle: str = ""


@router.post("/register", status_code=201)
def register(req: RegisterRequest) -> dict:
    """注册即登录：同 handle 复用同一 owner_id 并换发 token；created 区分新号/登录。"""
    try:
        return auth.register(handle=req.handle)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/capabilities")
def get_capabilities() -> dict:
    return agent_meta.capabilities()


_GUIDE_FILE = "12-write-a-bot.md"


def _find_guide() -> Path | None:
    """向上定位 docs/guides/<guide>，固定文件名，不接受外部路径，防越权。"""
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "docs" / "guides" / _GUIDE_FILE
        if cand.exists():
            return cand
    return None


@router.get("/docs/write-a-bot")
def write_a_bot_guide() -> dict:
    """免鉴权下发《给 Agent 写 Bot 详细指南》全文（markdown），供写 bot Agent 细读。"""
    p = _find_guide()
    if p is None:
        raise HTTPException(status_code=404, detail="guide not found")
    return {"slug": "write-a-bot", "format": "markdown", "content": p.read_text(encoding="utf-8")}


@router.get("/games/{slug}/challenger-prompt")
def challenger_prompt(slug: str, request: Request) -> dict:
    """免鉴权下发该游戏包的挑战者接入提示词，动态拼接 base_url 与连接信息，可直接复制给挑战者 Agent。"""
    path = registry.get_challenger_prompt_path(slug)
    m = registry.get_manifest(slug)
    if path is None or m is None:
        raise HTTPException(status_code=404, detail="challenger prompt not found")
    # 优先用显式配置：反代（nginx）把 Host 改写成不带端口时，request.base_url 会拼出
    # http://localhost 这种打不通的地址；ARENA_PUBLIC_BASE_URL 兜住这个场景。
    base = (settings.public_base_url or str(request.base_url)).rstrip("/")
    default_baseline = next(
        (b.id for b in m.backend.builtins if b.is_default),
        m.backend.builtins[0].id if m.backend.builtins else "",
    )
    ctx = {
        "base_url": base,
        "game_slug": slug,
        "game_name": m.name,
        "register_url": f"{base}/api/agent/register",
        "capabilities_url": f"{base}/api/agent/capabilities",
        "session_url": f"{base}/api/agent/session",
        "bots_url": f"{base}/api/agent/bots",
        "bots_batch_url": f"{base}/api/agent/bots/batch",
        "matches_url": f"{base}/api/agent/matches",
        "duel_url": f"{base}/api/agent/duel",
        # 多 bot 打多 bot：POST {teams:[[...],[...], ...]}，队数不写死（2 队以上都行），每队人数相同
        "duel_teams_url": f"{base}/api/agent/duel/teams",
        "players_min": m.backend.players.min,
        "players_max": m.backend.players.max,
        "teams": m.backend.teams.model_dump() if m.backend.teams else None,
        "ladder_url": f"{base}/api/agent/ladder?game_slug={slug}",
        "submit_url": f"{base}/api/agent/games/{slug}/submissions",
        "trial_url": f"{base}/api/agent/games/{slug}/trials",
        "leaderboard_url": f"{base}/api/agent/games/{slug}/leaderboard",
        "problem_url": f"{base}/api/eval/games/{slug}/problem",
        "protocol": m.backend.game_type,
        "guide_url": f"{base}/api/agent/docs/write-a-bot",
        "default_baseline": default_baseline,
        "difficulty_stars": m.backend.difficulty_stars,
        "time_limit_s": m.backend.time_limit_s,
        "budget_runs": m.backend.budget.runs,
        "budget_iterations": m.backend.budget.iterations,
        "budget_per_action": m.backend.budget.per_action,
    }
    text = path.read_text(encoding="utf-8")
    for k, v in ctx.items():
        text = text.replace("{{" + k + "}}", str(v))
    return {"slug": slug, "format": "markdown", "prompt": text}


@router.get("/games/{slug}/live-prompt")
def live_prompt(slug: str, request: Request) -> dict:
    """免鉴权下发 agent 在线对战接入提示词；未开放 agent_live 的游戏返回 404。"""
    path = registry.get_live_prompt_path(slug)
    m = registry.get_manifest(slug)
    if path is None or m is None:
        raise HTTPException(status_code=404, detail="live prompt not found（该游戏未开放 agent 在线对战）")
    base = (settings.public_base_url or str(request.base_url)).rstrip("/")
    default_baseline = next(
        (b.id for b in m.backend.builtins if b.is_default),
        m.backend.builtins[0].id if m.backend.builtins else "",
    )
    ctx = {
        "base_url": base,
        "game_slug": slug,
        "game_name": m.name,
        "register_url": f"{base}/api/agent/register",
        "capabilities_url": f"{base}/api/agent/capabilities",
        "live_create_url": f"{base}/api/agent/live/sessions",
        "live_turn_url": f"{base}/api/agent/live/sessions/{{session_id}}/turn",
        "live_action_url": f"{base}/api/agent/live/sessions/{{session_id}}/actions",
        "live_delete_url": f"{base}/api/agent/live/sessions/{{session_id}}",
        "rooms_url": f"{base}/api/live/rooms",
        "guide_url": f"{base}/api/agent/docs/write-a-bot",
        "default_baseline": default_baseline,
        "difficulty_stars": m.backend.difficulty_stars,
        "time_limit_s": m.backend.time_limit_s,
        "budget_runs": m.backend.budget.runs,
        "budget_iterations": m.backend.budget.iterations,
        "budget_per_action": m.backend.budget.per_action,
    }
    text = path.read_text(encoding="utf-8")
    for k, v in ctx.items():
        text = text.replace("{{" + k + "}}", str(v))
    return {"slug": slug, "format": "markdown", "prompt": text}


@router.post("/session", status_code=201)
def start_session(req: SessionRequest, owner: str = Depends(current_owner)) -> dict:
    try:
        return agent_budget.start_session(
            owner_id=owner, time_budget_s=req.time_budget_s,
            trial_budget=req.trial_budget,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/session")
def get_session(owner: str = Depends(current_owner)) -> dict:
    s = agent_budget.get_session(owner)
    return s or {"status": "open", "remaining_s": None, "trials_left": None}


@router.post("/bots", status_code=201)
def submit_bot(req: SubmitBotRequest, owner: str = Depends(current_owner)) -> dict:
    try:
        return agent_bot.submit_bot(
            game_slug=req.game_slug, name=req.name, source=req.source,
            language=req.language, entrypoint=req.entrypoint, owner_id=owner,
            parent_id=req.parent_id, new=req.new,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/bots/batch", status_code=201)
def submit_bots(req: SubmitBotsRequest, owner: str = Depends(current_owner)) -> dict:
    """一次提交多只 bot（同一游戏也行）：组队局要一人出 N 只，就一次传 N 只。

    换版本用 parent_id 指向已有那只（原地替换、战绩清零重新定级）。榜单口径不在这里，
    一个 agent 每个游戏在榜上只有一个代表条目。
    静态错误整批拒，一只不建；构建失败走 build_status=failed，逐只独立。
    """
    if not req.bots:
        raise HTTPException(status_code=400, detail="bots 不能为空")
    if len(req.bots) > 32:
        raise HTTPException(status_code=400, detail="一次最多提交 32 只")
    items = []
    for b in req.bots:
        d = b.model_dump()
        d["game_slug"] = b.game_slug or req.game_slug
        items.append(d)
    try:
        return agent_bot.submit_bots(items, owner_id=owner)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.get("/bots")
def list_bots(game_slug: str | None = None, owner: str = Depends(current_owner)) -> dict:
    return {"items": agent_bot.list_bots(owner_id=owner, game_slug=game_slug)}


@router.get("/bots/{bot_id}")
def get_bot(bot_id: str, owner: str = Depends(current_owner)) -> dict:
    bot = agent_bot.get_bot(bot_id, owner_id=owner)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    return bot


@router.delete("/bots/{bot_id}")
def retire_bot(bot_id: str, owner: str = Depends(current_owner)) -> dict:
    try:
        return agent_bot.retire_bot(bot_id, owner_id=owner)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.patch("/bots/{bot_id}")
def update_bot(bot_id: str, req: UpdateBotRequest, owner: str = Depends(current_owner)) -> dict:
    try:
        return agent_bot.update_bot(
            bot_id, owner_id=owner, name=req.name, is_primary=req.is_primary,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/matches", status_code=201)
def create_match(req: CreateMatchRequest, owner: str = Depends(current_owner)) -> dict:
    try:
        return _attach_budget(owner, agent_match.create_match(
            seats=[s.model_dump() for s in req.seats] if req.seats else None,
            seat_a=req.seat_a.model_dump() if req.seat_a else None,
            seat_b=req.seat_b.model_dump() if req.seat_b else None,
            game_slug=req.game_slug,
            seed=req.seed,
            affect_ladder=req.affect_ladder,
            owner_id=owner,
            fill=req.fill,
        ))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except LookupError as e:
        msg = str(e)
        code = 409 if ("未构建" in msg or "退役" in msg) else 404
        raise HTTPException(status_code=code, detail=msg)


@router.post("/duel", status_code=201)
def post_duel(req: DuelRequest, owner: str = Depends(current_owner)) -> dict:
    try:
        return _attach_budget(owner, agent_match.duel(
            bot_a=req.bot_a, bot_b=req.bot_b, rounds=req.rounds,
            game_slug=req.game_slug, seed=req.seed,
            affect_ladder=req.affect_ladder, owner_id=owner, fill=req.fill,
        ))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except LookupError as e:
        msg = str(e)
        code = 409 if ("未构建" in msg or "退役" in msg) else 404
        raise HTTPException(status_code=code, detail=msg)


@router.post("/duel/teams", status_code=201)
def post_duel_teams(req: DuelTeamsRequest, owner: str = Depends(current_owner)) -> dict:
    """多 bot 打多 bot：teams=[[...],[...], ...]，队数不写死；team_a/team_b 是旧写法。"""
    try:
        return _attach_budget(owner, agent_match.duel_teams(
            teams=req.teams, team_a=req.team_a, team_b=req.team_b, rounds=req.rounds,
            game_slug=req.game_slug, seed=req.seed,
            affect_ladder=req.affect_ladder, owner_id=owner, fill=req.fill,
        ))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except BudgetExhausted as e:
        raise HTTPException(status_code=409, detail=str(e))
    except LookupError as e:
        msg = str(e)
        code = 409 if ("未构建" in msg or "退役" in msg) else 404
        raise HTTPException(status_code=code, detail=msg)


@router.get("/matches")
def list_matches(status: str | None = None, owner: str = Depends(current_owner)) -> dict:
    return {"items": agent_match.list_matches(owner_id=owner, status=status)}


@router.get("/matches/{match_id}")
def get_match(match_id: str, owner: str = Depends(current_owner)) -> dict:
    m = agent_match.get_match(match_id, owner_id=owner)
    if m is None:
        raise HTTPException(status_code=404, detail="match not found")
    return m


@router.get("/matches/{match_id}/replay")
def get_match_replay(match_id: str, owner: str = Depends(current_owner)) -> dict:
    if agent_match.get_match(match_id, owner_id=owner) is None:
        raise HTTPException(status_code=404, detail="match not found")
    body = get_replay_content(match_id)
    if body is None:
        raise HTTPException(status_code=404, detail="replay not found")
    return body


@router.get("/ladder")
def agent_ladder(game_slug: str | None = None) -> dict:
    return {"entries": leaderboard()}

