"""外部依赖客户端：PostgreSQL 连接池、Redis 客户端。M1 仅做连通自检。"""
import psycopg
import redis

from .config import settings

pg_pool: psycopg.Connection | None = None
redis_client: redis.Redis | None = None


def init_clients() -> None:
    global pg_pool, redis_client
    pg_pool = psycopg.connect(settings.pg_dsn, autocommit=True, connect_timeout=3)
    redis_client = redis.from_url(settings.redis_url, socket_timeout=3)


def close_clients() -> None:
    global pg_pool, redis_client
    if pg_pool is not None:
        pg_pool.close()
        pg_pool = None
    if redis_client is not None:
        redis_client.close()
        redis_client = None


def check_pg() -> bool:
    if pg_pool is None:
        return False
    with pg_pool.cursor() as cur:
        cur.execute("SELECT 1")
        return cur.fetchone() == (1,)


def check_redis() -> bool:
    if redis_client is None:
        return False
    return redis_client.ping()
