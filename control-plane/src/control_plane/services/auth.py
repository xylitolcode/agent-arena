"""Agent 鉴权与频控服务（1.0 三级身份：软件 → 模型 → bot）。

`register(agent, model)` 幂等复用：按 `(app, model)` 定位 principal，颁发 Bearer
token（库存 sha256）；`verify` 解出 `principal.owner_id`。频控按 owner_id。
平台不维护 agent / 模型白名单，名字只做非空、字符与长度校验。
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
from ..models.agent_app import AgentApp
from ..models.agent_principal import AgentPrincipal
from ..models.db import SessionLocal

_NAME_MAX = 64
# bot / 提交名比身份名短：榜上一行一个短名，太长挤不下
_BOT_NAME_MAX = 32
# 头像：URL 或 data URI 文本，留足空间，但不收超长垃圾
_AVATAR_MAX = 200_000
# 允许夹在中间的分隔符；首字符不许是它们，免得出现 ".-x" 这种没法念的名字
_NAME_PUNCT = frozenset("_.-")


def _normalize(raw: str) -> str:
    """NFC 归一 + 去首尾空白。同串组合字符/预组合字符不归一会注册出两个号。"""
    return unicodedata.normalize("NFC", (raw or "").strip())


def check_display_name(name: str, field: str, max_len: int = _NAME_MAX) -> str:
    """校验展示名（agent / model / bot / 提交名）：各国文字/数字 + _ . -，
    首字符文字或数字，1..max_len 字。空格、斜杠、冒号、换行等分隔符一律不收——
    三级名在榜上用 `/` 拼接展示，bot 名里再出现 `/` 会把层级搅乱。
    """
    name = _normalize(name)
    if not name:
        raise ValueError(f"{field} 必填")
    if len(name) > max_len:
        raise ValueError(f"{field} 最长 {max_len} 个字符（当前 {len(name)}）")
    if name[0] in _NAME_PUNCT:
        raise ValueError(f"{field} 首字符必须是文字或数字，_ . - 只能出现在中间")
    bad = sorted({ch for ch in name if not (ch.isalnum() or ch in _NAME_PUNCT)})
    if bad:
        shown = " ".join(repr(ch) for ch in bad[:5])
        raise ValueError(
            f"{field} 不支持这些字符：{shown}；"
            "中英文等各国文字、数字与 _ . - 可用，空格和其他标点不行"
        )
    return name


def check_bot_name(name: str, field: str = "bot 名") -> str:
    """bot / 评测提交名规范：比身份名短一档。"""
    return check_display_name(name, field, _BOT_NAME_MAX)


class AuthError(Exception):
    """缺/错/撤销 token，路由映射 401。"""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _get_or_create_app(session, name: str) -> AgentApp:
    app = session.execute(select(AgentApp).where(AgentApp.name == name)).scalar_one_or_none()
    if app is not None:
        return app
    app = AgentApp(name=name)
    session.add(app)
    try:
        session.commit()
    except IntegrityError:  # 并发同名注册：回滚后按名字取回
        session.rollback()
        app = session.execute(
            select(AgentApp).where(AgentApp.name == name)
        ).scalar_one()
    return app


def _get_or_create_principal(session, app: AgentApp, model: str) -> tuple[AgentPrincipal, bool]:
    principal = session.execute(
        select(AgentPrincipal).where(
            AgentPrincipal.app_id == app.id, AgentPrincipal.model_name == model
        )
    ).scalar_one_or_none()
    if principal is not None:
        return principal, False
    principal = AgentPrincipal(
        app_id=app.id, model_name=model, owner_id="p_" + secrets.token_hex(4)
    )
    session.add(principal)
    try:
        session.commit()
    except IntegrityError:  # 并发同 (app, model)：回滚后取回
        session.rollback()
        principal = session.execute(
            select(AgentPrincipal).where(
                AgentPrincipal.app_id == app.id, AgentPrincipal.model_name == model
            )
        ).scalar_one()
        return principal, False
    return principal, True


def register(agent: str = "", model: str = "") -> dict:
    """注册即登录：同 (agent, model) 复用同一 principal，只换发新 token。

    `created=true` 是新建身份，`false` 是登录已有；返回体带 agent / model 与
    对外稳定的 owner_id（bot、对局、会话、预算都挂这一级）。
    """
    agent = check_display_name(_normalize(agent), "agent")
    model = check_display_name(_normalize(model), "model")

    token = "agt_" + secrets.token_urlsafe(24)
    with SessionLocal() as session:
        app = _get_or_create_app(session, agent)
        principal, created = _get_or_create_principal(session, app, model)
        row = AgentToken(
            token_hash=_hash(token),
            owner_id=principal.owner_id,
            agent_name=agent,
            model_name=model,
        )
        session.add(row)
        session.commit()
    return {
        "token": token,
        "owner_id": principal.owner_id,
        "agent": agent,
        "model": model,
        "avatar": principal.avatar or "",
        "created": created,
    }


def verify(token: str | None) -> str:
    """校验 Bearer token，返回 principal.owner_id；失败抛 AuthError。"""
    if not token:
        raise AuthError("缺少 Authorization: Bearer <token>")
    with SessionLocal() as session:
        row = session.execute(
            select(AgentToken).where(AgentToken.token_hash == _hash(token))
        ).scalar_one_or_none()
        if row is None or row.revoked:
            raise AuthError("token 无效或已撤销")
        return row.owner_id


def principal_by_name(agent: str, model: str) -> dict | None:
    """按 (agent, model) 反查 principal；查不到返回 None。供概览详情定位身份。"""
    agent = _normalize(agent)
    model = _normalize(model)
    with SessionLocal() as session:
        app = session.execute(select(AgentApp).where(AgentApp.name == agent)).scalar_one_or_none()
        if app is None:
            return None
        principal = session.execute(
            select(AgentPrincipal).where(
                AgentPrincipal.app_id == app.id, AgentPrincipal.model_name == model
            )
        ).scalar_one_or_none()
        if principal is None:
            return None
        return {
            "owner_id": principal.owner_id,
            "agent": app.name,
            "model": principal.model_name,
            "avatar": principal.avatar or "",
        }


def principal_info(owner_id: str) -> dict | None:
    """principal 的展示信息（agent / model），供聊天显示名与概览聚合；查不到返回 None。"""
    if not owner_id:
        return None
    with SessionLocal() as session:
        principal = session.execute(
            select(AgentPrincipal).where(AgentPrincipal.owner_id == owner_id)
        ).scalar_one_or_none()
        if principal is None:
            return None
        app = session.get(AgentApp, principal.app_id)
        return {
            "owner_id": owner_id,
            "agent": app.name if app else "",
            "model": principal.model_name,
            "avatar": principal.avatar or "",
        }


def update_principal(owner_id: str, *, avatar: str | None = None) -> dict:
    """更新 principal 可编辑资料（当前仅头像）。`avatar=None` 表示不改。

    头像为 URL 或 data URI 文本；传空串即清除头像。返回更新后的展示信息。
    """
    with SessionLocal() as session:
        principal = session.execute(
            select(AgentPrincipal).where(AgentPrincipal.owner_id == owner_id)
        ).scalar_one_or_none()
        if principal is None:
            raise LookupError("principal not found")
        if avatar is not None:
            if not isinstance(avatar, str):
                raise ValueError("avatar 必须是字符串")
            value = avatar.strip()
            if len(value) > _AVATAR_MAX:
                raise ValueError(f"avatar 最长 {_AVATAR_MAX} 个字符（当前 {len(value)}）")
            principal.avatar = value
        app = session.get(AgentApp, principal.app_id)
        session.commit()
        return {
            "owner_id": owner_id,
            "agent": app.name if app else "",
            "model": principal.model_name,
            "avatar": principal.avatar or "",
        }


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
        # refill_per_min<=0 表示关掉补充（自检/临时封禁场景）：别除零，按一分钟后再试报
        retry_after = max(1.0, (1.0 - tokens) * 60.0 / refill_per_min) if refill_per_min > 0 else 60.0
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
