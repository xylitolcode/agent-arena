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
        elif result["outcome"] == "draw":
            outcomes[seat] = "draw"
        else:
            outcomes[seat] = "win" if (seat == 0) == (result["outcome"] == "win") else "loss"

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
