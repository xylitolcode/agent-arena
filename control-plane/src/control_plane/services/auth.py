"""Agent 鉴权与频控服务（MS-013 P4）。

Bearer token 颁发/校验，只存哈希；按 owner 滑动窗口限流。
"""
from __future__ import annotations

import hashlib
import secrets
import time
import unicodedata
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..models.agent_token import AgentToken
from ..models.agent_identity import AgentIdentity
from ..models.db import SessionLocal

_HANDLE_MAX = 64
# 允许夹在中间的分隔符；首字符不许是它们，免得出现 ".-x" 这种没法念的名字
_HANDLE_PUNCT = frozenset("_.-")


def normalize_handle(raw: str) -> str:
    """NFC 归一 + 去首尾空白。

    中文一般无所谓，但同一串字用组合字符写出来（e + ́）和预组合字符不是同一个
    字符串，不归一就会出现两个看起来一模一样的账号。
    """
    return unicodedata.normalize("NFC", (raw or "").strip())


def _check_handle(handle: str) -> str:
    """校验并返回 handle；规则：各国文字/数字 + _ . -，首字符是文字或数字，1..64 字。"""
    if not handle:
        raise ValueError("handle 必填：用固定的挑战者名字注册；同名再次注册即登录同一账号")
    if len(handle) > _HANDLE_MAX:
        raise ValueError(f"handle 最长 {_HANDLE_MAX} 个字符（当前 {len(handle)} 个）")
    if handle[0] in _HANDLE_PUNCT:
        raise ValueError("handle 首字符必须是文字或数字，_ . - 只能出现在中间")
    bad = sorted({ch for ch in handle if not (ch.isalnum() or ch in _HANDLE_PUNCT)})
    if bad:
        shown = " ".join(repr(ch) for ch in bad[:5])
        raise ValueError(
            f"handle 不支持这些字符：{shown}；"
            "中英文等各国文字、数字与 _ . - 可用，空格和其他标点不行"
        )
    return handle



class AuthError(Exception):
    """缺/错/撤销 token，路由映射 401。"""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register(handle: str = "") -> dict:
    """注册即登录：handle 是账号名，同名再注册复用同一 owner_id，只换发新 token。

    handle 必填——让 agent 自己每次乱起名，等于每跑一次就多一个挑战者。
    名字支持中文等各国文字，容易记住；返回体带 `created`：true 是新建账号，false 是登录已有账号。
    """
    handle = _check_handle(normalize_handle(handle))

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


def check_rate(owner_id: str, limit: int | None = None, bucket: str = "") -> dict:
    """窗口内超限抛 RateLimited；调用方映射 429。

    在线对战的轮询是「事件驱动、一步一问」，天然比离线提交密，所以单独给一个
    更高的桶（bucket 区分），不影响离线提交那 60 次/分的额度。
    返回 {limit, used, remaining, reset_in_s}，调用方可以回给客户端做退避。
    """
    now = time.monotonic()
    # 限值在调用时读模块变量，自检能临时压低；写成默认参数会被函数定义期冻住
    limit = _LIMIT if limit is None else limit
    q = _hits[f"{bucket}:{owner_id}" if bucket else owner_id]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= limit:
        reset_in = max(q[0] + _WINDOW_S - now, 0.1)
        raise RateLimited(
            f"请求过频，{_WINDOW_S}s 内上限 {limit} 次；{reset_in:.1f}s 后可再试",
            limit=limit, used=len(q), retry_after_s=round(reset_in, 1),
        )
    q.append(now)
    return {
        "limit": limit, "used": len(q), "remaining": limit - len(q),
        "reset_in_s": round(max(q[0] + _WINDOW_S - now, 0), 1),
    }


class RateLimited(Exception):
    """频控超限，路由映射 429。"""

    def __init__(self, msg: str, limit: int = 0, used: int = 0, retry_after_s: float = 1.0):
        super().__init__(msg)
        self.limit = limit
        self.used = used
        self.retry_after_s = retry_after_s


# ---- 令牌桶：给「短时间连续决策」的在线对局用 -------------------------------
# 滑动窗口对突发很苛刻：一局快棋 20 秒内问 200 次，按 600/分 算正好踩线。
# 令牌桶允许一次性花掉存量（一局打完），再把补充速度卡在 refill_per_min——
# 正常的对局花不完，空转刷榜照样会被挡住。
_tokens: dict[str, tuple[float, float]] = {}


def check_burst(owner_id: str, capacity: int, refill_per_min: float, bucket: str = "") -> dict:
    """令牌桶限频：容量 capacity，按 refill_per_min 补充。超限抛 RateLimited。"""
    now = time.monotonic()
    key = f"burst:{bucket}:{owner_id}"
    tokens, last = _tokens.get(key, (float(capacity), now))
    tokens = min(float(capacity), tokens + (now - last) * refill_per_min / 60.0)
    if tokens < 1.0:
        retry_after = max(1.0, (1.0 - tokens) * 60.0 / refill_per_min)
        _tokens[key] = (tokens, now)
        raise RateLimited(
            f"请求过频：短时间配额用完了，约 {retry_after:.0f}s 后恢复（持续速率 {refill_per_min:.0f}/分）",
            limit=int(refill_per_min), used=capacity, retry_after_s=round(retry_after, 1),
        )
    _tokens[key] = (tokens - 1.0, now)
    return {
        "limit": int(refill_per_min), "remaining": int(tokens - 1.0), "capacity": capacity,
        "refill_per_min": refill_per_min,
    }
