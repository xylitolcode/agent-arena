"""Bot HTTP 契约的 Pydantic 模型（对齐 docs/guides/06）。

引擎下发 Observation，Bot 返回 Action。schema 只描述线路格式，
合法性（动作是否在 legal_actions）由引擎/runner 校验。
"""
from pydantic import BaseModel, Field


class You(BaseModel):
    seat: int
    pos: list[int] = Field(default_factory=list)
    score: int | None = None
    hp: int | None = None


class Observation(BaseModel):
    """POST /bot/act 入参，已按座位裁剪。"""

    tick: int
    you: You
    visible: dict = Field(default_factory=dict)
    legal_actions: list[str] = Field(default_factory=list)
    deadline_ms: int = 50


class Action(BaseModel):
    """Bot 返回。target 可选，按游戏需要。"""

    action: str
    target: list[int] | None = None
