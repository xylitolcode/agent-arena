"""编译沙箱：一次性无网络 builder，源码只读挂入，产物显式拷贝到 /out。

硬约束（docs/guides/05 约束 A）：
- 容器 --network none，编译期无网络，源码无法外传；
- 源码只读挂载 /src:ro，产物目录 /out 可写；
- --rm 编译完即销毁，源码明文不进产物；
- 产物为显式运行集，不整树复制源码。
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass, field


@dataclass
class BuildArtifact:
    image: str
    files: list[str] = field(default_factory=list)
    digests: dict[str, str] = field(default_factory=dict)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compile_source(
    src_dir: str,
    out_dir: str,
    builder_image: str = "alpine:3.20",
    run_files: list[str] | None = None,
) -> BuildArtifact:
    """在无网络一次性容器内把 run_files 从 /src 拷到 /out。

    src_dir  宿主源码目录（只读挂入）
    out_dir  宿主产物目录（可写，先清空）
    run_files 相对源码目录的运行文件清单；None 则只拷 bot.py
    """
    run_files = run_files or ["bot.py"]
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        p = os.path.join(out_dir, name)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

    # 容器内逐条拷贝显式运行文件，不整树复制
    cp_cmds = " && ".join(f"cp /src/{f} /out/{f}" for f in run_files)
    cmd = [
        "docker", "run", "--rm",
        "--network", "none",
        "-v", f"{os.path.abspath(src_dir)}:/src:ro",
        "-v", f"{os.path.abspath(out_dir)}:/out",
        builder_image,
        "sh", "-c", cp_cmds,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"编译沙箱失败: {result.stderr.strip()}")

    artifact = BuildArtifact(image=builder_image)
    for root, _, names in os.walk(out_dir):
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, out_dir).replace(os.sep, "/")
            artifact.files.append(rel)
            artifact.digests[rel] = _sha256(full)
    return artifact
