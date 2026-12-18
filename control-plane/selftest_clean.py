"""自检收尸：把 `test-official*` 名下的 bot / 榜单行 / 对局 / 提交全删掉。

自检直接打真实库，跑一次就在榜单上留一行灰。规矩是「游戏自测统一用
test-official」（见根目录 GAME-DEV.md）。各 selftest 脚本开头 import 本模块
并调用 `auto()`，进程退出时（含断言失败）自动收一遍；这条兜底比每个脚本
自己写清理可靠得多。

    import selftest_clean
    selftest_clean.auto()

也可以手动跑一次性清理：

    python selftest_clean.py            # 只看
    python selftest_clean.py --apply    # 真删
"""
from __future__ import annotations

import atexit
import sys

import psycopg

DSN = "postgresql://postgres@127.0.0.1:5432/postgres"
AGENT_LIKE = "test-official%"
OWN = "any(string_to_array(%s, ','))"
# 1.0 三级身份：自测 agent 软件名下的全部 principal(owner_id)
OWN_MATCH = f"owner_id = {OWN}"
TABLES = ("eval_submissions", "live_sessions", "agent_bots", "agent_tokens",
          "agent_budget", "verify_budget", "agent_matches",
          "feedback_comments", "feedback_tickets")


def _owners(conn) -> str:
    rows = conn.execute(
        "select p.owner_id from agent_principals p "
        "join agent_apps a on p.app_id = a.id where a.name like %s",
        (AGENT_LIKE,),
    ).fetchall()
    return ",".join(r[0].decode() if isinstance(r[0], bytes) else r[0] for r in rows)


def wipe(apply: bool = True, quiet: bool = True) -> dict:
    """删掉自测身份名下的一切痕迹。返回各表删除行数。"""
    with psycopg.connect(DSN) as conn:
        conn.execute("set client_encoding to 'SQL_ASCII'")
        owners = _owners(conn) or "u_none"
        stats: dict[str, int] = {}
        with conn.transaction():
            conn.execute("delete from live_seats where session_id in "
                         f"(select session_id from live_sessions where {OWN_MATCH})", (owners,))
            cur = conn.execute(
                "delete from ladder_entries where bot_name in "
                f"(select bot_id from agent_bots where {OWN_MATCH}) "
                f"or bot_name in (select owner_id from agent_principals "
                f"join agent_apps a on agent_principals.app_id=a.id where a.name like %s)",
                (owners, AGENT_LIKE))
            stats["ladder_entries"] = cur.rowcount
            for table in TABLES:
                cur = conn.execute(f"delete from {table} where {OWN_MATCH}", (owners,))
                stats[table] = cur.rowcount
        if not quiet and any(stats.values()):
            print("  收尸:", {k: v for k, v in stats.items() if v})
        return stats


def auto() -> None:
    """进程退出时自动收尸（断言失败也收）。"""
    atexit.register(lambda: wipe(quiet=True))


if __name__ == "__main__":
    if "--apply" in sys.argv:
        print(wipe(quiet=False))
    else:
        with psycopg.connect(DSN) as conn:
            conn.execute("set client_encoding to 'SQL_ASCII'")
            print("owner:", _owners(conn) or "—")
            for table in ("agent_bots", "eval_submissions", "agent_matches"):
                n = conn.execute(f"select count(*) from {table} where {OWN_MATCH}",
                                  (_owners(conn),)).fetchone()[0]
                print(f"  {table}: {n}")
        print("dry-run：加 --apply 才删")
