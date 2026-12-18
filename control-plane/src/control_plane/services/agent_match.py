"""Agent 对局服务：bot vs 基线 / bot vs bot / 多 bot 组队对多 bot，同步跑完落记录与回放。

seat 规格：{type:"baseline", id:"tier1_rule"} 或 {type:"bot", id:"b_..."}；
组队局再加 team 标签：{type:"bot", id:"b_...", team:0}。整桌都填 team 才是组队局，
全不填就是自由混战（老行为）。
"""
from __future__ import annotations

import json
import os
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from arena_runner import InProcessBotClient, Seat, resolve_teams, run_match, write_replay

from sqlalchemy import select

from ..plugins import registry
from ..plugins.kernel_loader import load_game, load_builtin_handler
from ..models.agent_match import AgentMatch
from ..models.db import SessionLocal
from .agent_bot import get_bot, get_handler
from .catalog import get_game
from . import agent_budget
from .ladder import apply_ranking, apply_result, placement_state
from .anticheat import scan_records
from .replay_store import record_replay
from .timefmt import iso_local

MATCH_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches"))


def _resolve_builtin(sid: str, game_slug: str | None):
    """按 game_slug 从 manifest builtins 按 id 反射 handler；找不到/无 handler 返回 None。"""
    m = registry.get_manifest(game_slug) if game_slug else None
    if m is None:
        return None
    for b in m.backend.builtins:
        if b.id == sid and b.handler:
            return load_builtin_handler(b.handler, game_slug)
    return None


def _resolve_seat(spec: dict, owner: str, game_slug: str | None = None,
                  team: str | None = None) -> Seat:
    stype, sid = spec.get("type"), spec.get("id")
    if stype == "baseline":
        handler = _resolve_builtin(sid, game_slug)
        if handler is None:
            raise ValueError(f"未知基线档位: {sid}（游戏 {game_slug or '默认'}）")
        return Seat(InProcessBotClient(handler), name=sid, kind="baseline", team=team)
    if stype == "bot":
        bot = get_bot(sid, owner)
        if bot is None:
            raise LookupError(f"bot 不存在: {sid}")
        if bot.get("lifecycle_status") == "retired":
            raise LookupError(f"bot 已退役: {sid}")
        if bot["build_status"] != "built":
            raise LookupError(f"bot 未构建完成: {sid}")
        handler = get_handler(sid)
        return Seat(InProcessBotClient(handler), name=sid, kind="user", team=team)
    raise ValueError(f"非法对手类型: {stype}")


def _required_players(game_slug: str) -> tuple[int, int]:
    """manifest 声明的座位范围；拿不到就给 (2, 2)，别把老游戏放坏。"""
    m = registry.get_manifest(game_slug)
    if m is None:
        return 2, 2
    return m.backend.players.min, m.backend.players.max


def _check_seats(n: int, game_slug: str) -> None:
    pmin, pmax = _required_players(game_slug)
    if not pmin <= n <= pmax:
        hint = ""
        if pmin == pmax:
            hint = f"；这是一桌 {pmin} 人局，用 seats=[...] 把整桌传全（seat_a/seat_b 只够两人）"
        raise ValueError(f"{game_slug} 需要 {pmin}..{pmax} 座，收到 {n} 座{hint}")


def _check_teams(specs: list[dict], game_slug: str) -> list[str] | None:
    """校验并归一化队伍编成。没填 team 返回 None（自由混战）。

    清单声明了 teams 的，队数/每队人数必须完全对上；
    没声明的也允许临时组队（人数别超座位上限就行），给后续游戏留口子。
    """
    teams = resolve_teams([s.get("team") for s in specs])
    m = registry.get_manifest(game_slug)
    decl = m.backend.teams if m is not None else None
    if teams is None:
        if decl is not None:
            raise ValueError(
                f"{game_slug} 是 {decl.count} 队 × {decl.size} 人的组队局："
                f"seats 里每座都要带 team（如 team:0 / team:1）"
            )
        return None
    if decl is not None:
        counts = Counter(teams)
        if len(counts) != decl.count:
            raise ValueError(
                f"{game_slug} 是 {decl.count} 队局，收到 {len(counts)} 队（team 标签：{sorted(counts)}）"
            )
        bad = {t: n for t, n in counts.items() if n != decl.size}
        if bad:
            raise ValueError(f"{game_slug} 每队 {decl.size} 人，实际 {bad}")
    return teams


def _fan_out(specs: list[dict]) -> tuple[list[dict], str | None]:
    """归一化座位列表：优先 seats，退回 seat_a/seat_b。"""
    if specs:
        return [dict(s) for s in specs], None
    return [], "要么给 seats 数组，要么给 seat_a + seat_b"


def _play_one(specs: list[dict], seed: int, game_slug: str,
              owner: str, affect_ladder: bool) -> dict:
    """跑一局并落库。2 座返回 a/b/draw，3 座以上返回 winner_seat；
    组队局额外返回 teams / team_scores / winner_team。"""
    game_slug = game_slug or registry.default_game_slug()
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    _check_seats(len(specs), game_slug)
    teams = _check_teams(specs, game_slug)

    seats = [
        _resolve_seat(s, owner, game_slug, team=teams[i] if teams else None)
        for i, s in enumerate(specs)
    ]
    game, cfg = load_game(game_slug)
    result = run_match(game, seed, cfg, seats, deadline_ms=50, game_slug=game_slug)

    os.makedirs(MATCH_DIR, exist_ok=True)
    match_id = uuid.uuid4().hex[:12]
    replay_key = f"matches/{match_id}.json"
    write_replay(result.replay, os.path.join(MATCH_DIR, f"{match_id}.json"))
    record_replay(match_id, seed, result.replay, replay_key, game_slug=game_slug)
    scan_records(match_id, result.replay["turns"])

    scores = [float(s) for s in result.result["scores"]]
    names = [s.name for s in seats]
    winner = None
    winner_seat = None
    winner_team = result.winner_team
    rating = None
    coop = bool(cfg.get("coop"))

    if coop:
        # 合作局：全队同胜负（outcomes 一致），没有「谁赢了」，也不互算 ELO
        if result.result.get("outcome") == "draw":
            winner = "draw"
    elif len(scores) == 2:
        s0, s1 = scores
        score_a = 1.0 if s0 > s1 else (0.5 if s0 == s1 else 0.0)
        winner = "a" if s0 > s1 else ("b" if s1 > s0 else "draw")
        if affect_ladder:
            rating = apply_result(names[0], names[1], score_a, game_slug=game_slug)
        winner_seat = 0 if winner == "a" else (1 if winner == "b" else None)
    else:
        winner_seat = result.winner_seats[0] if result.winner_seats else None
        if affect_ladder:
            # 多人/组队局按名次两两算：同队之间不计分
            rating = apply_ranking(names, scores, game_slug, teams=teams)

    with SessionLocal() as session:
        row = AgentMatch(
            match_id=match_id,
            owner_id=owner,
            game_slug=game_slug,
            seat_a=json.dumps(specs[0]),
            seat_b=json.dumps(specs[1]) if len(specs) > 1 else "{}",
            seats=json.dumps(specs),
            teams=json.dumps(teams or []),
            team_scores=json.dumps(result.team_scores or {}),
            winner_team=winner_team,
            status="finished",
            seed=seed,
            scores=json.dumps(scores),
            outcomes=json.dumps(result.outcomes),
            turns=len(result.replay["turns"]),
            rating=json.dumps(rating) if rating else None,
            finished_at=datetime.now(timezone.utc),
        )
        session.add(row)
        session.commit()

    return {
        "match_id": match_id,
        "game_slug": game_slug,
        "status": "finished",
        "seed": seed,
        "seat_a": specs[0],
        "seat_b": specs[1] if len(specs) > 1 else {},
        "scores": scores,
        "outcomes": result.outcomes,
        "turns": len(result.replay["turns"]),
        "winner": winner,
        "winner_seat": winner_seat,
        "winner_seats": result.winner_seats,
        "seats": specs,
        "teams": teams or [],
        "team_scores": result.team_scores or {},
        "winner_team": winner_team,
        "coop": coop,
        "outcome": result.result.get("outcome"),
        "rating": rating,
    }


def _default_fill(game_slug: str) -> str | None:
    """补座默认用该游戏 first/is_default 内置基线；取不到返回 None。"""
    m = registry.get_manifest(game_slug)
    bins = (m.backend.builtins or []) if m else []
    pick = next((b for b in bins if getattr(b, "is_default", False)), bins[0] if bins else None)
    return pick.id if pick else None


def _team_decl(game_slug: str):
    """manifest 里的队伍声明（count/size）；不是组队局返回 None。"""
    m = registry.get_manifest(game_slug)
    return m.backend.teams if m is not None else None


def _fill_specs(specs: list[dict], game_slug: str, fill: str | None = None) -> list[dict]:
    """把座位补到 manifest 的最小人数：不够就用 fill（默认该游戏第一个内置基线）。

    通用约定：补进来的座位先不带 team，由 _line_up_teams 按队人数均衡编队，
    所以两人局、三人局、N 队局用的是同一条补座路径，下一个游戏不用再改这里。
    """
    pmin, _pmax = _required_players(game_slug)
    out = [dict(s) for s in specs]
    if len(out) >= pmin:
        return out
    filler = fill or _default_fill(game_slug)
    if filler is None:
        raise ValueError(f"{game_slug} 是 {pmin} 人局，缺的座位请用 fill 指定内置基线")
    while len(out) < pmin:
        out.append({"type": "baseline", "id": filler})
    return out


def _line_up_teams(specs: list[dict], game_slug: str) -> list[dict]:
    """给没标 team 的座位补标签，塞进当前人数最少的队。

    只在组队局用。典型场景是 fill 补进来的基线座：让它们左右轮流进队，
    而不是全堆给某一队。已显式标了 team 的座位一个字都不动。
    """
    decl = _team_decl(game_slug)
    out = [dict(s) for s in specs]
    if decl is None:
        return out
    labels: list = []
    for s in out:
        t = s.get("team")
        if t is not None and t not in labels:
            labels.append(t)
    while len(labels) < decl.count:
        cand = len(labels)
        while cand in labels:
            cand += 1
        labels.append(cand)
    counts = Counter(str(s.get("team")) for s in out if s.get("team") is not None)
    for s in out:
        if s.get("team") is not None:
            continue
        pick = min(labels, key=lambda t: (counts.get(str(t), 0), labels.index(t)))
        s["team"] = pick
        counts[str(pick)] = counts.get(str(pick), 0) + 1
    return out


def duel(bot_a: str, bot_b: str, rounds: int = 2, game_slug: str = "",
         seed: int | None = None, affect_ladder: bool = False,
         owner_id: str = "local", fill: str | None = None) -> dict:
    """两 built bot 互打 N 局，每局轮转座位（先手公平），聚合到 bot_a 视角 w/d/l。

    三人局（斗地主）里第三个座位由 fill 指定，默认该游戏第一个内置基线。
    """
    game_slug = game_slug or registry.default_game_slug()
    if rounds < 1 or rounds > 20:
        raise ValueError("rounds 需在 1..20")
    agent_budget.check_time(owner_id)
    base = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF

    core = _fill_specs(
        [{"type": "bot", "id": bot_a}, {"type": "bot", "id": bot_b}], game_slug, fill
    )
    n = len(core)
    if affect_ladder:
        # 定级期只能打基线；bot-vs-bot 的正式分等出定级再说
        _assert_placement(core, game_slug, owner_id)

    games = []
    w = d = l = 0
    for i in range(rounds):
        shift = i % n            # 轮转座位，谁先手都不吃亏
        specs = core[shift:] + core[:shift]
        a_pos = shift            # bot_a 转到了第几座
        r = _play_one(specs, base + i, game_slug, owner_id, affect_ladder)
        if n == 2:
            # 2 座沿用 a/b 归一：shift=1 时 seat_a 实为 bot_b
            norm = {"a": "b", "b": "a", "draw": "draw"}[r["winner"]] if shift else r["winner"]
        else:
            others = [j for j in range(n) if j != a_pos]
            if a_pos == r["winner_seat"]:
                norm = "a"
            elif r["scores"][a_pos] == max(r["scores"][j] for j in others):
                norm = "draw" if r["scores"][a_pos] == r["scores"][r["winner_seat"]] else "b"
            else:
                norm = "b"
        if norm == "a":
            w += 1
        elif norm == "draw":
            d += 1
        else:
            l += 1
        if n == 2:
            first = "bot_b" if shift else "bot_a"
        else:
            first = f"seat{a_pos}"
        games.append({
            "match_id": r["match_id"],
            "seed": r["seed"],
            "first": first,
            "bot_a_seat": a_pos,
            "winner": norm,
            "winner_seat": r["winner_seat"],
            "scores": r["scores"],
            "seats": r["seats"],
        })

    return {
        "bot_a": bot_a,
        "bot_b": bot_b,
        "game_slug": game_slug,
        "rounds": rounds,
        "wins": w,
        "draws": d,
        "losses": l,
        "fill": [s.get("id") for s in core[2:]],
        "games": games,
    }


def duel_teams(team_a: list[str] | None = None, team_b: list[str] | None = None,
               rounds: int = 2, game_slug: str = "", seed: int | None = None,
               affect_ladder: bool = False, owner_id: str = "local",
               fill: str | None = None, *, teams: list[list[str]] | None = None) -> dict:
    """多 bot 打多 bot，队数不写死：teams=[[队0...],[队1...], ...]，2 队以上都行。

    每队人数必须一样；manifest 声明了 teams 的，队数要对上声明，每队人数不能超声明人数，
    **少了用 fill（默认该游戏基线）按队补齐**——所以「我自己两只 bot 各带一队」在 2v2 里
    直接成立（teams=[[a],[b]] 两座，各补一个基线队友）。
    没声明的游戏允许临时组队，总人数别超座位上限。座位每局轮转，先后手公平。
    队伍标签就是下标（"0"/"1"/...），内核从 config["teams"] 拿敌我关系。
    team_a/team_b 是旧两队的兼容写法，等价于 teams=[team_a, team_b]。
    """
    if teams is None:
        if not team_a or not team_b:
            raise ValueError("要么给 teams（二维数组），要么给 team_a + team_b")
        teams = [team_a, team_b]
    game_slug = game_slug or registry.default_game_slug()
    if rounds < 1 or rounds > 20:
        raise ValueError("rounds 需在 1..20")
    if len(teams) < 2:
        raise ValueError(f"至少两队，收到 {len(teams)} 队")
    if any(not t for t in teams):
        raise ValueError("每队都不能空:" + str([len(t or []) for t in teams]))
    sizes = {len(t) for t in teams}
    if len(sizes) != 1:
        raise ValueError(f"每队人数要一样，收到 {[len(t) for t in teams]}")
    per = sizes.pop()
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")
    pmin, pmax = _required_players(game_slug)
    decl = _team_decl(game_slug)
    if decl is not None and decl.count != len(teams):
        raise ValueError(f"{game_slug} 是 {decl.count} 队局，收到 {len(teams)} 队")
    if decl is not None and per > decl.size:
        raise ValueError(f"{game_slug} 每队最多 {decl.size} 人，收到 {per}")
    total = len(teams) * per
    if total > pmax:
        raise ValueError(f"{game_slug} 最多 {pmax} 座，{len(teams)} 队共 {total} 人超了")
    flat = [b for t in teams for b in t]
    if len(set(flat)) != len(flat):
        dup = sorted({b for b in flat if flat.count(b) > 1})
        raise ValueError(f"同一只 bot 不能在多队/多座重复出现: {dup}")

    agent_budget.check_time(owner_id)
    core = [{"type": "bot", "id": b, "team": i}
            for i, roster in enumerate(teams) for b in roster]
    if decl is not None and per < decl.size:
        # 组队局人不够：按队各补基线队友，保证每队人数等于声明
        filler = fill or _default_fill(game_slug)
        if filler is None:
            raise ValueError(
                f"{game_slug} 每队 {decl.size} 人，现在每队 {per} 人；"
                f"缺的座位请用 fill 指定内置基线，或把每队补齐到 {decl.size} 人"
            )
        padded = []
        for i, roster in enumerate(teams):
            padded += [{"type": "bot", "id": b, "team": i} for b in roster]
            padded += [{"type": "baseline", "id": filler, "team": i}
                       for _ in range(decl.size - per)]
        core = padded
    else:
        core = _fill_specs(core, game_slug, fill)
        core = _line_up_teams(core, game_slug)
    if affect_ladder:
        _assert_placement(core, game_slug, owner_id)

    labels = [str(i) for i in range(len(teams))]
    base = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    n = len(core)
    games = []
    tally = {t: {"wins": 0, "draws": 0, "losses": 0, "score": 0.0} for t in labels}
    for i in range(rounds):
        shift = i % n
        specs = core[shift:] + core[:shift]
        r = _play_one(specs, base + i, game_slug, owner_id, affect_ladder)
        ts = {str(k): float(v) for k, v in (r["team_scores"] or {}).items()}
        # 胜负认内核判的 winner_team（内核可显式判胜，与队分合计不一定等价）；
        # 内核没给胜队（真平/多队并列）才退回队分比高低
        declared = str(r["winner_team"]) if r.get("winner_team") is not None else None
        if declared in labels:
            tops, tie = [declared], False
        else:
            best = max((ts.get(t, 0.0) for t in labels), default=0.0)
            tops = [t for t in labels if ts.get(t, 0.0) == best]
            tie = len(tops) > 1
        for t in labels:
            tally[t]["score"] += ts.get(t, 0.0)
            if tie:
                tally[t]["draws"] += 1
            elif t in tops:
                tally[t]["wins"] += 1
            else:
                tally[t]["losses"] += 1
        row = {
            "match_id": r["match_id"],
            "seed": r["seed"],
            "scores": r["scores"],
            "team_scores": ts,
            "teams": r["teams"],
            "seats": r["seats"],
            "winner_team": r["winner_team"],
            "winner": None,
        }
        if len(labels) == 2:
            row["winner"] = ("a" if declared == "0" else "b" if declared == "1" else "draw")
        games.append(row)

    standings = [
        {"team": i, "label": t, "bots": list(teams[i]), "score": tally[t]["score"], **
         {k: tally[t][k] for k in ("wins", "draws", "losses")}}
        for i, t in enumerate(labels)
    ]
    standings.sort(key=lambda s: (-s["wins"], -s["score"]))

    out = {
        "game_slug": game_slug,
        "rounds": rounds,
        "teams": teams,
        "standings": standings,
        # duel_teams 的 roster 只能是 built bot，所以出现 baseline 就是平台补的
        "fill": [s.get("id") for s in core if s.get("type") == "baseline"],
        "games": games,
    }
    if len(labels) == 2:
        # 两队是老接口的默认场景，w/d/l 与 team_a/team_b 保持原样
        out.update({
            "team_a": teams[0],
            "team_b": teams[1],
            "wins": tally["0"]["wins"],
            "draws": tally["0"]["draws"],
            "losses": tally["0"]["losses"],
        })
    return out


def _assert_placement(specs: list[dict], game_slug: str, owner: str) -> None:
    """定级赛护栏：还没打满 PLACEMENT_ROUNDS 的 bot，正式局只能打内置基线。

    没这条，新 bot 上来就点名第一名：赢了白捡十几分，榜单没有任何梯度；
    有了这条，前 3 局只能跟基线打，初分才代表它自己的水平。
    """
    for s in specs:
        if s.get("type") != "bot":
            continue
        st = placement_state(game_slug, s.get("id", ""))
        if not st["provisional"]:
            continue
        rivals = [o for o in specs if o is not s and o.get("type") != "baseline"]
        if rivals:
            raise ValueError(
                f"{s.get('id')} 还在定级赛（{st['played']}/{st['required']} 局）："
                f"定级期正式局只能打内置基线，还剩 {st['remaining']} 局"
                f"（晋级试玩/在线对局都算）。想看自己跟别人差多少，用 affect_ladder=false 打。"
            )


def create_match(seats: list[dict] | None = None, game_slug: str = "",
                 seat_a: dict | None = None, seat_b: dict | None = None,
                 seed: int | None = None, affect_ladder: bool = False,
                 owner_id: str = "local", fill: str | None = None) -> dict:
    """按座位清单开一局。seats 是唯一多人入口，座位数/team 标签由游戏声明决定。

    fill 给内置基线 id：座位数不够 manifest 下限时用它补齐；组队局补进来的座位
    按队人数均衡自动编队，所以「我的两只 bot + 两个基线」在 2v2 里也能一局跑完。
    """
    game_slug = game_slug or registry.default_game_slug()
    if get_game(game_slug) is None:
        raise ValueError(f"未知游戏: {game_slug}")

    specs = [dict(s) for s in seats] if seats else []
    if not specs:
        if not seat_a or not seat_b:
            raise ValueError("要么给 seats 数组，要么给 seat_a + seat_b")
        specs = [seat_a, seat_b]
    given = len(specs)
    specs = _fill_specs(specs, game_slug, fill)
    if len(specs) > given and _team_decl(game_slug) is not None:
        specs = _line_up_teams(specs, game_slug)
    _check_seats(len(specs), game_slug)
    if affect_ladder:
        _assert_placement(specs, game_slug, owner_id)

    agent_budget.check_time(owner_id)
    # 对内置基线的试玩占配额；bot-vs-bot 不占
    if any(s.get("type") == "baseline" for s in specs):
        agent_budget.consume_trial(owner_id)

    seed = seed if seed is not None else uuid.uuid4().int & 0x7FFFFFFF
    return _play_one(specs, seed, game_slug, owner_id, affect_ladder)


def get_match(match_id: str, owner_id: str = "local") -> dict | None:
    with SessionLocal() as session:
        row = session.execute(
            select(AgentMatch).where(
                AgentMatch.match_id == match_id, AgentMatch.owner_id == owner_id
            )
        ).scalar_one_or_none()
        return _dump(row) if row else None


def list_matches(owner_id: str = "local", status: str | None = None) -> list[dict]:
    with SessionLocal() as session:
        stmt = select(AgentMatch).where(AgentMatch.owner_id == owner_id)\
            .order_by(AgentMatch.created_at.desc())
        if status:
            stmt = stmt.where(AgentMatch.status == status)
        rows = session.execute(stmt).scalars().all()
        return [_dump(r) for r in rows]


def _dump(row: AgentMatch) -> dict:
    seat_a = json.loads(row.seat_a)
    seat_b = json.loads(row.seat_b) if row.seat_b else {}
    stored = json.loads(row.seats) if getattr(row, "seats", None) else []
    return {
        "match_id": row.match_id,
        "game_slug": row.game_slug,
        "status": row.status,
        "seed": row.seed,
        "seat_a": seat_a,
        "seat_b": seat_b,
        "seats": stored or ([seat_a, seat_b] if seat_b else [seat_a]),
        "teams": json.loads(row.teams) if getattr(row, "teams", None) else [],
        "team_scores": json.loads(row.team_scores) if getattr(row, "team_scores", None) else {},
        "winner_team": row.winner_team,
        "scores": json.loads(row.scores),
        "outcomes": json.loads(row.outcomes),
        "turns": row.turns,
        "rating": json.loads(row.rating) if row.rating else None,
        "error": row.error,
        "created_at": iso_local(row.created_at),
        "finished_at": iso_local(row.finished_at),
    }
