"""Agent 鉴权与频控服务（MS-013 P4）。

Bearer token 颁发/校验，只存哈希；按 owner 滑动窗口限流。
"""
from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict, deque

from sqlalchemy import select

from ..models.agent_token import AgentToken
from ..models.db import SessionLocal


class AuthError(Exception):
    """缺/错/撤销 token，路由映射 401。"""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register(handle: str = "") -> dict:
    """颁发一次明文 token，落哈希，返回 owner_id。"""
    token = "agt_" + secrets.token_urlsafe(24)
    owner_id = "u_" + secrets.token_hex(4)
    with SessionLocal() as session:
        row = AgentToken(
            token_hash=_hash(token),
            owner_id=owner_id,
            handle=handle or owner_id,
        )
        session.add(row)
        session.commit()
    return {"token": token, "owner_id": owner_id, "handle": handle or owner_id}


def verify(token: str | None) -> str:
    """校验 Bearer token，返回 owner_id；失败抛 AuthError。"""
    if not token:
        raise AuthError("缺少 Authorization: Bearer <token>")
    with SessionLocal() as session:
        row = session.execute(
            select(AgentToken).where(AgentToken.token_hash == _hash(token))
        ).scalar_one_or_none()
        if row is None or row.revoked:
            raise AuthError("token 无效或已撤销")
        return row.owner_id


# ---- 按 owner 滑动窗口频控（本地单机内存，重启清零）----
_WINDOW_S = 60
_LIMIT = 60
_hits: dict[str, deque] = defaultdict(deque)


def check_rate(owner_id: str) -> None:
    """窗口内超 _LIMIT 次抛 RateLimited；调用方映射 429。"""
    now = time.monotonic()
    q = _hits[owner_id]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= _LIMIT:
        raise RateLimited(f"请求过频，{_WINDOW_S}s 内上限 {_LIMIT} 次")
    q.append(now)


class RateLimited(Exception):
    """频控超限，路由映射 429。"""
