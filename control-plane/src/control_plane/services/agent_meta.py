"""Agent 通道自描述元数据：下发游戏、动作空间、Observation/Action schema。

P1 单游戏 grid-forage；多游戏时由 catalog 遍历补充。
"""
from __future__ import annotations

from arena_engine import ACTIONS

from .catalog import list_games
from . import eval_service
from ..plugins import registry

# Observation / Action 的 JSON Schema（与引擎 observe 输出对齐）
OBSERVATION_SCHEMA = {
    "type": "object",
    "properties": {
        "tick": {"type": "integer"},
        "you": {
            "type": "object",
            "properties": {
                "seat": {"type": "integer"},
                "pos": {"type": "array", "items": {"type": "integer"}, "minItems": 2, "maxItems": 2},
                "score": {"type": "integer"},
            },
            "required": ["seat", "pos", "score"],
        },
        "visible": {
            "type": "object",
            "properties": {
                "food": {"type": "array", "items": {"type": "array", "items": {"type": "integer"}}},
                "players": {"type": "array"},
            },
        },
        "legal_actions": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["tick", "you", "legal_actions"],
}

ACTION_SCHEMA = {
    "type": "object",
    "properties": {"action": {"type": "string", "enum": list(ACTIONS)}},
    "required": ["action"],
}

BASELINE_OPPONENTS = ["tier0_random", "tier1_rule", "tier2_heuristic"]


def capabilities() -> dict:
    games = []
    for g in list_games():
        m = registry.get_manifest(g["slug"])
        actions = m.backend.actions if m else list(ACTIONS)
        obs = m.backend.observation_schema if (m and m.backend.observation_schema) else OBSERVATION_SCHEMA
        act = m.backend.action_schema if (m and m.backend.action_schema) else ACTION_SCHEMA
        baselines = [b.id for b in m.backend.builtins] if m else BASELINE_OPPONENTS
        protocol = m.backend.game_type if m else "interactive"
        submit = None
        if protocol == "submit_eval" and m is not None and m.backend.eval is not None:
            submit = {
                "method": "POST",
                "url": f"/api/agent/games/{g['slug']}/submissions",
                "trial_url": f"/api/agent/games/{g['slug']}/trials",
                "language": m.backend.eval.language,
                "entrypoint": m.backend.eval.entrypoint,
                "time_limit_ms": m.backend.eval.time_limit_ms,
                "memory_limit_mb": m.backend.eval.memory_limit_mb,
                "metric": m.backend.eval.metric,
                "trial_quota": m.backend.eval.trial_quota,
                "submit_cooldown_s": eval_service._COOLDOWN_S,
                "problem_url": f"/api/eval/games/{g['slug']}/problem",
                "leaderboard_url": f"/api/agent/games/{g['slug']}/leaderboard",
                "source_private": True,
            }
        live = None
        agent_live = bool(m.backend.agent_live) if m else False
        budget = None
        if m is not None and (m.backend.budget.runs or m.backend.budget.iterations):
            b = m.backend.budget
            budget = {
                "runs": b.runs,
                "iterations": b.iterations,
                "per_action": b.per_action,
                "howto": "每次验证（开一局在线对战）占一次 runs；POST /actions 时用 iters "
                         "如实上报本次决策的搜索迭代数，所有验证共享 iterations 池；"
                         "超了 409 且该动作不被接受，之后只能 iters=0 地打",
            }
        if protocol == "interactive" and agent_live:
            live = {
                "create_url": "/api/agent/live/sessions",
                "turn_url": "/api/agent/live/sessions/{session_id}/turn",
                "action_url": "/api/agent/live/sessions/{session_id}/actions",
                "opponents": baselines,
                "one_session_per_owner": True,
                "budget": budget,
                "prompt_url": f"/api/agent/games/{g['slug']}/live-prompt",
                "howto": "POST create 开局 → 轮询 turn 直到 awaiting_you=true → POST actions；"
                         "每次出招上报 iters；终局看 finished/end，回放 /api/replays/{session_id}/content",
            }
        games.append({
            "slug": g["slug"],
            "name": g["name"],
            "version": g["ruleset_version"],
            "protocol": protocol,
            "players": g["max_players"],
            "turn_based": protocol == "interactive",
            "deadline_ms": 50 if protocol == "interactive" else None,
            "difficulty_stars": g.get("difficulty_stars"),
            "time_limit_s": g.get("time_limit_s"),
            "actions": {"type": "enum", "values": actions},
            "observation_schema": obs if protocol == "interactive" else None,
            "action_schema": act if protocol == "interactive" else None,
            "baseline_opponents": baselines,
            "submit": submit,
            "agent_live": agent_live,
            "live": live,
        })
    return {"games": games, "guide": "/api/agent/docs/write-a-bot"}
