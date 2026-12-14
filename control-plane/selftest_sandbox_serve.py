"""T20-1 沙盘下发自检：manifest 放行 + /api/games/{slug}/sandbox 静态下发。

跑法：python control-plane/selftest_sandbox_serve.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

import selftest_clean

selftest_clean.auto()

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from control_plane.main import app  # noqa: E402

FAILS: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    print(("  OK   " if cond else "  FAIL ") + name + (f"  <- {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main() -> int:
    global _root_env
    games_root = Path(__file__).resolve().parent.parent / "games"

    # 造一个带沙盘的临时包，别污染真 games/
    tmp = Path(tempfile.mkdtemp(prefix="arena_sandbox_"))
    pkg = tmp / "demo-sandbox"
    (pkg / "sandbox").mkdir(parents=True)
    (pkg / "sandbox" / "index.js").write_text("export const contract='arena.sandbox@1'\n", encoding="utf-8")
    (pkg / "sandbox" / "skin.css").write_text(".x{color:red}", encoding="utf-8")
    (pkg / "assets").mkdir()
    (pkg / "assets" / "cover.svg").write_text("<svg/>", encoding="utf-8")
    (pkg / "manifest.json").write_text(
        json.dumps(
            {
                "slug": "demo-sandbox",
                "name": "沙盘样例",
                "backend": {
                    "players": {"min": 2, "max": 2},
                    "difficulty_stars": 1,
                    "time_limit_s": 60,
                    "kernel": "engine:DemoKernel",
                    "challenger_prompt": "challenger-prompt.md",
                    "builtins": [{"id": "demo_random", "level": "easy", "label": "随机", "handler": "bots:tier0_random"}],
                },
                "frontend": {
                    "cover": "assets/cover.svg",
                    "board": "grid2d",
                    "sandbox": {"entry": "sandbox/index.js", "contract": "arena.sandbox@1", "assets": ["sandbox/skin.css"]},
                    "slots": {"chat": {"public": True, "team": True, "direct": True}},
                },
            }
        ),
        encoding="utf-8",
    )

    import os

    from control_plane.plugins import registry

    old_env = os.environ.get("ARENA_GAMES_ROOT")
    os.environ["ARENA_GAMES_ROOT"] = str(tmp)
    registry.reload()
    try:
        with TestClient(app) as c:
            print("\n[1] descriptor 带 sandbox/slots")
            r = c.get("/api/games/demo-sandbox")
            check("200", r.status_code == 200, str(r.status_code))
            fe = (r.json().get("game") or {}).get("frontend") or {}
            sb = fe.get("sandbox") or {}
            check("sandbox.entry", sb.get("entry") == "sandbox/index.js", str(sb))
            check("sandbox.contract", sb.get("contract") == "arena.sandbox@1", str(sb))
            check("sandbox.url 指向静态路由", sb.get("url") == "/api/games/demo-sandbox/sandbox/sandbox/index.js", str(sb.get("url")))
            slots = fe.get("slots") or {}
            check("slots 推导：interactive → live/spectate/replay", all(slots.get(k) for k in ("lobby", "live", "spectate", "replay")), str(slots))
            check("slots.seats 无 teams → ffa", slots.get("seats") == "ffa", str(slots.get("seats")))
            check("slots.chat 允许私聊（显式声明）", slots.get("chat", {}).get("direct") is True, str(slots.get("chat")))

            print("\n[2] 静态下发：Content-Type / no-cache")
            r = c.get("/api/games/demo-sandbox/sandbox/sandbox/index.js")
            check("js 200", r.status_code == 200, str(r.status_code))
            check("js → text/javascript", "text/javascript" in (r.headers.get("content-type") or ""), r.headers.get("content-type"))
            check("no-cache", "no-cache" in (r.headers.get("cache-control") or ""), r.headers.get("cache-control"))
            r = c.get("/api/games/demo-sandbox/sandbox/sandbox/skin.css")
            check("css → text/css", "text/css" in (r.headers.get("content-type") or ""), r.headers.get("content-type"))

            print("\n[3] 越权与缺失")
            r = c.get("/api/games/demo-sandbox/sandbox/../manifest.json")
            check("../ 越权不是 200", r.status_code != 200, str(r.status_code))
            r = c.get("/api/games/demo-sandbox/sandbox/%2e%2e%2fmanifest.json")
            check("%2e%2e 编码越权不为 200", r.status_code != 200, str(r.status_code))
            r = c.get("/api/games/demo-sandbox/sandbox/sandbox/nope.js")
            check("不存在 404", r.status_code == 404, str(r.status_code))

            print("\n[4] 契约不认识 → 当没有沙盘，回落 board")
            bad = tmp / "bad-contract"
            (bad / "sandbox").mkdir(parents=True)
            (bad / "sandbox" / "index.js").write_text("export const contract='x'\n", encoding="utf-8")
            data = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
            data["slug"] = "bad-contract"
            data["frontend"]["sandbox"]["contract"] = "arena.sandbox@9"
            (bad / "manifest.json").write_text(json.dumps(data), encoding="utf-8")
            registry.reload()
            r = c.get("/api/games/bad-contract")
            fe = (r.json().get("game") or {}).get("frontend") or {}
            check("坏契约 → sandbox 为空", fe.get("sandbox") is None, str(fe.get("sandbox")))
            check("坏契约 → board 仍在", fe.get("board") == "grid2d", str(fe.get("board")))
            r = c.get("/api/games/bad-contract/sandbox/sandbox/index.js")
            check("坏契约 → 沙盘文件不可达", r.status_code == 404, str(r.status_code))

        print("\n[5] 存量游戏不受影响")
        os.environ["ARENA_GAMES_ROOT"] = str(games_root)
        registry.reload()
        with TestClient(app) as c:
            r = c.get("/api/games/lane-clash")
            fe = (r.json().get("game") or {}).get("frontend") or {}
            # lane-clash 是沙盘试点包（TASK-105）：有沙盘就验结构，没有也不该崩
            sb = fe.get("sandbox")
            check("lane-clash 沙盘声明合法或为 null",
                  sb is None or bool(sb.get("entry") and sb.get("url") and sb.get("contract")),
                  str(sb))
            check("lane-clash board 原样", fe.get("board") == "lane", str(fe.get("board")))
            r = c.get("/api/games/gomoku")
            gfe = (r.json().get("game") or {}).get("frontend") or {}
            # TASK-112 后 5 个交互游戏都自带沙盘，gomoku 不再是空态样本；空态改用评测类（palindrome 只有 chat 插槽）
            check("gomoku 有 sandbox（TASK-112 后自带）", bool(gfe.get("sandbox")), str(gfe.get("sandbox")))
            check("gomoku board 原样", gfe.get("board") == "gomoku", str(gfe.get("board")))
            r = c.get("/api/games/palindrome")
            pfe = (r.json().get("game") or {}).get("frontend") or {}
            check("评价类无 sandbox → null", pfe.get("sandbox") is None, str(pfe.get("sandbox")))
            slots = fe.get("slots") or {}
            check("lane-clash 有 teams → seats=team", slots.get("seats") == "team", str(slots.get("seats")))
            check("lane-clash chat.team 打开", slots.get("chat", {}).get("team") is True, str(slots.get("chat")))
            check("lane-clash chat.direct 默认开（存量行为）", slots.get("chat", {}).get("direct") is True, str(slots.get("chat")))
            r = c.get("/api/games")
            check("清单接口仍 200 且含 lane-clash", r.status_code == 200 and any(g["slug"] == "lane-clash" for g in r.json()["games"]), str(r.status_code))
    finally:
        if old_env is None:
            os.environ.pop("ARENA_GAMES_ROOT", None)
        else:
            os.environ["ARENA_GAMES_ROOT"] = old_env
        registry.reload()

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)}: " + "; ".join(FAILS))
        return 1
    print("ALL GREEN")
    return 0


if __name__ == "__main__":
    sys.exit(main())
