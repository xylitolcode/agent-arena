"""薄内核契约：所有游戏必须实现的最小集（见 docs/guides/09）。

state 类型由各游戏自定义，契约只约束六个方法的签名。

组队局（多打多）不新增方法，也不改 init 签名：
  - 平台把队伍编成放进 `config["teams"]`，形如 ["0","0","1","1"]，
    下标 = 座位号，值 = 队标签（按 str 归一）；自由混战时这个键不出现。
  - result() 仍返回每座 scores；需要「最后一队获胜」这类非比分胜负时，
    可额外返回 winner_team（与 config["teams"] 里的标签一致）。
"""
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class GameKernel(Protocol):
    def init(self, seed: int, config: dict, seats: int) -> Any:
        """开局：按 seed/config/seats 生成初始状态。"""
        ...

    def observe(self, state: Any, seat: int) -> dict:
        """按座位裁剪的可见状态（fog-of-war 下只见局部）。"""
        ...

    def step(self, state: Any, actions: list[dict]) -> Any:
        """推进一回合，返回新状态（交互型）。"""
        ...

    def result(self, state: Any) -> dict:
        """结算：{scores, outcome}。"""
        ...

    def is_terminal(self, state: Any) -> bool:
        """是否终局。"""
        ...

    def hash(self, state: Any) -> str:
        """状态指纹，用于回放可复现校验。"""
        ...
