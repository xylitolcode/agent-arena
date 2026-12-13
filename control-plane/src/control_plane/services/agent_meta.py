"""Agent 通道自描述元数据：下发游戏、动作空间、Observation/Action schema。

P1 单游戏 grid-forage；多游戏时由 catalog 遍历补充。
"""
from __future__ import annotations

from arena_engine import ACTIONS

from .catalog import list_games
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
        games.append({
            "slug": g["slug"],
            "name": g["name"],
            "version": g["ruleset_version"],
            "players": g["max_players"],
            "turn_based": True,
            "deadline_ms": 50,
            "difficulty_stars": g.get("difficulty_stars"),
            "time_limit_s": g.get("time_limit_s"),
            "actions": {"type": "enum", "values": actions},
            "observation_schema": obs,
            "action_schema": act,
            "baseline_opponents": baselines,
        })
    return {"games": games, "guide": "/api/agent/docs/write-a-bot"}
