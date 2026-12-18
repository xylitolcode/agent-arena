"""本地 Match Runner：装载引擎与 N 个 Bot，按 tick 循环，落盘自包含 replay。

M2 进程内跑通；M3 换容器 HTTP 后编排逻辑不变。

座位除了「谁坐哪」还带一个可选 `team` 标签：
- 全空 = 自由混战，每座自成一组，名次按座位算（老行为）；
- 全填 = 组队局，名次先聚到队再落回座位（2v2、3v3 都走这条）。
团队标签统一按 str 归一，写进 config["teams"]，内核开局就能拿到，
不用改 init 的签名。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .bot_client import BotClient, is_legal


@dataclass
class Seat:
    client: BotClient
    name: str
    kind: str = "user"  # user | baseline | human
    team: int | str | None = None


@dataclass
class MatchResult:
    replay: dict
    result: dict
    outcomes: list[str] = field(default_factory=list)
    teams: list[str] | None = None
    team_scores: dict[str, float] | None = None
    winner_team: str | None = None
    winner_seats: list[int] = field(default_factory=list)


def _spectator_view(game, state) -> dict | None:
    """可选内核钩子 spectate(state)：返回观众全局 visible；未实现返回 None。"""
    fn = getattr(game, "spectate", None)
    if not callable(fn):
        return None
    obs = fn(state) or {}
    return obs.get("visible") or {}


def resolve_teams(raw: list) -> list[str] | None:
    """座位上的 team 标签归一化成 str 列表；全空返回 None（自由混战）。

    半填半空直接拒——一部分算队、一部分算散人，名次没法统一口径。
    """
    if all(t is None for t in raw):
        return None
    if any(t is None for t in raw):
        raise ValueError("座位 team 要么整桌都填，要么都别填：半队半散排不出名次")
    teams = [str(t) for t in raw]
    if len(set(teams)) < 2:
        raise ValueError("team 至少要两队：只有一队等于没有对手")
    return teams


def team_order(teams: list[str]) -> list[str]:
    order: list[str] = []
    for t in teams:
        if t not in order:
            order.append(t)
    return order


def team_scores(scores: list[float], teams: list[str]) -> dict[str, float]:
    """把每座得分按队求和；键序按队伍首次出现顺序，方便前端稳定取色。"""
    totals = {t: 0.0 for t in team_order(teams)}
    for score, team in zip(scores, teams):
        totals[team] += float(score)
    return totals


def winner_team_of(result: dict, scores: list[float], teams: list[str]) -> str | None:
    """胜队：内核可显式给 winner_team（最后一队/唯一存活的队）；
    不给就按队总比分取最高，平手算无胜者。
    """
    declared = result.get("winner_team")
    if declared is not None and str(declared) in set(teams):
        return str(declared)
    totals = team_scores(scores, teams)
    best = max(totals.values()) if totals else 0
    tops = [t for t, v in totals.items() if v == best]
    return tops[0] if len(tops) == 1 else None


def rank_outcomes(result: dict, n: int, teams: list[str] | None = None,
                  coop: bool = False) -> list[str]:
    """把结算翻成每个座位的胜负。

    合作局（coop）全体同胜负：内核 result.outcome 是全队视角（win/loss/draw），
    n 个座位拿到同一个结果，不翻转、不排名。
    组队局先算队名次再落回座位（同队同胜负）；
    两座游戏沿用 outcome（0 号视角，其余对称翻转）；
    三座以上 outcome 描述不了名次（斗地主两个农民都输），按 winner/分数判。
    """
    scores = list(result.get("scores") or [0] * n)
    if coop:
        outcome = result.get("outcome")
        shared = outcome if outcome in ("win", "loss", "draw") else "draw"
        return [shared] * n
    if teams is not None:
        if len(teams) != n:
            raise ValueError(f"teams 长度 {len(teams)} 与座位数 {n} 不一致")
        win_team = winner_team_of(result, scores, teams)
        if win_team is None:
            return ["draw"] * n
        return ["win" if t == win_team else "loss" for t in teams]

    outcome = result.get("outcome")
    if n <= 2:
        if outcome == "draw":
            return ["draw"] * n
        return ["win" if (seat == 0) == (outcome == "win") else "loss" for seat in range(n)]
    winner = result.get("winner")
    if winner is None:
        best = max(scores) if scores else 0
        tops = [i for i, s in enumerate(scores) if s == best]
        winner = tops[0] if len(tops) == 1 else -1
    if winner < 0:
        return ["draw"] * n
    return ["win" if seat == winner else "loss" for seat in range(n)]


def run_match(game, seed: int, config: dict, seats: list[Seat], deadline_ms: int = 50,
              game_slug: str = "") -> MatchResult:
    n = len(seats)
    coop = bool(config.get("coop"))
    teams = resolve_teams([s.team for s in seats])
    if coop and teams is not None:
        raise ValueError("合作局（coop）不带队伍编成：所有座位天然同一阵营")
    config = dict(config)
    if teams is not None:
        # 队伍编成是对局输入的一部分：给内核算合作/敌我，也进回放保证可复现
        config["teams"] = teams

    state = game.init(seed, config, n)
    for i, s in enumerate(seats):
        s.client.reset(seed, i)

    turns: list[dict] = []
    outcomes: list[str] = ["playing"] * n

    while not game.is_terminal(state):
        obs_frames = []
        actions = []
        records = []
        for seat, s in enumerate(seats):
            obs = game.observe(state, seat)
            obs["deadline_ms"] = deadline_ms
            reply = s.client.act(obs, deadline_ms)
            status = reply.status
            action = reply.action
            if status == "ok" and not is_legal(action, obs["legal_actions"]):
                status, action = "illegal", None
            if action is None:
                action = {"action": "STAY"}  # 兜底，不阻塞对局
            actions.append(action)
            records.append({"seat": seat, "status": status, "action": action})
            frame_obs = {"seat": seat, "visible": obs.get("visible", {})}
            # private 一并入回放：牌类游戏复盘要看底牌（实时帧里照旧按座位分发）
            if obs.get("you") is not None:
                frame_obs["private"] = obs["you"]
            obs_frames.append(frame_obs)

        turn_entry = {
            "t": state.tick,
            "obs": obs_frames,
            "actions": records,
            "events": [],
            "hash": game.hash(state),
        }
        spec = _spectator_view(game, state)
        if spec is not None:
            turn_entry["spectator"] = {"visible": spec}
        turns.append(turn_entry)
        state = game.step(state, actions)

    result = game.result(state)
    scores = result["scores"]    # 汇总每个 seat 最后一条动作记录的状态，映射成终局 outcome
    rank = rank_outcomes(result, n, teams, coop=coop)
    last_status: dict[int, str] = {}
    for t in turns:
        for r in t["actions"]:
            last_status[r["seat"]] = r["status"]
    for seat in range(n):
        st = last_status.get(seat, "ok")
        if st == "timeout":
            outcomes[seat] = "timeout"
        elif st == "crash":
            outcomes[seat] = "crash"
        elif st == "illegal":
            outcomes[seat] = "disqualified"
        else:
            outcomes[seat] = rank[seat]

    totals = team_scores([float(s) for s in scores], teams) if teams is not None else None
    win_team = winner_team_of(result, [float(s) for s in scores], teams) if teams is not None else None
    winner_seats = [i for i, o in enumerate(outcomes) if o == "win"]

    replay = {
        "format": "arena-replay",
        "version": 1,
        "game_slug": game_slug,
        "gameVersion": config.get("game_version", "1.0.0"),
        "seed": seed,
        "config": {k: v for k, v in config.items() if k != "game_version"},
        "bots": [{"seat": i, "name": s.name, "kind": s.kind} for i, s in enumerate(seats)],
        "turns": turns,
        "results": {
            "scores": scores,
            "stop": {"rule": "full_time", "turn": state.tick},
        },
    }
    if teams is not None:
        replay["teams"] = teams
        replay["bots"] = [
            {**b, "team": teams[b["seat"]]} for b in replay["bots"]
        ]
        replay["results"]["team_scores"] = totals
        replay["results"]["winner_team"] = win_team
    if coop:
        replay["results"]["coop"] = True
        replay["results"]["outcome"] = result.get("outcome")
    # 终局帧：turns 里每条记的是「动作前」的观测，最后一手走完后的局面没人存，
    # 前端回放就会停在倒数第二帧。补一帧终局观测。
    replay["final"] = {
        "t": state.tick,
        "obs": [
            {
                "seat": i,
                "visible": game.observe(state, i).get("visible", {}),
                **({"private": game.observe(state, i)["you"]}
                   if game.observe(state, i).get("you") is not None else {}),
            }
            for i in range(n)
        ],
    }
    spec_final = _spectator_view(game, state)
    if spec_final is not None:
        replay["final"]["spectator"] = {"visible": spec_final}
    return MatchResult(
        replay=replay,
        result=result,
        outcomes=outcomes,
        teams=teams,
        team_scores=totals,
        winner_team=win_team,
        winner_seats=winner_seats,
    )


def write_replay(replay: dict, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(replay, f, ensure_ascii=False, indent=2)
