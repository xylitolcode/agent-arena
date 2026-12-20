"""游戏插件扫描器（MS-017 T14-2）。

遍历 games/*/manifest.json，pydantic 校验后注册为运行目录；
非法/缺字段的包跳过并告警，不拖垮启动。catalog 改为委托本扫描器。
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .manifest import SANDBOX_CONTRACTS, GameManifest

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
        "teams": m.backend.teams.model_dump() if m.backend.teams else None,
        "coop": m.backend.coop,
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
            "sandbox": _sandbox_view(m),
            "slots": _slots_view(m),
            "viewer": m.frontend.viewer,
            "category": m.frontend.category,
            "tags": m.frontend.tags,
        },
    }


def _sandbox_view(m: GameManifest) -> dict | None:
    """沙盘声明 → descriptor 视图。

    契约不认识、或入口文件实际上不存在，一律当没有沙盘（返回 None），
    前端就地回落 frontend.board；启动期不让坏沙盘拖垮对局。
    """
    sb = m.frontend.sandbox
    if sb is None:
        return None
    if sb.contract not in SANDBOX_CONTRACTS:
        log.warning("跳过 %s 的沙盘：契约 %s 不受支持", m.slug, sb.contract)
        return None
    pkg = get_package_dir(m.slug)
    if pkg is None:
        return None
    entry = (pkg / sb.entry).resolve()
    try:
        entry.relative_to(pkg.resolve())
    except ValueError:
        log.warning("跳过 %s 的沙盘：entry 越权 %s", m.slug, sb.entry)
        return None
    if not entry.is_file():
        log.warning("跳过 %s 的沙盘：entry 不存在 %s", m.slug, sb.entry)
        return None
    return {
        "entry": sb.entry,
        "contract": sb.contract,
        "url": f"/api/games/{m.slug}/sandbox/{sb.entry}",
        "assets": list(sb.assets),
    }


def _slots_view(m: GameManifest) -> dict:
    """插槽声明合并 backend 推导，返回前端直接可用的确定值。"""
    interactive = m.backend.game_type == "interactive"
    has_teams = m.backend.teams is not None
    s = m.frontend.slots
    chat = s.chat if s and s.chat else None
    return {
        "lobby": _pick(s.lobby if s else None, interactive),
        "live": _pick(s.live if s else None, interactive),
        "seats": (s.seats if s and s.seats else ("team" if has_teams else "ffa")),
        "chat": {
            "public": chat.public if chat else True,
            "team": (chat.team if chat else True) and has_teams,
            # 没声明 = 存量行为：私聊开（仍要求双方在座）
            "direct": chat.direct if chat else True,
        },
        "spectate": _pick(s.spectate if s else None, interactive),
        "replay": _pick(s.replay if s else None, interactive),
        "sandbox": _pick(s.sandbox if s else None, _sandbox_view(m) is not None),
        "cast": _pick(s.cast if s else None, False),
    }


def _pick(declared: bool | None, fallback: bool) -> bool:
    return fallback if declared is None else declared


def default_game_slug(protocol: str | None = None) -> str:
    """平台的缺省入口游戏：由游戏自己用 backend.default_entry 声明，平台不点名。

    多个包都声明时取 slug 排序第一个并告警；一个都没声明就取清单里第一个 active
    （同协议优先）。找不到返回 ""，调用方自行决定报错还是走空。
    """
    games = [m for m in _registry().values() if m.status != "retired"]
    if protocol:
        games = [m for m in games if m.backend.game_type == protocol]
    declared = sorted((m for m in games if m.backend.default_entry), key=lambda m: m.slug)
    if len(declared) > 1:
        log.warning(
            "多个游戏声明了 default_entry（%s），取 %s；请在 manifest 里只留一个",
            [m.slug for m in declared], declared[0].slug,
        )
    if declared:
        return declared[0].slug
    return sorted(games, key=lambda m: m.slug)[0].slug if games else ""


def slots(slug: str) -> dict | None:
    """某游戏合并后的插槽声明（后端各条通道统一按它关闸）。

    未知游戏返回 None，调用方自行决定放行还是拒绝；不要在这里抛异常，
    否则清查/回放这类离线路径也会被带崩。
    """
    m = _registry().get(slug)
    return _slots_view(m) if m is not None else None


def get_sandbox_path(slug: str, subpath: str) -> Path | None:
    """定位包内沙盘文件（含 assets）；越权/越界/不存在返回 None。

    只允许落在 sandbox 声明的 entry 所在目录派生的包路径下，且必须在包目录内。
    """
    m = _registry().get(slug)
    if m is None or m.frontend.sandbox is None:
        return None
    if m.frontend.sandbox.contract not in SANDBOX_CONTRACTS:
        return None  # 契约不认识的沙盘不对外发文件，等同没有沙盘
    pkg = get_package_dir(slug)
    if pkg is None:
        return None
    rel = (subpath or "").replace("\\", "/").lstrip("/")
    if not rel or ".." in rel.split("/"):
        return None
    cand = (pkg / rel).resolve()
    try:
        cand.relative_to(pkg.resolve())
    except ValueError:
        return None
    return cand if cand.is_file() else None
