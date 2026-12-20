"""游戏插件清单（manifest）pydantic schema（MS-017 T14-1）。

每个游戏是一个自包含插件包，目录下 manifest.json 声明两段：
  - backend：内核引用、难度星级、限定用时、内置 bot（easy/medium/hard）、动作空间、默认 config。
  - frontend：主图、标语、配色、棋盘渲染类型（给 web，不含运行逻辑）。

清单只做元数据声明与校验；内核六方法契约见 arena_engine.GameKernel，
实际实例化由运行时按 backend.kernel 引用绑定。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

BotLevel = Literal["easy", "medium", "hard"]
GameType = Literal["interactive", "submit_eval", "exam"]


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


class TeamsDecl(BaseModel):
    """组队局声明（2v2 / 3v3）。

    count 队数，size 每队人数；count*size 必须等于固定桌人数。
    不声明 = 自由混战（每座自成一组），老游戏不受影响。
    """

    count: int = Field(ge=2, le=9)
    size: int = Field(ge=1, le=9)
    labels: list[str] = Field(default_factory=list, description="队名，纯展示；缺省用 队伍1..N")

    @model_validator(mode="after")
    def _check_labels(self) -> "TeamsDecl":
        if self.labels and len(self.labels) != self.count:
            raise ValueError(f"labels 要给 {self.count} 个，收到 {len(self.labels)} 个")
        return self


# 榜单可排序字段：pass_rate 越高越好，其余默认越小越好（created_at 兜底先到先得）
# exam_ms 是试卷型的答卷用时（毫秒，开卷→交卷），同分时比谁答得快。
METRIC_FIELDS = ("pass_rate", "time_ms", "mem_mb", "code_bytes", "exam_ms", "created_at")


def parse_metric(metric: str) -> list[tuple[str, str]]:
    """把 "pass_rate_desc,code_bytes_asc" 解析成 [("pass_rate","desc"), ...]。

    字段按最后一个下划线切方向，所以 code_bytes / created_at 这种带下划线的名字
    也能正确识别；字段名或方向不合法直接抛 ValueError，启动时就把坏清单拦下来。
    """
    terms: list[tuple[str, str]] = []
    for raw in (metric or "").split(","):
        token = raw.strip()
        if not token:
            continue
        field, sep, direction = token.rpartition("_")
        if not sep or field not in METRIC_FIELDS or direction not in ("asc", "desc"):
            raise ValueError(f"无法识别的 metric 项: {token}")
        terms.append((field, direction))
    if not terms:
        raise ValueError("metric 不能为空")
    return terms


class EvalDecl(BaseModel):
    """提交评测（SubmitEval）声明：制品形态、隐藏用例目录与排名口径。"""

    language: Literal["python"] = "python"
    entrypoint: str = "solution.py"
    tests: str = "tests"                       # 包内隐藏用例目录
    statement: str = "problem.md"              # 包内题面
    time_limit_ms: int = Field(default=2000, ge=100)   # 单用例墙钟上限
    memory_limit_mb: int = Field(default=256, ge=32)   # 沙箱内存上限
    metric: str = Field(
        default="pass_rate_desc,time_ms_asc,mem_mb_asc",
        description="榜单字典序，逗号分隔 field_asc/field_desc；可用字段：pass_rate / "
        "time_ms / mem_mb / code_bytes / created_at。代码高尔夫用 "
        "pass_rate_desc,code_bytes_asc,time_ms_asc",
    )
    trial_quota: int = Field(
        default=10, ge=0, le=200,
        description="每轮（一次正式提交之间）允许的试跑次数；按难度调，0 表示禁用试跑",
    )
    max_submissions: int | None = Field(
        default=None, ge=1, le=100,
        description="每个 owner 在该游戏上的有效提交次数上限；None = 不限。"
        "试卷型（exam）用它做「只能交一次卷」，submit_eval 一般不用",
    )
    forbid_self_unpack: bool = Field(
        default=False,
        description="禁止把压缩/编码 payload 自解压：源码同时命中编解码库与 exec/eval 时直接 400。"
        "代码高尔夫题建议打开，否则赢家永远是压缩器",
    )
    forbid_imports: bool = Field(
        default=False,
        description="禁止任何 import/from 行：命中直接 400。题面写明“不允许导入模块”的题用它兜住。"
        "只做文本级 lint（挡不住 __import__ 拼串），定位是让规则可执行，不是沙箱",
    )

    @field_validator("metric")
    @classmethod
    def _check_metric(cls, v: str) -> str:
        parse_metric(v)  # 非法字段/方向在这里就炸，别等到查榜才发现
        return v


class BudgetDecl(BaseModel):
    """验证预算：这个游戏上，所有验证共享的额度。0 = 不限。

    runs        能开几次验证（在线对局）
    iterations  这些验证共享的迭代池；agent 在 POST /actions 里用 iters 上报
    per_action  单次决策上报上限，防一次吞掉整池
    """

    runs: int = Field(default=0, ge=0)
    iterations: int = Field(default=0, ge=0)
    per_action: int = Field(default=0, ge=0)


class BackendDecl(BaseModel):
    game_type: GameType = "interactive"
    default_entry: bool = Field(
        default=False,
        description="是否是平台的缺省入口游戏：客户端不传 game_slug 时用它。由游戏自己声明，"
        "平台不写死任何 slug；多个包都声明时取 slug 排序第一个并在启动日志告警",
    )
    players: Players = Players()
    teams: TeamsDecl | None = Field(
        default=None,
        description="组队局声明；None = 自由混战。声明后座位必须按 count 队、每队 size 人填 team",
    )
    coop: bool = Field(
        default=False,
        description="合作局：所有座位同一阵营、共用一个胜负（没有对手）。"
        "与 teams 互斥；必须是固定同桌（players.min == players.max ≥ 2）。"
        "结算按内核 result.outcome 给全体座位同胜同负，不互算 ELO；"
        "对局里空座可用内置基线补位当队友",
    )
    difficulty_stars: int = Field(ge=1, le=5, description="难度星级 1-5")
    time_limit_s: int = Field(ge=1, description="该挑战限定用时（秒）")
    kernel: str = Field(default="", description="内核类引用，module:Class，实现六方法契约；submit_eval 可为空")
    judge: str = Field(default="", description="评测函数引用 module:function；submit_eval 必填")
    eval: EvalDecl | None = None
    budget: BudgetDecl = BudgetDecl()
    default_config: dict = Field(default_factory=dict)
    actions: list[str] = Field(default_factory=lambda: ["SUBMIT"], min_length=1)
    builtins: list[BuiltinBot] = Field(default_factory=list)
    observation_schema: dict | None = None
    action_schema: dict | None = None
    agent_live: bool = Field(
        default=False,
        description="是否开放 agent 在线对战（submit-eval 之外的 interactive 通道）。"
        "默认关：轮数太多的游戏放出去只是烧 token，按游戏单独开。"
    )
    agent_live_prompt: str = Field(
        default="",
        description="包内 agent 在线对战接入提示词模板文件相对路径（如 agent-live-prompt.md）；"
        "仅 agent_live=true 时有意义，含 {{base_url}} 等占位符"
    )
    challenger_prompt: str = Field(
        description="包内挑战者接入提示词模板文件相对路径（如 challenger-prompt.md），必填；"
        "含 {{base_url}} 等占位符，平台下发时动态拼接连接信息后返回"
    )

    @model_validator(mode="after")
    def _check_protocol(self) -> "BackendDecl":
        if self.coop:
            if self.teams is not None:
                raise ValueError("coop（全员合作）与 teams（分队对抗）互斥，只能声明一个")
            if self.players.min != self.players.max or self.players.min < 2:
                raise ValueError(
                    f"合作局必须是固定同桌且至少 2 座：players 要写成 min==max 且 ≥2，"
                    f"收到 {self.players.min}..{self.players.max}"
                )
        if self.teams is not None:
            total = self.teams.count * self.teams.size
            if self.players.min != self.players.max:
                raise ValueError("组队局必须是固定桌：players.min 要等于 players.max")
            if total != self.players.min:
                raise ValueError(
                    f"teams 声明 {self.teams.count}×{self.teams.size}={total} 人，"
                    f"与 players（{self.players.min}..{self.players.max}）不一致"
                )
        if self.game_type in ("submit_eval", "exam"):
            if not self.judge:
                raise ValueError(f"{self.game_type} 必须声明 backend.judge（module:function）")
            if self.eval is None:
                raise ValueError(f"{self.game_type} 必须声明 backend.eval")
            if self.game_type == "exam" and self.eval.trial_quota != 0:
                raise ValueError(
                    "exam（试卷型）不开放试跑：eval.trial_quota 必须为 0，"
                    "要试跑请用 submit_eval"
                )
        elif not self.kernel:
            raise ValueError("interactive 游戏必须声明 backend.kernel")
        return self


# 平台认识的沙盘契约版本。游戏包声明的 contract 不在这里就跳过沙盘、回落 board。
SANDBOX_CONTRACTS = ("arena.sandbox@1",)
SANDBOX_CONTRACT_DEFAULT = SANDBOX_CONTRACTS[0]


class SandboxDecl(BaseModel):
    """游戏自带沙盘模块（平台只做容器，不 import 游戏代码）。

    entry   包内相对路径，如 sandbox/index.js；平台经
            GET /api/games/{slug}/sandbox/<path> 静态下发，前端动态 import
    contract 沙盘契约版本，不认识就回落 frontend.board
    assets  沙盘要用的静态资源（图/字体），相对包内路径，同一条静态路由下发
    """

    entry: str = Field(min_length=1, description="包内沙盘模块相对路径，如 sandbox/index.js")
    contract: str = Field(default=SANDBOX_CONTRACT_DEFAULT, description="沙盘契约版本，如 arena.sandbox@1")
    assets: list[str] = Field(default_factory=list, description="沙盘静态资源相对路径，可空")

    @field_validator("entry", "assets")
    @classmethod
    def _no_escape(cls, v):
        items = v if isinstance(v, list) else [v]
        for item in items:
            if not item:
                raise ValueError("沙盘路径不能为空")
            p = item.replace("\\", "/")
            if p.startswith("/") or ".." in p.split("/"):
                raise ValueError(f"沙盘路径不许跳出包目录: {item}")
        return v


class ChatSlots(BaseModel):
    """局内聊天通道声明。team 通道需要 backend.teams，否则自动关闭。

    缺省三通道全开 = 存量行为（私聊要求双方都在座）；游戏想收窄再显式关。
    """

    public: bool = True
    team: bool = True
    direct: bool = True


class SlotsDecl(BaseModel):
    """本游戏用到哪些平台插槽。None 的项按 backend 推导，写了的以声明为准。

    平台=空房子：插槽是房间，游戏只声明住哪几间，房子里摆什么归游戏自己。
    """

    lobby: bool | None = None
    live: bool | None = None
    seats: Literal["ffa", "team"] | None = None
    chat: ChatSlots | None = None
    spectate: bool | None = None
    replay: bool | None = None
    sandbox: bool | None = None
    cast: bool | None = None


class FrontendDecl(BaseModel):
    cover: str = ""  # 相对包内主图路径或资源 key
    tagline: str = ""
    colors: dict = Field(default_factory=dict)
    board: str = ""  # 棋盘渲染类型：grid2d / linear / ...（仅在没提供 sandbox 时作为回落）
    sandbox: "SandboxDecl | None" = Field(
        default=None,
        description="游戏自带的沙盘模块（推荐）。声明后平台按 arena.sandbox@1 契约动态加载，"
        "board 退化为回落渲染器",
    )
    slots: "SlotsDecl | None" = Field(
        default=None,
        description="声明本游戏用到哪些平台插槽（大厅/实时房/聊天/观战/回放）。缺省按 backend 推导",
    )
    viewer: str = ""  # 渲染器契约版本，如 "grid2d@1"，供前端兼容判断
    category: str = Field(
        default="other",
        description="玩法分类，供游戏库分组与筛选。约定值：card 卡牌 / board 棋类 / "
        "grid 实时网格 / algo 算法 / other 其他；自定义值前端原样展示，不报错",
    )
    tags: list[str] = Field(default_factory=list, description="附加标签（如 三人 / 实时 / 单挑），纯展示")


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

    @model_validator(mode="after")
    def _check_slots(self) -> "GameManifest":
        """插槽声明要与协议自洽：评测型没有实时房，别声明开。

        实测型（submit_eval）的「对局」是一次性判卷，没有 tick 循环、没有观众、没有局内聊天，
        声明成 true 只会让前端把不存在的面板挂出来。反过来，交互型必须给出渲染入口
        （board 或 sandbox 至少一个），否则前端无处落子。
        """
        s = self.frontend.slots
        if self.backend.game_type in ("submit_eval", "exam"):
            if s is not None:
                opened = [k for k in ("lobby", "live", "spectate") if getattr(s, k) is True]
                if opened:
                    raise ValueError(
                        f"{self.backend.game_type} 不能开插槽 {opened}（评测型没有实时对局/大厅/观战）"
                    )
                if s.chat is not None and (s.chat.public or s.chat.team or s.chat.direct):
                    raise ValueError(f"{self.backend.game_type} 不能开聊天通道（没有局）")
        else:
            board = (self.frontend.board or "").strip()
            if board in ("", "none") and self.frontend.sandbox is None:
                raise ValueError("interactive 游戏必须有 frontend.board 或 frontend.sandbox（否则前端无处渲染）")
        return self
