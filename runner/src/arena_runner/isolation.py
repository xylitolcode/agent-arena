"""隔离运行编排：每局独立 internal 网络，bot 容器只读 + 降权 + 限额。

约束（docs/guides/05 7.1/7.2）：
- 每局独立 --internal 网络，无公网外联；
- bot 容器 --read-only、--cap-drop ALL、no-new-privileges、资源限额；
- 不挂宿主 docker.sock / /proc / secrets；
- bot 仅与引擎同网，引擎地址经 BOT_ENGINE_URL 注入。
"""
from __future__ import annotations

import subprocess
import uuid
from dataclasses import dataclass


@dataclass
class SandboxHandles:
    network: str
    engine_container: str
    bot_containers: list[str]


def _run(args: list[str]) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"docker {' '.join(args[:2])} 失败: {r.stderr.strip()}")
    return r.stdout.strip()


class MatchSandbox:
    """单局隔离环境，用完 teardown。"""

    def __init__(self, match_id: str | None = None):
        self.match_id = match_id or uuid.uuid4().hex[:12]
        self.network = f"arena_match_{self.match_id}"
        self.handles: SandboxHandles | None = None

    def create_network(self) -> None:
        # internal：不允许出公网，杜绝外传/拉取
        _run(["network", "create", "--internal", self.network])

    def start_engine(self, image: str, name: str | None = None, port_env: str = "8000") -> str:
        name = name or f"engine_{self.match_id}"
        _run([
            "run", "-d", "--name", name,
            "--network", self.network,
            image, "sleep", "3600",
        ])
        return name

    def start_bot(self, image: str, name: str, engine_url: str,
                  memory: str = "512m", cpus: str = "1", pids: int = 64) -> str:
        """以只读、降权、限额方式起 bot 容器，仅接入本局网络。"""
        _run([
            "run", "-d", "--name", name,
            "--network", self.network,
            "--read-only",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--memory", memory, "--cpus", cpus, f"--pids-limit={pids}",
            "-e", f"BOT_ENGINE_URL={engine_url}",
            image, "sleep", "3600",
        ])
        return name

    def inspect_bot_readonly(self, name: str) -> bool:
        """验证 bot 容器文件系统只读：容器内写文件应失败。"""
        r = subprocess.run(
            ["docker", "exec", name, "sh", "-c", "touch /tmp/probe_write 2>&1 || true"],
            capture_output=True, text=True,
        )
        # 只读根fs下 /tmp 通常是可写 tmpfs；这里改为验证根目录不可写
        r2 = subprocess.run(
            ["docker", "exec", name, "sh", "-c", "touch /probe_write 2>&1 || echo READONLY"],
            capture_output=True, text=True,
        )
        return "READONLY" in r2.stdout

    def teardown(self) -> None:
        for c in [self.handles.engine_container, *(self.handles.bot_containers or [])]:
            if c:
                subprocess.run(["docker", "rm", "-f", c], capture_output=True, text=True)
        subprocess.run(["docker", "network", "rm", self.network], capture_output=True, text=True)
        self.handles = None
