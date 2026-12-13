"""Bot 构建服务（M7-P2）：无网 docker 编译沙箱 + 进程内 handler 校验。

流程：写临时源码目录 -> docker --network none 拷贝显式运行文件并取 sha256 哈希
（隔离拷贝、产物显式集、容器即焚，对齐 05 约束 A）-> 再 exec 校验 handler 可调用。
docker 不可用或沙箱失败时回退纯进程内 exec 校验，不阻塞本机开发。
运行时 handler 仍由 exec 取得（Python 解释执行），镜像级构建后置。
"""
from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..compiler import compile_source


@dataclass
class BuildResult:
    status: str  # built | failed
    log: str = ""
    handler: callable | None = None
    artifact: dict = field(default_factory=dict)


def _docker_available() -> bool:
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                           capture_output=True, text=True, timeout=5)
        return r.returncode == 0 and bool(r.stdout.strip())
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _exec_handler(source: str) -> tuple[callable | None, str]:
    ns: dict = {}
    try:
        exec(compile(source, "<agent_bot>", "exec"), ns)
    except Exception as e:  # noqa: BLE001
        return None, f"compile error: {type(e).__name__}: {e}"
    handler = ns.get("handler")
    if not callable(handler):
        return None, "源码未定义可调用 handler(obs, rng)"
    return handler, ""


def build(source: str, entrypoint: str = "bot.py") -> BuildResult:
    """构建：优先无网沙箱，失败回退 exec 校验。返回 status/log/handler/artifact。"""
    artifact: dict = {}
    sandbox_log = ""

    if _docker_available():
        try:
            with tempfile.TemporaryDirectory() as src_dir, tempfile.TemporaryDirectory() as out_dir:
                Path(src_dir, entrypoint).write_text(source, encoding="utf-8")
                art = compile_source(src_dir, out_dir, run_files=[entrypoint])
                artifact = {
                    "image": art.image,
                    "files": art.files,
                    "digests": art.digests,
                    "sandbox": "docker --network none",
                }
            sandbox_log = f"sandbox ok: files={art.files}, digests={list(art.digests)}"
        except Exception as e:  # noqa: BLE001  沙箱失败回退
            sandbox_log = f"sandbox skipped: {type(e).__name__}: {e}"

    handler, err = _exec_handler(source)
    if handler is None:
        return BuildResult(status="failed", log="; ".join(x for x in [sandbox_log, err] if x))

    log = "; ".join(x for x in [sandbox_log, "handler ok"] if x)
    return BuildResult(status="built", log=log, handler=handler, artifact=artifact)
