"""榜单接口：GET /api/ladder 按 rating 降序。

`?game_slug=doudizhu` 拿单游戏榜（per-game ELO）；不带参数是全站合并视图。
"""
from fastapi import APIRouter, HTTPException

from ..plugins import registry
from ..services.ladder import PLACEMENT_ROUNDS, leaderboard

router = APIRouter(prefix="/api", tags=["ladder"])


@router.get("/ladder")
def get_ladder(game_slug: str | None = None, detail: str | None = None) -> dict:
    if game_slug and registry.get_manifest(game_slug) is None:
        raise HTTPException(status_code=404, detail=f"未知游戏: {game_slug}")
    collapsed = detail != "bot"
    entries = leaderboard(game_slug, collapse=collapsed)
    return {
        "entries": entries,
        "game_slug": game_slug,
        "scope": "game" if game_slug else "all",
        # 归并口径：一个 agent 一个代表条目，其余版本在 siblings 里
        "by_agent": collapsed,
        # 条目里的 provisional 就是「定级赛还没打完」，前端照这个标
        "placement_rounds": PLACEMENT_ROUNDS,
    }
