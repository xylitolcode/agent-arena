"""目录枚举：游戏与可挑战对手（基线档位）只读注册表。

MS-017 起由 games/*/manifest.json 插件清单驱动（plugins.registry），
本文件只做薄转发，接口形状不变；他人 Bot（用户上传）仍后置。
"""
from __future__ import annotations

from ..plugins import registry


def list_games() -> list[dict]:
    return registry.list_games()


def get_game(slug: str) -> dict | None:
    return registry.get_game(slug)


def list_opponents(game: str) -> list[dict]:
    """返回某游戏可挑战的基线对手；game 不存在由调用方判 400。"""
    return registry.list_opponents(game)
