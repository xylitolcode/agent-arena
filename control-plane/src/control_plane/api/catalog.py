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
def get_opponents(game: str = "") -> dict:
    # 不传游戏就用游戏自己声明的缺省入口（backend.default_entry）
    game = game or registry.default_game_slug()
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


_SANDBOX_MEDIA = {
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".wasm": "application/wasm",
}


@router.get("/games/{slug}/sandbox/{path:path}")
def get_game_sandbox_asset(slug: str, path: str):
    """沙盘模块与静态资源下发。

    沙盘归游戏包自己维护：平台只负责按 manifest 里 frontend.sandbox 的路径取文件，
    前端动态 import 后按 arena.sandbox@1 契约挂载。这里做三件事：
      1) 路径必须落在包目录内（防 ../ 越权，与 cover 同一套口径）
      2) 按扩展名给正确的 Content-Type（ESM 必须是 text/javascript，否则浏览器拒收）
      3) no-cache：沙盘迭代频繁，别让浏览器拿旧模块
    """
    fs_path = registry.get_sandbox_path(slug, path)
    if fs_path is None:
        raise HTTPException(status_code=404, detail="sandbox asset not found")
    media = _SANDBOX_MEDIA.get(fs_path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        fs_path,
        media_type=media,
        headers={
            "Cache-Control": "no-cache, must-revalidate",
            "Cross-Origin-Resource-Policy": "same-origin",
        },
    )
