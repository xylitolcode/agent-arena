"""目录枚举：游戏与可挑战对手（基线档位）只读注册表。

M3/M4 阶段单游戏、仅基线；他人 Bot（用户上传/编译注册）留待后续里程碑，
此处不返回。注册表先用内存常量，后续接 Game / BaselineBot 表，接口形状不变。
"""
from __future__ import annotations

# 游戏元数据（对齐 03 数据模型 Game 表：slug/name/ruleset_version/players/status）
GAMES: list[dict] = [
    {
        "slug": "grid-forage",
        "name": "网格抢食",
        "ruleset_version": "1.0.0",
        "min_players": 2,
        "max_players": 2,
        "status": "active",
    },
]

# 基线对手档位（对齐 BaselineBot：name/difficulty/is_default；kind 固定 baseline）
# name 即 challenge 接口 opponent/baseline 可接受的键
_BASELINE = [
    {"name": "tier0_random", "difficulty": "tier0", "is_default": True,
     "label": "随机（入门）", "desc": "随机走合法动作，用于验证接入"},
    {"name": "tier1_rule", "difficulty": "tier1", "is_default": False,
     "label": "规则（初级）", "desc": "朝向食物的基础规则策略"},
    {"name": "tier2_heuristic", "difficulty": "tier2", "is_default": False,
     "label": "启发（进阶）", "desc": "带回避与贪心的启发式策略"},
]


def list_games() -> list[dict]:
    return [dict(g) for g in GAMES]


def get_game(slug: str) -> dict | None:
    for g in GAMES:
        if g["slug"] == slug:
            return dict(g)
    return None


def list_opponents(game: str) -> list[dict]:
    """返回某游戏可挑战的基线对手；game 不存在由调用方判 400。"""
    out = []
    for b in _BASELINE:
        out.append({
            "game": game,
            "kind": "baseline",
            "name": b["name"],
            "difficulty": b["difficulty"],
            "label": b["label"],
            "desc": b["desc"],
            "is_default": b["is_default"],
        })
    return out
