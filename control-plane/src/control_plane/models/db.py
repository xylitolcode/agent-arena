"""数据库连接与会话：本机 PG，SQLAlchemy 2.x。"""
from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from ..config import settings

# psycopg 驱动 URL
_SA_URL = settings.pg_dsn.replace("postgresql://", "postgresql+psycopg://", 1)

engine = create_engine(_SA_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    from . import ladder  # noqa: F401  注册模型
    from . import agent_bot  # noqa: F401
    from . import agent_match  # noqa: F401
    from . import anticheat  # noqa: F401
    from . import live  # noqa: F401
    from . import replay  # noqa: F401
    Base.metadata.create_all(engine)
