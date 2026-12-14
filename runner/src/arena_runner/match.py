"""本地 Match Runner：装载引擎与 N 个 Bot，按 tick 循环，落盘自包含 replay。

M2 进程内跑通；M3 换容器 HTTP 后编排逻辑不变。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .bot_client import BotClient, is_legal


@dataclass
class Seat:
    client: BotClient
    name: str
    kind: str = "user"  # user | baseline


@dataclass
class MatchResult:
    replay: dict
    result: dict
    outcomes: list[str] = field(default_factory=list)


def _rank_outcomes(result: dict, n: int) -> list[str]:
    """把结算翻成每个座位的胜负。

    两座游戏沿用 outcome（0 号视角，其余对称翻转）；
    三座以上 outcome 描述不了名次（斗地主两个农民都输），按 winner/分数判。
    """
    scores = list(result.get("scores") or [0] * n)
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


def run_match(game, seed: int, config: dict, seats: list[Seat], deadline_ms: int = 50) -> MatchResult:
    n = len(seats)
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
            obs_frames.append({"seat": seat, "visible": obs.get("visible", {})})

        turns.append({
            "t": state.tick,
            "obs": obs_frames,
            "actions": records,
            "events": [],
            "hash": game.hash(state),
        })
        state = game.step(state, actions)

    result = game.result(state)
    scores = result["scores"]    # 汇总每个 seat 最后一条动作记录的状态，映射成终局 outcome
    rank = _rank_outcomes(result, n)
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

    replay = {
        "format": "arena-replay",
        "version": 1,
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
    # 终局帧：turns 里每条记的是「动作前」的观测，最后一手走完后的局面没人存，
    # 前端回放就会停在倒数第二帧。补一帧终局观测。
    replay["final"] = {
        "t": state.tick,
        "obs": [
            {"seat": i, "visible": game.observe(state, i).get("visible", {})}
            for i in range(n)
        ],
    }
    return MatchResult(replay=replay, result=result, outcomes=outcomes)


def write_replay(replay: dict, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(replay, f, ensure_ascii=False, indent=2)
