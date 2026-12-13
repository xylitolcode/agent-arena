"""control_plane 包入口。"""
from .main import app, create_app


def run() -> None:
    import uvicorn

    from .config import settings

    uvicorn.run("control_plane.main:app", host=settings.host, port=settings.port)


__all__ = ["app", "create_app", "run"]
