"""目录枚举路由：GET /api/games、GET /api/opponents。

供前端「选游戏 → 选对手」下拉，避免写死；本阶段仅基线档位，他人 Bot 待后续里程碑。
"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..services import catalog
from ..plugins import registry

router = APIRouter(prefix="/api", tags=["catalog"])


class OpponentItem(BaseModel):
    game: str
    kind: str
    name: str
    difficulty: str
    label: str
    desc: str
    is_default: bool


@router.get("/games")
def get_games() -> dict:
    return {"games": catalog.list_games()}


@router.get("/opponents")
def get_opponents(game: str = "grid-forage") -> dict:
    if catalog.get_game(game) is None:
        raise HTTPException(status_code=400, detail=f"未知游戏: {game}")
    return {"opponents": [OpponentItem(**o) for o in catalog.list_opponents(game)]}


@router.get("/games/{slug}")
def get_game_detail(slug: str) -> dict:
    """单游戏详情：清单原样 + 内置对手，给前端二级页一次性拿全。

    榜单不在这里返回——它是运行态数据，走 GET /api/ladder?game_slug=，
    这样详情页刷新榜单不必重拉清单。
    """
    game = catalog.get_game(slug)
    if game is None:
        raise HTTPException(status_code=404, detail=f"未知游戏: {slug}")
    return {"game": game, "opponents": [OpponentItem(**o) for o in catalog.list_opponents(slug)]}


@router.get("/games/{slug}/cover")
def get_game_cover(slug: str):
    """前端主图静态下发：读包内 frontend.cover 文件，防越权。"""
    path = registry.get_cover_path(slug)
    if path is None:
        raise HTTPException(status_code=404, detail="cover not found")
    return FileResponse(path)
