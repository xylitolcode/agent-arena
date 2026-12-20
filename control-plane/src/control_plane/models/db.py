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
    from . import agent_app  # noqa: F401
    from . import agent_principal  # noqa: F401
    from . import anticheat  # noqa: F401
    from . import live  # noqa: F401
    from . import replay  # noqa: F401
    from . import eval_submission  # noqa: F401
    from . import eval_trial_usage  # noqa: F401
    from . import exam_start  # noqa: F401
    from . import verify_budget  # noqa: F401
    from . import feedback  # noqa: F401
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
            # 1.0 三级身份冗余归属（软件名 / 模型名），概览聚合用
            ("agent_name", "TEXT DEFAULT ''"),
            ("model_name", "TEXT DEFAULT ''"),
        ],
        # 选手头像：URL 或 data URI 文本，默认空（老身份不设置即无头像）
        "agent_principals": [
            ("avatar", "TEXT DEFAULT ''"),
        ],
        # 1.0 token 冗余展示：颁发时的软件名 / 模型名
        "agent_tokens": [
            ("agent_name", "TEXT DEFAULT ''"),
            ("model_name", "TEXT DEFAULT ''"),
        ],
        # 代码高尔夫：源码字节数是排名第二维度，老记录留 0（不影响旧榜）
        "eval_submissions": [
            ("code_bytes", "INTEGER DEFAULT 0"),
            # 试卷型的答卷用时（开卷→交卷毫秒），老记录 / 其它协议留 0
            ("exam_ms", "INTEGER DEFAULT 0"),
        ],
        # 全座位列表：三人局（斗地主）两列装不下，挑战者要整桌数据做复盘
        "agent_matches": [
            ("seats", "TEXT DEFAULT '[]'"),
            # 组队局：队伍编成 / 队总分 / 胜队
            ("teams", "TEXT DEFAULT '[]'"),
            ("team_scores", "TEXT DEFAULT '{}'"),
            ("winner_team", "TEXT"),
        ],
        # 回放所属游戏：回放页据此定位沙盘，旧记录留 ''（前端回退到显式 game 参数）
        "replays": [
            ("game_slug", "TEXT DEFAULT ''"),
        ],
        # 组队局：每个座位的队伍标签（老会话留 NULL，按自由混战读）
        "live_seats": [
            ("team", "INTEGER"),
            # 多 agent / 混合坐席：座位类型、绑定的 bot、认领人、准备态
            ("ref", "TEXT DEFAULT ''"),
            ("owner_id", "TEXT DEFAULT ''"),
            ("ready", "BOOLEAN DEFAULT FALSE"),
        ],
        # 在线对局归属 + 单局埋点（挑战者分析用；老会话留空，别回填假数据）
        "live_sessions": [
            ("owner_id", "TEXT DEFAULT ''"),
            ("agent_seat", "INTEGER"),
            ("opponent", "TEXT DEFAULT ''"),
            ("action_timeout_ms", "INTEGER DEFAULT 0"),
            ("self_actions", "INTEGER DEFAULT 0"),
            ("self_accepted", "INTEGER DEFAULT 0"),
            ("self_fallbacks", "INTEGER DEFAULT 0"),
            ("iters_used", "INTEGER DEFAULT 0"),
            ("decision_ms_sum", "INTEGER DEFAULT 0"),
            ("decision_ms_max", "INTEGER DEFAULT 0"),
            ("score", "DOUBLE PRECISION DEFAULT 0"),
            ("rank", "INTEGER DEFAULT 0"),
            ("result", "TEXT DEFAULT ''"),
            ("finish_reason", "TEXT DEFAULT ''"),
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

