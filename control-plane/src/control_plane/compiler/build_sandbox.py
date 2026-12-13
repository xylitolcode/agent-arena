"""编译沙箱：一次性无网络 builder，源码只进 tar，产物显式拷出到 /out。

硬约束（docs/guides/05 约束 A）：
- 容器 --network none，编译期无网络，源码无法外传；
- 无宿主 bind mount：控制面自己跑在容器里时，宿主 daemon 解析不到容器内路径；
- 产物为显式运行集，不整树复制源码；容器用完即删。

实现走 create → cp(tar) → start → wait → cp(out) → rm：
不用 `docker run -i`/`--rm`，因为经过 socket-proxy 时 attach 的 hijack 连接会一直挂着
（实测挂满 600s 才断），把调用线程和 HTTP 请求一起拖死。
"""
from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path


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


def _docker(*args: str, timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)


def _make_tar(src_dir: str, run_files: list[str]) -> Path:
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for rel in run_files:
            full = os.path.join(src_dir, rel)
            tar.add(full, arcname=rel)
    fd, tmp = tempfile.mkstemp(prefix="arena_build_", suffix=".tar.gz")
    os.close(fd)
    path = Path(tmp)
    path.write_bytes(archive.getvalue())
    return path


def compile_source(
    src_dir: str,
    out_dir: str,
    builder_image: str = "alpine:3.20",
    run_files: list[str] | None = None,
    timeout_s: float = 60,
) -> BuildArtifact:
    """在无网络一次性容器内把 run_files 从 tar 解到 /out，再把 /out 拷回宿主。

    src_dir  源码目录（只读源，逐条打包进 tar，不整树复制）
    out_dir  产物目录（先清空）
    run_files 相对源码目录的运行文件清单；None 则只拷 bot.py
    """
    run_files = run_files or ["bot.py"]
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        p = os.path.join(out_dir, name)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)

    missing = [f for f in run_files if not os.path.isfile(os.path.join(src_dir, f))]
    if missing:
        raise RuntimeError(f"编译沙箱失败: 缺少运行文件 {missing}")

    name = f"arena_build_{uuid.uuid4().hex[:12]}"
    tar_path = _make_tar(src_dir, run_files)
    try:
        create = _docker(
            "create", "--name", name,
            "--network", "none",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--memory", "128m", "--memory-swap", "128m",
            "--cpus", "1", "--pids-limit", "64",
            builder_image, "sh", "-c",
            # 根文件系统只读，tar 在容器启动后才到，等它落盘再解
            'i=0; while [ ! -f /job.tar ] && [ "$i" -lt 300 ]; do i=$((i+1)); sleep 0.05; done; '
            "test -f /job.tar && mkdir -p /out && tar -xzf /job.tar -C /out",
        )
        if create.returncode != 0:
            raise RuntimeError(f"编译沙箱失败: {(create.stderr or create.stdout).strip()[-400:]}")

        cp = _docker("cp", str(tar_path), f"{name}:/job.tar")
        if cp.returncode != 0:
            raise RuntimeError(f"编译沙箱失败: {(cp.stderr or cp.stdout).strip()[-400:]}")

        _docker("start", name)
        try:
            _docker("wait", name, timeout=max(5, timeout_s))
        except subprocess.TimeoutExpired:
            _docker("kill", name)
            raise RuntimeError(f"编译沙箱失败: builder exceeded {timeout_s}s")

        logs = _docker("logs", name, timeout=30)
        if "tar:" in (logs.stderr or "") or "No such file" in (logs.stderr or ""):
            raise RuntimeError(f"编译沙箱失败: {logs.stderr.strip()[-400:]}")

        got = _docker("cp", f"{name}:/out/.", out_dir)
        if got.returncode != 0:
            raise RuntimeError(f"编译沙箱失败: {(got.stderr or got.stdout).strip()[-400:]}")
    except OSError as e:
        raise RuntimeError(f"编译沙箱失败: {type(e).__name__}: {e}") from e
    finally:
        try:
            _docker("rm", "-f", name, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
        tar_path.unlink(missing_ok=True)

    artifact = BuildArtifact(image=builder_image)
    for root, _, names in os.walk(out_dir):
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, out_dir).replace(os.sep, "/")
            artifact.files.append(rel)
            artifact.digests[rel] = _sha256(full)
    if not artifact.files:
        raise RuntimeError("编译沙箱失败: 产物为空")
    return artifact
