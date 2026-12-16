"""自检专用四座组队小内核：每 tick 合法动作即得 1 分，先到 max_ticks 按队总分定胜负。

只为平台通用契约自检（批量 bot / 组队对局 / 多 agent 房间 / 队内聊天 / 插槽关闸）提供
一个稳定、快速、可复现的四座组队夹具，不注册进正式 games/ 目录。
"""
from __future__ import annotations

from types import SimpleNamespace

ACTIONS = ("ADVANCE", "ATTACK", "STAY")


class MiniKernel:
    """GameKernel 六方法实现；纯标准库、无随机。"""

    def init(self, seed: int, config: dict, seats: int) -> SimpleNamespace:
        if seats != 4:
            raise ValueError(f"mini-team 固定 4 座，收到 {seats}")
        raw = config.get("teams")
        teams = [str(t) for t in raw] if raw else ["0", "0", "1", "1"]
        if len(teams) != seats:
            raise ValueError(f"teams 长度 {len(teams)} 与座位数 {seats} 不一致")
        max_ticks = int(config.get("max_ticks") or 6)
        return SimpleNamespace(tick=0, max_ticks=max_ticks, teams=teams, scores=[0] * seats)

    def observe(self, state: SimpleNamespace, seat: int) -> dict:
        return {
            "tick": state.tick,
            "you": {"seat": seat, "team": state.teams[seat]},
            "visible": {"scores": list(state.scores), "teams": list(state.teams)},
            "legal_actions": list(ACTIONS),
        }

    def step(self, state: SimpleNamespace, actions: list) -> SimpleNamespace:
        for i, act in enumerate(actions):
            code = act.get("action") if isinstance(act, dict) else act
            if code in ACTIONS:
                state.scores[i] += 1
        state.tick += 1
        return state

    def result(self, state: SimpleNamespace) -> dict:
        totals: dict[str, int] = {}
        for score, team in zip(state.scores, state.teams):
            totals[team] = totals.get(team, 0) + score
        best = max(totals.values()) if totals else 0
        tops = [t for t, v in totals.items() if v == best]
        winner = tops[0] if len(tops) == 1 else None
        seat0_team = state.teams[0]
        outcome = "draw" if winner is None else ("win" if winner == seat0_team else "loss")
        return {
            "scores": list(state.scores),
            "outcome": outcome,
            "winner_team": winner,
            "winner": None,
            "detail": {"tick": state.tick},
        }

    def is_terminal(self, state: SimpleNamespace) -> bool:
        return state.tick >= state.max_ticks

    def hash(self, state: SimpleNamespace) -> str:
        return repr((state.tick, tuple(state.scores), tuple(state.teams)))