#!/usr/bin/env python
"""游戏包元数据体检（13 个存量包 + 以后的新包都跑这条）。

检的是「manifest 说的」和「包里真实有的」是否对得上，以及协议与插槽声明是否自相矛盾：

  E1 清单过不了 schema（pydantic 校验失败）
  E2 backend.kernel / judge 引用解析不到（module:attr）
  E3 builtins[].handler 解析不到
  E4 challenger_prompt / agent_live_prompt 文件不存在或为空
  E5 agent_live=true 但没有 agent_live_prompt
  E6 actions 里有 action_schema.enum 之外的值
  E7 observation_schema.required 里有 properties 里没有的键
  E8 submit_eval 却声明了 lobby/live/spectate/chat 任一通道
  E9 interactive 既没 board 也没 sandbox（前端无处渲染）
  E10 sandbox 的 entry 文件不存在 / contract 不在白名单
  E11 submit_eval 缺 problem.md 或 eval.tests 目录
  E12 builtins[].id 重复 / 没有任何 is_default（后者只告警）
  E13 提示词里混入平台接口内容（base_url、/api/ 路径、Bearer、curl、越界占位符）
  E14 exam 的 challenger_prompt 里带了题相关内容（满分/单选/多选/题量/每题分值…）

用法：
  python scripts/check_game_meta.py            # 有 E 级问题退 1
  python scripts/check_game_meta.py --report   # 只报告
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAMES = ROOT / "games"
CP_SRC = ROOT / "control-plane" / "src"

sys.path.insert(0, str(CP_SRC))

SANDBOX_CONTRACTS = ("arena.sandbox@1",)


def _probe(kind: str, ref: str, slug: str) -> tuple[bool, str]:
    """用平台自己的加载器解析引用：kernel:Class / handler|judge:function。"""
    from control_plane.plugins import kernel_loader

    if not ref:
        return False, "引用为空"
    try:
        if kind == "kernel":
            kernel_loader.load_kernel(ref, slug)
        else:
            kernel_loader.load_builtin_handler(ref, slug)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {e}"
    return True, ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()

    from control_plane.plugins.manifest import GameManifest  # noqa: E402
    from control_plane.plugins import registry  # noqa: E402

    errors: list[str] = []
    warns: list[str] = []
    checked = 0

    for mf in sorted(GAMES.glob("*/manifest.json")):
        pkg = mf.parent
        slug = pkg.name
        checked += 1
        try:
            raw = json.loads(mf.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            errors.append(f"E1 {slug}: manifest.json 不是合法 JSON：{e}")
            continue
        if raw.get("slug") != slug:
            errors.append(f"E1 {slug}: manifest.slug={raw.get('slug')!r} 与目录名不一致")
        try:
            m = GameManifest(**raw)
        except Exception as e:  # noqa: BLE001
            errors.append(f"E1 {slug}: schema 校验失败：{str(e).splitlines()[0]}")
            continue

        b, f = m.backend, m.frontend

        # E2/E3 引用可解析（走平台自己的加载器，不在检查器里另造一套）
        if b.game_type == "interactive":
            ok, why = _probe("kernel", b.kernel, slug)
            if not ok:
                errors.append(f"E2 {slug}: kernel {b.kernel!r} {why}")
        if b.game_type == "submit_eval":
            ok, why = _probe("handler", b.judge, slug)
            if not ok:
                errors.append(f"E2 {slug}: judge {b.judge!r} {why}")
        for bot in b.builtins:
            if not bot.handler:
                warns.append(f"E3 {slug}: 内置 bot {bot.id} 没有 handler（占位可接受）")
                continue
            ok, why = _probe("handler", bot.handler, slug)
            if not ok:
                errors.append(f"E3 {slug}: builtin {bot.id} handler {bot.handler!r} {why}")

        # E4/E5 提示词
        cp = pkg / b.challenger_prompt if b.challenger_prompt else None
        if not cp or not cp.is_file() or cp.stat().st_size < 50:
            errors.append(f"E4 {slug}: challenger_prompt {b.challenger_prompt!r} 缺失或过短")
        if b.agent_live:
            if not b.agent_live_prompt:
                errors.append(f"E5 {slug}: agent_live=true 但没声明 agent_live_prompt")
            else:
                lp = pkg / b.agent_live_prompt
                if not lp.is_file() or lp.stat().st_size < 50:
                    errors.append(f"E4 {slug}: agent_live_prompt {b.agent_live_prompt!r} 缺失或过短")

        # E13 提示词只讲游戏：连接信息、端点、提交/试玩/榜单流程由平台的
        # services/agent_prompt.py 在渲染时注入。游戏包里出现接口痕迹即越界，
        # 占位符也只允许 GAME_SLOTS（与 agent_prompt.GAME_SLOT_KEYS 同步）。
        game_slots = {
            "game_name", "game_slug", "difficulty_stars", "time_limit_s",
            "players_min", "players_max", "default_baseline", "builtins",
        }
        platform_traces = ("{{base_url}}", "/api/", "Authorization:", "Bearer ", "curl ")
        prompt_files = [("challenger_prompt", cp)]
        if b.agent_live and b.agent_live_prompt:
            prompt_files.append(("agent_live_prompt", pkg / b.agent_live_prompt))
        for label, pf in prompt_files:
            if not pf or not pf.is_file():
                continue
            text = pf.read_text(encoding="utf-8")
            hit = {t for t in platform_traces if t in text}
            hit |= {m for m in re.findall(r"\{\{([a-z0-9_]+)\}\}", text) if m not in game_slots}
            if hit:
                errors.append(
                    f"E13 {slug}: {label} 混入平台接口内容 {sorted(hit)}"
                    "（游戏包只讲游戏，连接信息由平台段注入）"
                )

        # E14 试卷型铁律：初始提示词不许带题。challenger_prompt 是 agent 动手前看到的东西，
        # 里面出现题干口径（题量/题型/分值/满分）就等于提前把卷子递过去，还绕过了取卷计时。
        # 题的细节一律只许待在 eval.statement（problem.md）里。
        if b.game_type == "exam" and cp and cp.is_file():
            text = cp.read_text(encoding="utf-8")
            leaks = [
                kw for kw in (
                    "满分", "单选", "多选", "每题", "题量", "题库", "题数", "points",
                    "得分/总分", "statement",
                )
                if kw in text
            ]
            if leaks:
                errors.append(
                    f"E14 {slug}: exam 的 challenger_prompt 出现题相关内容 {sorted(leaks)}"
                    "（初始提示词只讲规则，题目信息留给取卷）"
                )

        # E6 动作与 schema 对齐
        enum = ((b.action_schema or {}).get("properties", {}).get("action", {}) or {}).get("enum") or []
        if enum:
            extra = [a for a in b.actions if a not in enum]
            if extra:
                errors.append(f"E6 {slug}: actions 有 action_schema.enum 之外的值：{extra}")

        # E7 observation.required 与 properties 对齐
        obs = b.observation_schema or {}
        props = set((obs.get("properties") or {}).keys())
        missing = [k for k in (obs.get("required") or []) if k not in props]
        if missing:
            errors.append(f"E7 {slug}: observation.required 里的 {missing} 不在 properties")

        # E8/E9 协议与插槽
        s = f.slots
        if b.game_type == "submit_eval":
            if s is not None:
                opened = [k for k in ("lobby", "live", "spectate") if getattr(s, k) is True]
                if opened:
                    errors.append(f"E8 {slug}: submit_eval 却开了插槽 {opened}")
                if s.chat is not None and (s.chat.public or s.chat.team or s.chat.direct):
                    errors.append(f"E8 {slug}: submit_eval 却开了聊天通道")
            if f.board and f.board != "none":
                warns.append(f"E8 {slug}: submit_eval 的 frontend.board={f.board!r}（建议 none）")
        else:
            if not f.board and f.sandbox is None:
                errors.append(f"E9 {slug}: interactive 既没 board 也没 sandbox，前端无处渲染")
            if s is None:
                warns.append(f"E9 {slug}: 没显式声明 frontend.slots（走推导，能跑但不利于审阅）")

        # E10 沙盘
        if f.sandbox is not None:
            if f.sandbox.contract not in SANDBOX_CONTRACTS:
                errors.append(f"E10 {slug}: sandbox.contract={f.sandbox.contract!r} 不在白名单")
            entry = pkg / f.sandbox.entry
            if not entry.is_file():
                errors.append(f"E10 {slug}: sandbox.entry {f.sandbox.entry!r} 文件不存在")
            for a in f.sandbox.assets:
                if not (pkg / a).is_file():
                    errors.append(f"E10 {slug}: sandbox.assets {a!r} 文件不存在")

        # E11 评测题面与用例
        if b.game_type == "submit_eval" and b.eval is not None:
            if not (pkg / b.eval.statement).is_file():
                errors.append(f"E11 {slug}: 题面 {b.eval.statement!r} 不存在")
            if not (pkg / b.eval.tests).is_dir():
                errors.append(f"E11 {slug}: 隐藏用例目录 {b.eval.tests!r} 不存在")
            if not (pkg / b.eval.entrypoint).is_file():
                warns.append(f"E11 {slug}: eval.entrypoint {b.eval.entrypoint!r} 无参考文件（正常，提交时才有）")

        # E12 builtins 唯一性 / 默认档
        ids = [x.id for x in b.builtins]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            errors.append(f"E12 {slug}: builtins id 重复 {sorted(dup)}")
        if b.game_type == "interactive" and b.builtins and not any(x.is_default for x in b.builtins):
            warns.append(f"E12 {slug}: 内置 bot 没有 is_default，前端得自己挑第一个")

    # 扫描器视角：能不能真的加载进来
    loaded = registry.reload()
    skipped = [p.name for p in GAMES.iterdir() if p.is_dir() and p.name not in loaded]
    for s in skipped:
        errors.append(f"E1 {s}: 扫描器跳过了这个包（见启动日志）")

    for w in warns:
        print("WARN " + w)
    for e in errors:
        print("ERR  " + e)
    print()
    print(f"体检 {checked} 个包 / 扫描器加载 {len(loaded)} 个：错误 {len(errors)}，告警 {len(warns)}")
    if errors and not args.report:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
