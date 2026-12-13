"""Agent 通道自描述元数据：下发游戏、动作空间、Observation/Action schema。

P1 单游戏 grid-forage；多游戏时由 catalog 遍历补充。
"""
from __future__ import annotations

from arena_engine import ACTIONS

from .catalog import list_games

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
        games.append({
            "slug": g["slug"],
            "name": g["name"],
            "version": g["ruleset_version"],
            "players": g["max_players"],
            "turn_based": True,
            "deadline_ms": 50,
            "actions": {"type": "enum", "values": list(ACTIONS)},
            "observation_schema": OBSERVATION_SCHEMA,
            "action_schema": ACTION_SCHEMA,
            "baseline_opponents": BASELINE_OPPONENTS,
        })
    return {"games": games}
