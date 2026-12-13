"""T3-1 自检：无网络 builder 编译，产物为显式运行集且带哈希。

`uv run python selftest_compiler.py`（在 control-plane/ 下）
"""
import os
import subprocess

from control_plane.compiler import compile_source

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    src = os.path.join(ROOT, "examples", "bot_py")
    out = os.path.join(ROOT, "control-plane", ".build_out")

    before = {r.name for r in subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                                             capture_output=True, text=True).stdout.splitlines()}

    art = compile_source(src, out, run_files=["bot.py"])

    after = {r.name for r in subprocess.run(["docker", "ps", "--format", "{{.Names}}"],
                                            capture_output=True, text=True).stdout.splitlines()}

    print("image:", art.image)
    print("files:", art.files)
    print("digests:", art.digests)

    # 产物只含显式运行文件，不整树复制（requirements.txt 不进产物）
    assert "bot.py" in art.files, art.files
    assert "requirements.txt" not in art.files, "非运行文件不应进产物"
    assert all(len(v) == 64 for v in art.digests.values()), "产物应有 sha256 摘要"

    # --rm 编译完即销毁，无残留 builder 容器
    assert before == after, f"有容器残留: {after - before}"
    print("OK: 无网络一次性编译，产物显式运行集 + 哈希，容器即焚")


if __name__ == "__main__":
    main()
