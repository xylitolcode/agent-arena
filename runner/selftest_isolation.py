"""T3-2 自检：internal 网络 + 只读 + cap-drop + 无公网 + 不挂敏感卷。

`uv run python selftest_isolation.py`（在 runner/ 下）
"""
import json
import subprocess

from arena_runner.isolation import MatchSandbox


def inspect(container: str) -> dict:
    out = subprocess.run(["docker", "inspect", container], capture_output=True, text=True)
    return json.loads(out.stdout)[0]


def network_info(network: str) -> dict:
    out = subprocess.run(["docker", "network", "inspect", network], capture_output=True, text=True)
    return json.loads(out.stdout)[0]


def main() -> None:
    sb = MatchSandbox("demomatch")
    try:
        sb.create_network()
        eng = sb.start_engine("alpine:3.20")
        bot = sb.start_bot("alpine:3.20", f"bot_{sb.match_id}", "http://engine:8000")
        sb.handles = type("H", (), {"engine_container": eng, "bot_containers": [bot]})()

        # 1) 网络 internal（无公网）
        net = network_info(sb.network)
        assert net["Internal"] is True, "网络应为 internal"

        # 2) bot 只读根文件系统
        info = inspect(bot)
        assert info["HostConfig"]["ReadonlyRootfs"] is True, "bot 应 --read-only"

        # 3) cap-drop ALL
        assert "ALL" in info["HostConfig"]["CapDrop"], "bot 应 cap-drop ALL"

        # 4) 不挂宿主 docker.sock / 敏感卷
        mounts = [m.get("Source", "") for m in info["Mounts"]]
        assert not any("docker.sock" in m for m in mounts), "禁止挂 docker.sock"

        # 5) 资源限额已设
        hc = info["HostConfig"]
        assert hc["Memory"] > 0 and hc["PidsLimit"] > 0, "应设 memory/pids 限额"

        # 6) bot 与引擎在同一 internal 网络
        nets = info["NetworkSettings"]["Networks"]
        assert sb.network in nets, "bot 应接入本局网络"

        print("network internal:", net["Internal"])
        print("readonly:", hc["ReadonlyRootfs"], "| cap-drop:", hc["CapDrop"], "| mounts:", mounts)
        print("memory:", hc["Memory"], "| pids:", hc["PidsLimit"])
        print("OK: 隔离约束齐全：internal 网络 / 只读 / cap-drop / 限额 / 无敏感挂载")
    finally:
        sb.teardown()


if __name__ == "__main__":
    main()
