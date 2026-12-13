"""T4-1 自检：ELO 公式 + 建表 + 对局后 rating/战绩更新。

`uv run python selftest_elo.py`（在 control-plane/ 下）
"""
from control_plane.models import elo
from control_plane.models.db import init_db
from control_plane.services.ladder import apply_result, leaderboard
import uuid

def main() -> None:
    # ELO 纯函数校验：同分时期望 0.5；胜者加分、负者减分
    assert abs(elo.expected_score(1600, 1600) - 0.5) < 1e-9
    na, nb = elo.update(1600, 1600, 1.0)
    assert na > 1600 and nb < 1600, (na, nb)
    # 平局：rating 不变（同分）
    da, db = elo.update(1600, 1600, 0.5)
    assert da == 1600 and db == 1600

    init_db()

    # 用唯一后缀 + 独立测试榜隔离，避免重复跑污染
    tag = uuid.uuid4().hex[:6]
    A, B = f"stA_{tag}", f"stB_{tag}"
    L = "selftest_ladder"
    r1 = apply_result(A, B, 1.0, L)
    assert r1["bot_a"]["rating"] > 1600 and r1["bot_b"]["rating"] < 1600
    assert r1["bot_a"]["wins"] == 1 and r1["bot_b"]["losses"] == 1
    assert r1["bot_a"]["played"] == 1

    # 再打一局 A 再胜，战绩累计到 2 场
    r2 = apply_result(A, B, 1.0, L)
    assert r2["bot_a"]["played"] == 2 and r2["bot_a"]["wins"] == 2
    assert r2["bot_b"]["played"] == 2 and r2["bot_b"]["losses"] == 2

    board = [e for e in leaderboard(L) if e["bot_name"] in (A, B)]
    assert board[0]["bot_name"] == A
    print("leaderboard:", [(b["bot_name"], b["rating"], b["played"]) for b in board])
    print("OK: ELO 公式正确，建表成功，rating 与战绩累计更新")


if __name__ == "__main__":
    main()
