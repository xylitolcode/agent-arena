"""引擎侧 Bot 客户端：封装 /bot/health /bot/reset /bot/act 调用与异常分类。

M2 提供两种实现：
- HTTPBotClient：走真实 HTTP（M3 容器化后用这个）。
- InProcessBotClient：本地 handler 直接调用（M2 进程内跑通用）。

分类：ok / timeout / crash。非法动作（不在 legal_actions）由调用方校验后判 illegal。
"""
from __future__ import annotations

from dataclasses import dataclass
from random import Random
from typing import Callable

import httpx


@dataclass
class BotReply:
    action: dict | None
    status: str  # ok | timeout | crash


class BotClient:
    """Bot 客户端抽象接口。"""

    def health(self) -> bool:
        raise NotImplementedError

    def reset(self, seed: int, seat: int) -> None:
        raise NotImplementedError

    def act(self, obs: dict, deadline_ms: int) -> BotReply:
        raise NotImplementedError


class HTTPBotClient(BotClient):
    """通过 HTTP 调用远端 Bot 服务。"""

    def __init__(self, base_url: str, timeout_buffer_ms: int = 100):
        self.base_url = base_url.rstrip("/")
        self.timeout_buffer_ms = timeout_buffer_ms

    def health(self) -> bool:
        try:
            r = httpx.get(f"{self.base_url}/bot/health", timeout=2.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    def reset(self, seed: int, seat: int) -> None:
        try:
            httpx.post(f"{self.base_url}/bot/reset", json={"seed": seed, "seat": seat}, timeout=2.0)
        except httpx.HTTPError:
            pass

    def act(self, obs: dict, deadline_ms: int) -> BotReply:
        timeout_s = max((deadline_ms + self.timeout_buffer_ms) / 1000, 0.05)
        try:
            r = httpx.post(f"{self.base_url}/bot/act", json=obs, timeout=timeout_s)
            r.raise_for_status()
            return BotReply(action=r.json(), status="ok")
        except httpx.TimeoutException:
            return BotReply(action=None, status="timeout")
        except httpx.HTTPError:
            return BotReply(action=None, status="crash")


class InProcessBotClient(BotClient):
    """本地 handler 直调：handler(obs: dict, rng: Random) -> dict。M2 进程内跑通用。"""

    def __init__(self, handler: Callable[[dict, "Random"], dict]):
        self.handler = handler
        self._seed: int = 0
        self._seat: int = 0
        self._rng: Random = Random(self._seed)

    def health(self) -> bool:
        return True

    def reset(self, seed: int, seat: int) -> None:
        self._seed, self._seat = seed, seat
        self._rng = Random(seed)

    def act(self, obs: dict, deadline_ms: int) -> BotReply:
        try:
            action = self.handler(obs, self._rng)
            return BotReply(action=action, status="ok")
        except Exception:
            return BotReply(action=None, status="crash")


def is_legal(action: dict | None, legal_actions: list[str]) -> bool:
    """动作是否在合法动作集内；None 视为非法。"""
    if not isinstance(action, dict):
        return False
    return action.get("action") in legal_actions
