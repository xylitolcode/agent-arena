"""T14-1/2/3 自检：插件清单扫描注册、元数据下发、容错。

`uv run python selftest_plugins.py`（在 control-plane/ 下）
"""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from control_plane.main import app
from control_plane.models.db import init_db
from control_plane.plugins import registry, kernel_loader

init_db()
client = TestClient(app)


def main() -> None:
    registry.reload()

    # grid-forage 被扫描注册，带难度星级/限时/前端主图/动作
    g = registry.get_game("grid-forage")
    assert g is not None, "grid-forage 未被扫描"
    assert g["difficulty_stars"] == 3
    assert g["time_limit_s"] == 1800
    assert g["actions"] == ["N", "S", "E", "W", "STAY"]
    assert g["frontend"]["cover"] == "assets/cover.svg"
    assert g["frontend"]["board"] == "grid2d"

    # 内置 bot 按 easy/medium/hard
    opp = {o["name"]: o["difficulty"] for o in registry.list_opponents("grid-forage")}
    assert opp == {"tier0_random": "easy", "tier1_rule": "medium", "tier2_heuristic": "hard"}, opp
    assert registry.get_game("no-such-game") is None

    # HTTP：/api/games 带星级/限时/主图，/api/opponents 带 level
    rg = client.get("/api/games").json()["games"]
    gf = next(x for x in rg if x["slug"] == "grid-forage")
    assert gf["difficulty_stars"] == 3 and gf["time_limit_s"] == 1800
    assert gf["frontend"]["cover"] == "assets/cover.svg"
    ro = client.get("/api/opponents?game=grid-forage").json()["opponents"]
    assert {o["name"]: o["difficulty"] for o in ro} == opp

    # cover 静态下发 200，viewer 版本号随 frontend 下发
    cv = client.get("/api/games/grid-forage/cover")
    assert cv.status_code == 200, cv.status_code
    assert gf["frontend"]["viewer"] == "grid2d@1"
    assert client.get("/api/games/nope/cover").status_code == 404

    # 挑战者提示词：模板读取 + 占位符动态替换，无残留；未知 slug 404
    pr = client.get("/api/agent/games/grid-forage/challenger-prompt")
    assert pr.status_code == 200, pr.status_code
    prompt = pr.json()["prompt"]
    assert "{{" not in prompt, "提示词残留未替换占位符"
    assert "/api/agent/register" in prompt
    assert "tier0_random" in prompt
    assert client.get("/api/agent/games/nope/challenger-prompt").status_code == 404

    # capabilities 同步动作空间与内置对手
    cap = client.get("/api/agent/capabilities").json()["games"]
    cg = next(x for x in cap if x["slug"] == "grid-forage")
    assert cg["actions"]["values"] == ["N", "S", "E", "W", "STAY"]
    assert cg["baseline_opponents"] == ["tier0_random", "tier1_rule", "tier2_heuristic"]
    assert cg["difficulty_stars"] == 3
    # agent_live 只对德州开：capabilities 里只有它带 live 块，其余 agent_live=false 且无 live
    assert cg["agent_live"] is False and cg["live"] is None
    ct = next(x for x in cap if x["slug"] == "texas-holdem")
    assert ct["agent_live"] is True and ct["live"]["prompt_url"] == "/api/agent/games/texas-holdem/live-prompt"

    # 在线对战提示词：只有 agent_live 的游戏有，占位符全替换；未开放的游戏 404
    lp = client.get("/api/agent/games/texas-holdem/live-prompt")
    assert lp.status_code == 200, lp.status_code
    lpt = lp.json()["prompt"]
    assert "{{" not in lpt, "在线提示词残留未替换占位符"
    assert "/api/agent/live/sessions" in lpt and "private.hole" in lpt
    assert client.get("/api/agent/games/gomoku/live-prompt").status_code == 404

    # K1：内核 manifest 驱动——纯反射，配置来自 manifest，未知游戏直接失败（不再回退某个内置游戏）
    game, cfg = kernel_loader.load_game("grid-forage")
    assert type(game).__name__ == "GridFood", type(game).__name__
    assert cfg["size"] == 8 and cfg["max_ticks"] == 200 and cfg["food"] == 16
    assert cfg["game_version"] == "1.0.0"
    m = registry.get_manifest("grid-forage")
    # 包内模块 engine.py：必须带 slug 才解析得到（load_kernel 单参只走已安装包）
    direct = kernel_loader.load_kernel(m.backend.kernel, "grid-forage")
    assert type(direct).__name__ == "GridFood"
    try:
        kernel_loader.load_game("no-such-game")
        raise AssertionError("未知游戏应抛 LookupError，不许回退")
    except LookupError:
        pass
    # 协议层仍可直连：引擎包只剩基类（Protocol 不能实例化，只能验解析到类）
    import arena_engine
    assert arena_engine.GameKernel.__name__ == "GameKernel"
    assert not hasattr(arena_engine, "GridFood"), "引擎包不该再带任何具体游戏"

    # K2：builtins.handler（module:function）反射绑定到包内 bots.py；没有 BOTS 后门
    from control_plane.services.agent_match import _resolve_builtin
    for b in m.backend.builtins:
        assert kernel_loader.load_builtin_handler(b.handler, "grid-forage") is not None, b.id
    assert _resolve_builtin("tier1_rule", "grid-forage") is not None
    assert _resolve_builtin("ghost", "grid-forage") is None, "未知 id 应返回 None"
    assert _resolve_builtin("tier0_random", None) is None, "无 slug 不给猜"
    try:
        kernel_loader.load_builtin_handler("badref")
        raise AssertionError("非法 handler 格式应抛 ValueError")
    except ValueError:
        pass

    # 容错：塞一个非法清单，扫描跳过不崩，合法包仍在；
    # 缺必填 challenger_prompt 的合法 JSON 包同样被校验跳过
    root = Path(__file__).resolve().parents[1] / "games"
    bad = root / "_badpkg" / "manifest.json"
    noprompt = root / "_noprompt" / "manifest.json"
    bad.parent.mkdir(exist_ok=True)
    bad.write_text("{ broken json", encoding="utf-8")
    noprompt.parent.mkdir(exist_ok=True)
    noprompt.write_text(json.dumps({
        "slug": "_noprompt", "name": "缺提示词",
        "backend": {"difficulty_stars": 1, "time_limit_s": 60, "kernel": "x:Y", "actions": ["STAY"]}
    }), encoding="utf-8")
    try:
        registry.reload()
        assert registry.get_game("grid-forage") is not None
        assert registry.get_game("_badpkg") is None
        assert registry.get_game("_noprompt") is None, "缺 challenger_prompt 应被校验跳过"
    finally:
        for p in (bad, noprompt):
            if p.exists():
                p.unlink()
            if p.parent.exists() and not list(p.parent.iterdir()):
                p.parent.rmdir()

    # K3：本地游戏包 games/<slug>/*.py 文件加载（不污染全局 sys.path）。
    # 造临时包：engine.py 内核、bots.py handler，kernel/handler 引用本地模块。
    import shutil
    pkg = root / "selftest-pkg"
    (pkg / "engine.py").parent.mkdir(exist_ok=True)
    (pkg / "engine.py").write_text(
        "class MiniKernel:\n"
        "    def init(self, seed, config, seats): return {'n': 0}\n"
        "    def observe(self, state, seat): return state\n"
        "    def step(self, state, actions): return dict(state, n=state['n'] + 1)\n"
        "    def result(self, state): return {'scores': [1, 0], 'outcome': 'win'}\n"
        "    def is_terminal(self, state): return state['n'] >= 2\n"
        "    def hash(self, state): return str(state['n'])\n",
        encoding="utf-8",
    )
    (pkg / "bots.py").write_text(
        "def mini_handler(obs, rng): return {'action': 'STAY'}\n", encoding="utf-8"
    )
    (pkg / "challenger-prompt.md").write_text("hello {{base_url}}", encoding="utf-8")
    (pkg / "manifest.json").write_text(json.dumps({
        "slug": "selftest-pkg", "name": "自检包",
        "backend": {
            "difficulty_stars": 1, "time_limit_s": 60,
            "kernel": "engine:MiniKernel", "default_config": {},
            "actions": ["STAY"],
            "builtins": [{"id": "mini", "level": "easy", "label": "迷你",
                          "handler": "bots:mini_handler", "is_default": True}],
            "challenger_prompt": "challenger-prompt.md",
        },
        # 交互型必须有渲染入口（board 或 sandbox），否则 manifest 校验不过
        "frontend": {"board": "cells"},
    }), encoding="utf-8")
    try:
        registry.reload()
        assert registry.get_manifest("selftest-pkg") is not None
        game, _cfg = kernel_loader.load_game("selftest-pkg")
        assert type(game).__name__ == "MiniKernel", type(game).__name__
        h = kernel_loader.load_builtin_handler("bots:mini_handler", "selftest-pkg")
        assert h(None, None) == {"action": "STAY"}
        # 已安装包路径不受影响（引擎包只剩协议基类，游戏类都在 games/ 里）
        import arena_engine as _ae
        assert _ae.GameKernel.__name__ == "GameKernel"
    finally:
        shutil.rmtree(pkg, ignore_errors=True)
        registry.reload()

    print("games:", [x["slug"] for x in rg])
    print("OK: 清单扫描注册，星级/限时/主图/内置bot下发，非法包容错跳过")


if __name__ == "__main__":
    main()
