"""自检夹具入口：把 ARENA_GAMES_ROOT 指向 control-plane/selftest_fixtures/ 并重扫注册表。

夹具 mini-team 是 4 座 2×2 组队小游戏（无 slots 声明、无沙盘），供
selftest_chat / selftest_multi_agent / selftest_multi_bot / selftest_slots_gate 使用。
"""
from __future__ import annotations

import os
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "selftest_fixtures"


def use() -> Path:
    os.environ["ARENA_GAMES_ROOT"] = str(FIXTURES)
    from control_plane.plugins import registry

    registry.reload()
    return FIXTURES