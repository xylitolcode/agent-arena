"""按 manifest.backend.kernel（module:Class）反射实例化游戏内核。

MS-017 只做了元数据注册，对战此前硬编码 GridFood；本模块把内核加载改为
manifest 驱动：从 games/<slug>/manifest.json 取 kernel 引用动态装载，
default_config 作为开局参数。解析失败或清单缺失时回退 GridFood 与默认配置，
保证已有对局不崩。

注意：builtins.handler 的动态绑定不在本模块范围（仍走 baseline_bots 注册表）。
"""
from __future__ import annotations

import importlib
import importlib.util
import sys

from arena_engine import GridFood

from . import registry

# 回退默认配置（与 grid-forage default_config 对齐）
_FALLBACK_CONFIG = {"size": 8, "max_ticks": 200, "food": 16, "game_version": "1.0.0"}


def _split_ref(kernel_ref: str) -> tuple[str, str]:
    """'module:Class' -> (module, Class)。非法格式抛 ValueError。"""
    if ":" not in kernel_ref:
        raise ValueError(f"kernel 引用格式应为 module:Class，收到: {kernel_ref!r}")
    module, cls = kernel_ref.split(":", 1)
    if not module or not cls:
        raise ValueError(f"kernel 引用为空: {kernel_ref!r}")
    return module.strip(), cls.strip()


# 本地 .py 模块缓存：按 slug:模块:mtime:size 作键，避免每局重复 exec_module 编译；
# 文件改动（mtime/size 变）自动失效，无需 reload 钩子。
_LOCAL_CACHE: dict[str, object] = {}


def _load_local_module(slug: str, module_name: str):
    """按 games/<slug>/<module>.py 文件路径加载，命名空间隔离，不污染全局 sys.path。"""
    pkg = registry.get_package_dir(slug)
    if pkg is None:
        raise ImportError(f"无游戏包目录: {slug}")
    path = pkg / f"{module_name}.py"
    if not path.is_file():
        raise ImportError(f"包 {slug} 内找不到模块 {module_name}.py")
    st = path.stat()
    key = f"{slug}:{module_name}:{st.st_mtime_ns}:{st.st_size}"
    cached = _LOCAL_CACHE.get(key)
    if cached is not None:
        return cached
    unique = f"_arena_plugin_{slug}_{module_name}"
    spec = importlib.util.spec_from_file_location(unique, path)
    module = importlib.util.module_from_spec(spec)
    # 必须先挂 sys.modules：dataclass / NamedTuple / typing 解析 __module__ 时要回查，
    # 不挂会在 exec 时抛 "'NoneType' object has no attribute '__dict__'"。
    sys.modules[unique] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(unique, None)
        raise
    _LOCAL_CACHE[key] = module
    return module


def _import_module(module_name: str, slug: str | None = None):
    """先按已安装包导入；失败且有 slug 时回退到 games/<slug>/ 本地 .py 文件。"""
    try:
        return importlib.import_module(module_name)
    except ImportError:
        if slug:
            return _load_local_module(slug, module_name)
        raise


def load_kernel(kernel_ref: str, slug: str | None = None):
    """反射实例化内核类（无参构造）。失败抛异常，由调用方决定回退。"""
    module_name, cls_name = _split_ref(kernel_ref)
    module = _import_module(module_name, slug)
    klass = getattr(module, cls_name)
    return klass()


def load_builtin_handler(handler_ref: str, slug: str | None = None):
    """反射装载内置 bot 的动作函数（module:function），返回可调用 callable。

    契约：handler(obs, rng) -> {"action": ...}，与 InProcessBotClient 一致。
    格式错误/导入失败抛异常，由调用方回退。
    """
    if ":" not in handler_ref:
        raise ValueError(f"handler 引用格式应为 module:function，收到: {handler_ref!r}")
    module_name, fn_name = handler_ref.split(":", 1)
    module_name, fn_name = module_name.strip(), fn_name.strip()
    if not module_name or not fn_name:
        raise ValueError(f"handler 引用为空: {handler_ref!r}")
    module = _import_module(module_name, slug)
    return getattr(module, fn_name)


def build_config(slug: str) -> dict:
    """合并 manifest.default_config 与 game_version；无清单回退默认。"""
    m = registry.get_manifest(slug)
    config = dict(_FALLBACK_CONFIG)
    if m is not None:
        config.update(m.backend.default_config or {})
        config["game_version"] = m.version
    return config


def load_game(slug: str):
    """按 slug 装载 (kernel, config)。清单/kernel 异常时回退 GridFood + 默认配置。"""
    m = registry.get_manifest(slug)
    config = build_config(slug)
    if m is not None and m.backend.kernel:
        try:
            return load_kernel(m.backend.kernel, slug), config
        except Exception as e:  # 反射失败不拖垮对局，记日志后回退
            import logging
            logging.getLogger(__name__).warning(
                "kernel 反射失败 %s (%s)，回退 GridFood: %s", slug, m.backend.kernel, e
            )
    return GridFood(), config
