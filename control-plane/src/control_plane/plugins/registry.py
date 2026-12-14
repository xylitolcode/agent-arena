"""游戏插件扫描器（MS-017 T14-2）。

遍历 games/*/manifest.json，pydantic 校验后注册为运行目录；
非法/缺字段的包跳过并告警，不拖垮启动。catalog 改为委托本扫描器。
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .manifest import GameManifest

log = logging.getLogger(__name__)

_CACHE: dict[str, GameManifest] | None = None


def _games_root() -> Path | None:
    """定位 games/ 目录。

    优先环境变量 ARENA_GAMES_ROOT（容器/部署显式指定，避免包装进 site-packages 后
    向上遍历找不到）；缺省从本文件向上找项目根下的 games/ 目录。找不到返回 None。
    """
    env = os.environ.get("ARENA_GAMES_ROOT")
    if env:
        cand = Path(env)
        return cand if cand.is_dir() else None
    here = Path(__file__).resolve()
    for parent in here.parents:
        cand = parent / "games"
        if cand.is_dir():
            return cand
    return None


def _scan() -> dict[str, GameManifest]:
    out: dict[str, GameManifest] = {}
    root = _games_root()
    if root is None:
        log.warning("未找到 games/ 目录，游戏目录为空")
        return out
    for manifest_path in sorted(root.glob("*/manifest.json")):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
            m = GameManifest(**data)
            out[m.slug] = m
        except Exception as e:  # 单包坏了不影响其他
            log.warning("跳过非法插件清单 %s: %s", manifest_path, e)
    return out


def _registry() -> dict[str, GameManifest]:
    global _CACHE
    if _CACHE is None:
        _CACHE = _scan()
    return _CACHE


def reload() -> dict[str, GameManifest]:
    """清空缓存重扫（自检/热加载用）。"""
    global _CACHE
    _CACHE = _scan()
    return _CACHE


def list_games() -> list[dict]:
    return [_game_view(m) for m in _registry().values() if m.status != "retired"]


def get_game(slug: str) -> dict | None:
    m = _registry().get(slug)
    return _game_view(m) if m and m.status != "retired" else None


def list_opponents(game: str) -> list[dict]:
    m = _registry().get(game)
    if m is None:
        return []
    return [
        {
            "game": game,
            "kind": "baseline",
            "name": b.id,
            "difficulty": b.level,
            "label": b.label,
            "desc": b.desc,
            "is_default": b.is_default,
        }
        for b in m.backend.builtins
    ]


def get_manifest(slug: str) -> GameManifest | None:
    return _registry().get(slug)


def get_package_dir(slug: str) -> Path | None:
    """定位 games/<slug>/ 包目录；缺失返回 None。供本地模块文件加载。"""
    root = _games_root()
    if root is None:
        return None
    cand = root / slug
    return cand if cand.is_dir() else None


def get_cover_path(slug: str) -> Path | None:
    """定位包内 cover 文件的绝对路径；缺失返回 None。"""
    m = _registry().get(slug)
    if m is None or not m.frontend.cover:
        return None
    root = _games_root()
    if root is None:
        return None
    cand = (root / slug / m.frontend.cover).resolve()
    try:
        cand.relative_to(root.resolve())  # 防越权 ../
    except ValueError:
        return None
    return cand if cand.is_file() else None


def get_challenger_prompt_path(slug: str) -> Path | None:
    """定位包内挑战者提示词模板文件；缺失/越权返回 None。"""
    m = _registry().get(slug)
    if m is None or not m.backend.challenger_prompt:
        return None
    root = _games_root()
    if root is None:
        return None
    cand = (root / slug / m.backend.challenger_prompt).resolve()
    try:
        cand.relative_to(root.resolve())  # 防越权 ../
    except ValueError:
        return None
    return cand if cand.is_file() else None


def get_live_prompt_path(slug: str) -> Path | None:
    """定位包内 agent 在线对战提示词模板；未开放在线或缺失返回 None。"""
    m = _registry().get(slug)
    if m is None or not m.backend.agent_live or not m.backend.agent_live_prompt:
        return None
    root = _games_root()
    if root is None:
        return None
    cand = (root / slug / m.backend.agent_live_prompt).resolve()
    try:
        cand.relative_to(root.resolve())
    except ValueError:
        return None
    return cand if cand.is_file() else None


def _game_view(m: GameManifest) -> dict:
    return {
        "slug": m.slug,
        "name": m.name,
        "ruleset_version": m.version,
        "min_players": m.backend.players.min,
        "max_players": m.backend.players.max,
        "status": m.status,
        "protocol": m.backend.game_type,
        "difficulty_stars": m.backend.difficulty_stars,
        "time_limit_s": m.backend.time_limit_s,
        "default_config": m.backend.default_config,
        "actions": m.backend.actions,
        "kernel": m.backend.kernel,
        "judge": m.backend.judge,
        "agent_live": m.backend.agent_live,
        "eval": m.backend.eval.model_dump() if m.backend.eval else None,
        "budget": m.backend.budget.model_dump(),
        "frontend": {
            "cover": m.frontend.cover,
            "tagline": m.frontend.tagline,
            "colors": m.frontend.colors,
            "board": m.frontend.board,
            "viewer": m.frontend.viewer,
            "category": m.frontend.category,
            "tags": m.frontend.tags,
        },
    }
