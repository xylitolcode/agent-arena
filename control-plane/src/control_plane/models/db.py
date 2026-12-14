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
    from . import agent_budget  # noqa: F401
    from . import agent_token  # noqa: F401
    from . import agent_identity  # noqa: F401
    from . import anticheat  # noqa: F401
    from . import live  # noqa: F401
    from . import replay  # noqa: F401
    from . import eval_submission  # noqa: F401
    from . import eval_trial_usage  # noqa: F401
    from . import verify_budget  # noqa: F401
    Base.metadata.create_all(engine)
    _ensure_columns()


def _ensure_columns() -> None:
    """轻量补列：create_all 不 ALTER 已存在的表，新增列在这里补齐。"""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    wanted = {
        "agent_bots": [
            ("artifact", "TEXT DEFAULT '{}'"),
            ("lifecycle_status", "TEXT DEFAULT 'active'"),
            ("is_primary", "BOOLEAN DEFAULT FALSE"),
            ("parent_id", "TEXT DEFAULT ''"),
        ],
    }
    with engine.begin() as conn:
        for table, cols in wanted.items():
            if table not in insp.get_table_names():
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))

