"""arena_engine：权威游戏引擎的薄内核（协议层）。

这里只放平台协议：`GameKernel` 基类与内核六方法契约。
具体游戏（内核实现、内置基线）住在 `games/<slug>/` 里自己维护——
引擎包不认识任何一款游戏，新游戏不需要往这里加代码。
"""
from .kernel import GameKernel

__all__ = ["GameKernel"]
