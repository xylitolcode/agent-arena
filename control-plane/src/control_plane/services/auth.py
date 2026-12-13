"""Agent 鉴权与频控服务（MS-013 P4）。

Bearer token 颁发/校验，只存哈希；按 owner 滑动窗口限流。
"""
from __future__ import annotations

import hashlib
import re
import secrets
import time
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..models.agent_token import AgentToken
from ..models.agent_identity import AgentIdentity
from ..models.db import SessionLocal

_HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


class AuthError(Exception):
    """缺/错/撤销 token，路由映射 401。"""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register(handle: str = "") -> dict:
    """注册即登录：handle 是账号名，同名再注册复用同一 owner_id，只换发新 token。

    handle 必填——让 agent 自己每次乱起名，等于每跑一次就多一个挑战者。
    返回体带 `created`：true 是新建账号，false 是登录已有账号。
    """
    handle = (handle or "").strip()
    if not handle:
        raise ValueError("handle 必填：用固定的挑战者名字注册；同名再次注册即登录同一账号")
    if not _HANDLE_RE.match(handle):
        raise ValueError("handle 只允许字母数字开头、含字母数字与 _ . -，长度 1..64")

    token = "agt_" + secrets.token_urlsafe(24)
    with SessionLocal() as session:
        ident = session.execute(
            select(AgentIdentity).where(AgentIdentity.handle == handle)
        ).scalar_one_or_none()
        created = False
        if ident is None:
            try:
                ident = AgentIdentity(handle=handle, owner_id="u_" + secrets.token_hex(4))
                session.add(ident)
                session.commit()
                created = True
            except IntegrityError:  # 并发同名注册：回滚后按登录处理
                session.rollback()
                ident = session.execute(
                    select(AgentIdentity).where(AgentIdentity.handle == handle)
                ).scalar_one()
        owner_id = ident.owner_id
        row = AgentToken(
            token_hash=_hash(token),
            owner_id=owner_id,
            handle=handle,
        )
        session.add(row)
        session.commit()
    return {"token": token, "owner_id": owner_id, "handle": handle, "created": created}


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


def check_rate(owner_id: str, limit: int = _LIMIT, bucket: str = "") -> None:
    """窗口内超限抛 RateLimited；调用方映射 429。

    在线对战的轮询是「事件驱动、一步一问」，天然比离线提交密，所以单独给一个
    更高的桶（bucket 区分），不影响离线提交那 60 次/分的额度。
    """
    now = time.monotonic()
    q = _hits[f"{bucket}:{owner_id}" if bucket else owner_id]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= limit:
        raise RateLimited(f"请求过频，{_WINDOW_S}s 内上限 {limit} 次")
    q.append(now)


class RateLimited(Exception):
    """频控超限，路由映射 429。"""
