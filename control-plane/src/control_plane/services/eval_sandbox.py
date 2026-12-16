"""提交评测沙箱（SubmitEval）：制品进沙箱跑隐藏用例，产出 (pass_rate, time_ms, mem_mb)。

沙箱只负责「跑」：拿 inputs.json、调 solve、回输出。隐藏用例的期望值和 judge.py
**从不进沙箱**，判题在 control-plane 进程里做（见 _score）。

两条执行路径：
  1) docker（主路径）：`--network none --cap-drop ALL --no-new-privileges --memory --cpus --pids-limit`，
     job 打成 tar 拷进容器解到 tmpfs，跑完即焚。不绑宿主目录：控制面自己跑在容器里时
     宿主 daemon 解析不到容器内路径。
  2) 本地受限子进程（fallback，开发机没有 docker 时）：`python -I -B` + 独立 cwd +
     audit hook 禁网络/子进程/越界写 + rlimit（POSIX）；仅作兜底，不当作正式隔离。

提交源码只写进临时 job 目录、只交给沙箱子进程/容器，绝不进 control-plane 进程。
"""
from __future__ import annotations

import io
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path

RESULT_MARKER = "ARENA_EVAL_RESULT "
DEFAULT_IMAGE = os.environ.get("ARENA_EVAL_IMAGE", "python:3.12-slim")

HARNESS = r'''
import json, os, sys, time, io, contextlib, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
with open(os.path.join(HERE, "limits.json"), encoding="utf-8") as f:
    LIMITS = json.load(f)

def _peak_mb():
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes
        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]
        pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return pmc.PeakWorkingSetSize / (1024.0 * 1024.0)
    except Exception:
        return 0.0

def _install_guard(job_dir):
    """轻量护栏：禁网络、禁子进程、禁越界写；容器路径下也有，纵深防御。"""
    root = os.path.abspath(job_dir)
    def hook(event, args):
        if event in ("socket.__new__", "socket.connect", "socket.bind", "socket.getaddrinfo", "socket.sendto", "socket.sendmsg"):
            raise PermissionError("network disabled in eval sandbox")
        if event in ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.fork"):
            raise PermissionError("process spawn disabled in eval sandbox")
        if event == "open":
            path, mode, flags = (list(args) + [None, None])[:3]
            if isinstance(path, (str, bytes, os.PathLike)):
                p = os.path.abspath(os.fsdecode(path))
                writing = any(ch in str(mode) for ch in "wax+") if isinstance(mode, str) else bool(
                    flags and flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
                )
                if writing and not p.startswith(root + os.sep) and p != root:
                    raise PermissionError(f"write outside job dir: {p}")
    sys.addaudithook(hook)

def _timeout_handler(signum, frame):
    raise TimeoutError("case time limit exceeded")

def _run_case(solve, case, limit_ms):
    use_alarm = hasattr(__import__("signal"), "setitimer")
    if use_alarm:
        import signal
        signal.signal(signal.SIGALRM, _timeout_handler)
        signal.setitimer(signal.ITIMER_REAL, max(0.05, limit_ms / 1000.0))
    t0 = time.perf_counter()
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            out = solve(case["input"])
        dt = (time.perf_counter() - t0) * 1000.0
        text = out if isinstance(out, str) else str(out)
        if len(text) > 65536:
            return {"name": case["name"], "status": "error", "time_ms": round(dt, 1),
                    "message": "output exceeds 64KB"}
        return {"name": case["name"], "status": "ok", "output": text, "time_ms": round(dt, 1)}
    except TimeoutError:
        return {"name": case["name"], "status": "timeout", "time_ms": limit_ms}
    except Exception as e:
        return {"name": case["name"], "status": "error",
                "time_ms": round((time.perf_counter() - t0) * 1000.0, 1),
                "message": f"{type(e).__name__}: {str(e)[:160]}"}
    finally:
        if use_alarm:
            import signal
            signal.setitimer(signal.ITIMER_REAL, 0)

def main():
    _install_guard(HERE)
    try:
        with open(os.path.join(HERE, "inputs.json"), encoding="utf-8") as f:
            cases = json.load(f)
    except Exception as e:
        print(RESULT_MARKER + json.dumps({"status": "harness_error",
              "message": f"load inputs: {type(e).__name__}: {e}", "cases": []}))
        return
    try:
        import solution
        solve = getattr(solution, "solve")
        if not callable(solve):
            raise TypeError("solve is not callable")
    except Exception as e:
        print(RESULT_MARKER + json.dumps({"status": "build_failed",
              "message": f"{type(e).__name__}: {str(e)[:200]}",
              "cases": [{"name": c["name"], "status": "error", "time_ms": 0} for c in cases],
              "time_ms": 0, "mem_mb": 0.0}))
        return

    results = [_run_case(solve, c, LIMITS["time_limit_ms"]) for c in cases]
    payload = {
        "status": "ok",
        "cases": results,
        "total": len(results),
        "time_ms": int(round(sum(r["time_ms"] for r in results))),
        "mem_mb": round(_peak_mb(), 1),
    }
    print(RESULT_MARKER + json.dumps(payload))

if __name__ == "__main__":
    main()
'''.replace("RESULT_MARKER", repr(RESULT_MARKER))


@dataclass
class EvalOutcome:
    status: str  # ok | build_failed | harness_error | sandbox_error
    cases: list[dict] = field(default_factory=list)
    passed: int = 0
    total: int = 0
    pass_rate: float = 0.0
    # 加权计分：题目可声明单题分值（tests/*.json 的 points），得分 = 做对题分之和，
    # pass_rate = 得分 / 满分。没有 points 的题目一律按 1 分算，行为与旧题完全一致。
    score: float = 0.0
    max_score: float = 0.0
    time_ms: int = 0
    mem_mb: float = 0.0
    mode: str = ""
    log: str = ""

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "cases": self.cases,
            "passed": self.passed,
            "total": self.total,
            "score": self.score,
            "max_score": self.max_score,
            "pass_rate": self.pass_rate,
            "time_ms": self.time_ms,
            "mem_mb": self.mem_mb,
            "mode": self.mode,
            "log": self.log,
        }


def _docker_available() -> bool:
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                           capture_output=True, text=True, timeout=5)
        return r.returncode == 0 and bool(r.stdout.strip())
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _parse(stdout: str) -> dict | None:
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith(RESULT_MARKER):
            try:
                return json.loads(line[len(RESULT_MARKER):])
            except json.JSONDecodeError:
                return None
    return None


def _load_judge(package_dir: Path, judge_ref: str):
    """从题目包加载可信 judge（只跑在 control-plane 进程里，绝不进沙箱）。"""
    module = judge_ref.split(":", 1)[0]
    spec = importlib.util.spec_from_file_location(f"arena_judge_{module}", package_dir / f"{module}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"judge 模块不可加载: {module}")
    mod = importlib.util.module_from_spec(spec)
    # 多个题目包都含顶层 generator.py；加载期间把本题目录放到 sys.path 首位，
    # 并隔离同名模块缓存，避免后续题目的 judge 串用上一题的 generator。
    sibling_names = {p.stem for p in package_dir.glob("*.py") if p.name != f"{module}.py"}
    saved_modules = {name: sys.modules.pop(name) for name in sibling_names if name in sys.modules}
    saved_path = list(sys.path)
    sys.path.insert(0, str(package_dir))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = saved_path
        for name in sibling_names:
            sys.modules.pop(name, None)
        sys.modules.update(saved_modules)
    return mod


def _score(outcome: EvalOutcome, expected: dict[str, str], judge,
           points: dict[str, float] | None = None) -> EvalOutcome:
    """沙箱只回输出，判题在这里做：隐藏期望值不进容器/子进程。

    每题的权重来自 `judge.load_tests` 的 `points`（缺省 1），加权后
    `pass_rate = 得分 / 满分`；榜单仍按 pass_rate 排，所以分值大的题自然更值钱。
    """
    weights = points or {}

    def w(name: str) -> float:
        try:
            return float(weights.get(name, 1) or 1)
        except (TypeError, ValueError):
            return 1.0

    outcome.max_score = round(sum(w(c.get("name", "")) for c in outcome.cases), 2)
    if outcome.status != "ok":
        return outcome
    earned = 0.0
    cases: list[dict] = []
    for case in outcome.cases:
        item = dict(case)
        answer = item.pop("output", None)
        if item.get("status") == "ok":
            try:
                ok = bool(judge.is_correct(answer, expected.get(item["name"], "")))
            except Exception as e:  # noqa: BLE001
                item.update({"status": "error", "message": f"judge: {type(e).__name__}: {e}"})
            else:
                item["status"] = "pass" if ok else "wrong"
                item["points"] = w(item["name"])
                if ok:
                    earned += item["points"]
        cases.append(item)
    outcome.cases = cases
    outcome.passed = sum(c.get("status") == "pass" for c in cases)
    outcome.total = len(cases)
    outcome.score = round(earned, 2)
    outcome.pass_rate = round(earned / max(1e-9, outcome.max_score), 4)
    return outcome


def run_eval(package_dir: Path, eval_decl, judge_ref: str, source: str) -> EvalOutcome:
    """在沙箱里跑一遍隐藏用例。judge_ref 形如 "judge:is_correct"，只取模块名。"""
    job = tempfile.mkdtemp(prefix="arena_eval_")
    try:
        judge = _load_judge(package_dir, judge_ref)
        tests = judge.load_tests(str(package_dir / eval_decl.tests))
        expected = {c["name"]: c["expected"] for c in tests}
        points = {c["name"]: c.get("points", 1) for c in tests}

        jobp = Path(job)
        (jobp / "harness.py").write_text(HARNESS, encoding="utf-8")
        (jobp / "inputs.json").write_text(
            json.dumps([{"name": c["name"], "input": c["input"]} for c in tests], ensure_ascii=False),
            encoding="utf-8",
        )
        (jobp / "solution.py").write_text(source, encoding="utf-8")
        (jobp / "limits.json").write_text(
            json.dumps({"time_limit_ms": eval_decl.time_limit_ms}), encoding="utf-8"
        )
        mode = os.environ.get("ARENA_EVAL_MODE", "auto").lower()
        n_cases = len(tests)
        budget = max(20, int(n_cases * eval_decl.time_limit_ms / 1000) + 10)

        if mode in ("auto", "docker") and _docker_available():
            out = _run_docker(jobp, eval_decl, budget)
            if out is not None:
                return _score(out, expected, judge, points)
            if mode == "docker":
                return EvalOutcome(status="sandbox_error", mode="docker", log="docker 执行失败")
        return _score(_run_local(jobp, eval_decl, budget, n_cases), expected, judge, points)
    except Exception as e:  # noqa: BLE001
        return EvalOutcome(status="sandbox_error", mode="error",
                           log=f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(job, ignore_errors=True)


def _run_docker(job: Path, eval_decl, budget_s: int) -> EvalOutcome | None:
    """create → start → cp → wait → logs。

    不用 `docker run -i`：socket-proxy 之后 attach 的 hijack 连接会挂住；
    也不用 `-v` 绑 job 目录：控制面自己跑在容器里时宿主 daemon 解析不到容器内路径。
    job 打成 tar 拷到根目录（不是 /tmp——/tmp 是 tmpfs，启动后会盖住拷进镜像层的内容），
    容器内启动脚本等文件到了再解到 /tmp 跑。宿主进程和「容器 + docker.sock」两种部署都成立。
    """
    name = f"arena_eval_{uuid.uuid4().hex[:12]}"
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        tar.add(job, arcname=".")
    fd, tmp = tempfile.mkstemp(prefix="arena_job_", suffix=".tar.gz")
    os.close(fd)
    tar_path = Path(tmp)
    tar_path.write_bytes(archive.getvalue())

    def _docker(*args: str, timeout: float = 60) -> subprocess.CompletedProcess:
        return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)

    try:
        create = _docker(
            "create", "--name", name, "--network", "none",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
            "--memory", f"{eval_decl.memory_limit_mb}m",
            "--memory-swap", f"{eval_decl.memory_limit_mb}m",
            "--cpus", "1", "--pids-limit", "64",
            "--tmpfs", "/tmp:rw,size=64m",
            DEFAULT_IMAGE, "sh", "-c",
            # 根文件系统是只读的，只能等启动后把 tar 拷进 tmpfs；先起容器再 cp。
            'i=0; while [ ! -f /job.tar ] && [ "$i" -lt 300 ]; do i=$((i+1)); sleep 0.05; done; '
            "mkdir -p /tmp/job && tar -xzf /job.tar -C /tmp/job && cd /tmp/job && exec python -I harness.py",
        )
        if create.returncode != 0:
            return EvalOutcome(status="sandbox_error", mode="docker",
                               log=(create.stderr or create.stdout).strip()[-800:])
        # 先 cp 再 start：容器一启动就开始解 tar，边拷边解会读到半个 gz
        # （gzip: unexpected end of file）。cp 到未启动容器的镜像层是允许的。
        cp = _docker("cp", str(tar_path), f"{name}:/job.tar")
        if cp.returncode != 0:
            return EvalOutcome(status="sandbox_error", mode="docker",
                               log=(cp.stderr or cp.stdout).strip()[-800:])
        _docker("start", name)
        try:
            _docker("wait", name, timeout=budget_s)
        except subprocess.TimeoutExpired:
            _docker("kill", name)
            return EvalOutcome(status="sandbox_error", mode="docker",
                               log=f"eval container exceeded {budget_s}s budget")
        logs = _docker("logs", name, timeout=30)
        stdout, stderr = logs.stdout, logs.stderr
    except OSError as e:
        return EvalOutcome(status="sandbox_error", mode="docker", log=f"{type(e).__name__}: {e}")
    finally:
        try:
            _docker("rm", "-f", name, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass
        tar_path.unlink(missing_ok=True)

    payload = _parse(stdout)
    if payload is None:
        log = (stdout + "\n" + stderr).strip()[-1200:]
        return EvalOutcome(status="sandbox_error", mode="docker", log=log or "empty harness output")
    return _outcome(payload, "docker", stderr.strip()[-400:])


def _rlimit_preexec(eval_decl, n_cases: int):
    """POSIX 兜底：即使没有容器，也把内存/CPU/文件大小/句柄数压住。

    注意这只是资源约束，不是安全边界——同容器内的进程仍共享网络与文件系统，
    所以 local 模式的成绩只在本机开发/单租户场景可信。
    """
    if os.name == "nt":
        return None

    def _apply():
        import resource

        cpu_s = int(n_cases * eval_decl.time_limit_ms / 1000) + 5
        limits = [
            (resource.RLIMIT_AS, eval_decl.memory_limit_mb * 1024 * 1024),
            (resource.RLIMIT_CPU, cpu_s),
            (resource.RLIMIT_FSIZE, 8 * 1024 * 1024),
            (resource.RLIMIT_NOFILE, 128),
        ]
        for name, value in limits:
            try:
                resource.setrlimit(name, (value, value))
            except (ValueError, OSError):
                pass

    return _apply


def _run_local(job: Path, eval_decl, budget_s: int, n_cases: int) -> EvalOutcome:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "C:\\Windows")
    cmd = [sys.executable, "-I", "-B", str(job / "harness.py")]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=budget_s,
                           cwd=str(job), env=env, preexec_fn=_rlimit_preexec(eval_decl, n_cases))
    except (subprocess.TimeoutExpired, OSError) as e:
        return EvalOutcome(status="sandbox_error", mode="local", log=f"{type(e).__name__}: {e}")
    payload = _parse(r.stdout)
    if payload is None:
        return EvalOutcome(status="sandbox_error", mode="local",
                           log=(r.stdout + "\n" + r.stderr).strip()[-1200:])
    return _outcome(payload, "local", r.stderr.strip()[-400:])


def _outcome(payload: dict, mode: str, log: str) -> EvalOutcome:
    return EvalOutcome(
        status=payload.get("status", "sandbox_error"),
        cases=payload.get("cases") or [],
        passed=int(payload.get("passed") or 0),
        total=int(payload.get("total") or 0),
        pass_rate=float(payload.get("pass_rate") or 0.0),
        time_ms=int(payload.get("time_ms") or 0),
        mem_mb=float(payload.get("mem_mb") or 0.0),
        mode=mode,
        log=log,
    )
