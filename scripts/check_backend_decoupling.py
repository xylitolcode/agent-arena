#!/usr/bin/env python
"""后端解耦检查：平台层不许认识具体游戏。

规则（对应 GAME-DEV.md「平台插槽与沙盘归属（硬约束）」与前端 check_platform_decoupling.py）：

  B1  SLUG     平台代码里出现某个游戏的 slug 字面量（slug 表从 games/ 目录名动态取）
  B2  IMPORT   `from baseline_bots import ...` / `from arena_engine import <游戏级类>`；
               协议层的 `from arena_engine.kernel import ...` 是允许的
  B3  DEFAULT  `game_slug: str = "<slug>"` 之类把某个游戏写死成默认值
  B4  BRANCH   `if xxx == "<slug>"` / `if game_slug != "<slug>"` 按游戏名分支
  B5  BOTS     直接引用进程内内置档位表 `BOTS`（平台替某个游戏留后门）

扫描范围：control-plane/src/control_plane（平台内核）。games/ 是租客，不扫。
行内豁免：`# platform-decoupling-ok: 理由`。

用法：
  python scripts/check_backend_decoupling.py            # 有违规退出码 1
  python scripts/check_backend_decoupling.py --report   # 只报告不失败
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLATFORM_DIR = ROOT / "control-plane" / "src" / "control_plane"
GAMES_DIR = ROOT / "games"
EXEMPT = "platform-decoupling-ok"

# 协议层豁免：内核基类、运行器、传输协议这些是平台自己的东西
ALLOWED_ENGINE_IMPORTS = {"kernel", "base", "protocol", "actions", "errors"}


def game_slugs() -> list[str]:
    if not GAMES_DIR.is_dir():
        return []
    return sorted(p.name for p in GAMES_DIR.iterdir() if p.is_dir() and not p.name.startswith("."))


def build_rules(slugs: list[str]):
    slug_alt = "|".join(re.escape(s) for s in slugs) if slugs else r"(?!x)x"
    return [
        ("B1", "SLUG", re.compile(rf'["\']({slug_alt})["\']')),
        ("B2", "IMPORT", re.compile(r"^\s*from\s+(baseline_bots)\s+import")),
        ("B2", "IMPORT", re.compile(rf"^\s*from\s+arena_engine\s+import\s+.*\b(GridFood)\b")),
        ("B3", "DEFAULT", re.compile(rf'(game_slug|game)\s*:\s*(str|Mapped\[str\])\s*=\s*["\']({slug_alt})["\']')),
        ("B4", "BRANCH", re.compile(rf'==\s*["\']({slug_alt})["\']')),
        ("B5", "BOTS", re.compile(r"\bBOTS\b")),
    ]


def scan() -> list[tuple[str, str, str, int, str]]:
    slugs = game_slugs()
    rules = build_rules(slugs)
    hits: list[tuple[str, str, str, int, str]] = []
    if not PLATFORM_DIR.is_dir():
        return hits
    for path in sorted(PLATFORM_DIR.rglob("*.py")):
        rel = path.relative_to(ROOT).as_posix()
        for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = raw
            if EXEMPT in line:
                continue
            code = line.split("#", 1)[0]
            if not code.strip():
                continue
            for rule_id, kind, pattern in rules:
                if kind == "IMPORT" and "arena_engine" in code:
                    m = re.match(r"\s*from\s+arena_engine\.(\w+)\s+import", code)
                    if m and m.group(1) in ALLOWED_ENGINE_IMPORTS:
                        continue
                if pattern.search(code):
                    hits.append((rule_id, kind, rel, lineno, line.strip()))
                    break
    return hits


def main() -> int:
    ap = argparse.ArgumentParser(description="后端平台层与游戏包解耦检查")
    ap.add_argument("--report", action="store_true", help="只报告，不因违规失败")
    args = ap.parse_args()

    slugs = game_slugs()
    hits = scan()
    print(f"扫描 {PLATFORM_DIR.relative_to(ROOT).as_posix()}；已知游戏包 {len(slugs)} 个，"
          f"文件 {len(list(PLATFORM_DIR.rglob('*.py')))} 个")
    if not hits:
        print("OK 平台层干净：没有游戏 slug / 游戏级 import / 写死默认 / 按游戏分支 / BOTS 后门")
        return 0
    by_kind: dict[str, list] = {}
    for h in hits:
        by_kind.setdefault(f"{h[0]} {h[1]}", []).append(h)
    for kind, items in sorted(by_kind.items()):
        print(f"\n[{kind}] {len(items)} 处")
        for _rid, _k, rel, lineno, text in items:
            print(f"  {rel}:{lineno}  {text[:140]}")
    print(f"\n合计 {len(hits)} 处违规。修法见 GAME-DEV.md「平台插槽与沙盘归属」——"
          f"游戏知识归游戏包，平台只认 manifest 与插槽协议。")
    return 0 if args.report else 1


if __name__ == "__main__":
    sys.exit(main())
