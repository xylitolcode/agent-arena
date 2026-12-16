"""目录枚举：游戏与可挑战对手（基线档位）只读注册表。

MS-017 起由 games/*/manifest.json 插件清单驱动（plugins.registry），
本文件只做薄转发，接口形状不变；他人 Bot（用户上传）仍后置。
"""
from __future__ import annotations

from ..plugins import registry
from . import eval_service


def _with_max_score(view: dict) -> dict:
    """加权计分题补满分：目录页要显示「满分 40 分」这类信息。

    满分要扫 tests/*.json 的 points，registry 不认识业务层，所以在这一层补；
    eval_service 里有 mtime 缓存，反复取也不贵。
    """
    if view.get("protocol") in eval_service.EVAL_PROTOCOLS:
        total = eval_service._max_score(view["slug"])
        if total:
            view["max_score"] = total
    return view


def list_games() -> list[dict]:
    return [_with_max_score(v) for v in registry.list_games()]


def get_game(slug: str) -> dict | None:
    view = registry.get_game(slug)
    return _with_max_score(view) if view else None


def list_opponents(game: str) -> list[dict]:
    """返回某游戏可挑战的基线对手；game 不存在由调用方判 400。"""
    return registry.list_opponents(game)
