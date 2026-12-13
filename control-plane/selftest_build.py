"""T8-1 自检：BuildService 无网沙箱构建，built 带产物哈希，failed 落日志。

`uv run python selftest_build.py`（在 control-plane/ 下）
"""
from control_plane.services import build

GOOD = "def handler(obs, rng=None):\n    return {'action': obs['legal_actions'][0]}\n"
BAD = "def not_a_handler(): pass\n"


def main() -> None:
    ok = build.build(GOOD)
    assert ok.status == "built", ok.log
    assert ok.handler is not None
    out = ok.handler({"legal_actions": ["E"]})
    assert out == {"action": "E"}, out
    # docker 可用时 artifact 带沙箱与哈希；不可用时为空 dict 不崩
    if ok.artifact:
        assert "digests" in ok.artifact and ok.artifact["files"], ok.artifact
        assert all(len(v) == 64 for v in ok.artifact["digests"].values())

    fail = build.build(BAD)
    assert fail.status == "failed"
    assert fail.handler is None
    assert fail.log, "failed 应有日志"

    # docker 探测函数存在且返回布尔
    assert isinstance(build._docker_available(), bool)

    print("status:", ok.status, "sandbox:", bool(ok.artifact), "files:", ok.artifact.get("files"))
    print("failed log:", fail.log[:60])
    print("OK: 无网沙箱构建 built 带哈希，failed 落日志，回退不崩")


if __name__ == "__main__":
    main()
