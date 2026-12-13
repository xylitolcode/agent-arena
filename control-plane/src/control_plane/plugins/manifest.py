"""游戏插件清单（manifest）pydantic schema（MS-017 T14-1）。

每个游戏是一个自包含插件包，目录下 manifest.json 声明两段：
  - backend：内核引用、难度星级、限定用时、内置 bot（easy/medium/hard）、动作空间、默认 config。
  - frontend：主图、标语、配色、棋盘渲染类型（给 web，不含运行逻辑）。

清单只做元数据声明与校验；内核六方法契约见 arena_engine.GameKernel，
实际实例化由运行时按 backend.kernel 引用绑定。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

BotLevel = Literal["easy", "medium", "hard"]


class BuiltinBot(BaseModel):
    """内置基线 bot 声明：level 对应易/中/难。"""
    id: str
    level: BotLevel
    label: str
    handler: str = ""  # "module:function"，运行时延迟导入；空表示占位
    desc: str = ""
    is_default: bool = False


class Players(BaseModel):
    min: int = 2
    max: int = 2


class BackendDecl(BaseModel):
    players: Players = Players()
    difficulty_stars: int = Field(ge=1, le=5, description="难度星级 1-5")
    time_limit_s: int = Field(ge=1, description="该挑战限定用时（秒）")
    kernel: str = Field(description="内核类引用，module:Class，实现六方法契约")
    default_config: dict = Field(default_factory=dict)
    actions: list[str] = Field(min_length=1)
    builtins: list[BuiltinBot] = Field(default_factory=list)
    observation_schema: dict | None = None
    action_schema: dict | None = None
    challenger_prompt: str = Field(
        description="包内挑战者接入提示词模板文件相对路径（如 challenger-prompt.md），必填；"
        "含 {{base_url}} 等占位符，平台下发时动态拼接连接信息后返回"
    )


class FrontendDecl(BaseModel):
    cover: str = ""  # 相对包内主图路径或资源 key
    tagline: str = ""
    colors: dict = Field(default_factory=dict)
    board: str = ""  # 棋盘渲染类型：grid2d / linear / ...
    viewer: str = ""  # 渲染器契约版本，如 "grid2d@1"，供前端兼容判断


class GameManifest(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    name: str
    version: str = "1.0.0"
    status: Literal["active", "draft", "retired"] = "active"
    backend: BackendDecl
    frontend: FrontendDecl = FrontendDecl()

    @field_validator("slug")
    @classmethod
    def _kebab(cls, v: str) -> str:
        return v
