"""提交评测沙箱（SubmitEval）：制品进沙箱跑隐藏用例，产出 (pass_rate, time_ms, mem_mb)。

两条执行路径：
  1) docker（主路径）：`--network none --read-only --memory --cpus --pids-limit`，
     job 目录只读挂载，python:3.12-slim 里跑 harness；容器即焚。
  2) 本地受限子进程（fallback，开发机没有 docker 时）：`python -I` + 独立 cwd +
     audit hook 禁网络/子进程/越界文件；仅作本机开发兜底，不当作正式隔离。

提交源码只写进临时 job 目录、只交给沙箱子进程/容器，绝不进 control-plane 进程。
`judge.py`（包内，可信）与隐藏用例一起拷进 job；harness 只回一行 JSON。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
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
        ok = bool(__import__("judge").is_correct(out, case["expected"]))
        return {"name": case["name"], "status": "pass" if ok else "wrong", "time_ms": round(dt, 1)}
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
    import judge
    try:
        cases = judge.load_tests(os.path.join(HERE, "tests"))
    except Exception as e:
        print(RESULT_MARKER + json.dumps({"status": "harness_error",
              "message": f"load_tests: {type(e).__name__}: {e}", "cases": []}))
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
              "pass_rate": 0.0, "time_ms": 0, "mem_mb": 0.0}))
        return

    results = [_run_case(solve, c, LIMITS["time_limit_ms"]) for c in cases]
    passed = sum(1 for r in results if r["status"] == "pass")
    total = max(1, len(results))
    payload = {
        "status": "ok",
        "cases": results,
        "passed": passed,
        "total": len(results),
        "pass_rate": round(passed / total, 4),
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


def run_eval(package_dir: Path, eval_decl, judge_ref: str, source: str) -> EvalOutcome:
    """在沙箱里跑一遍隐藏用例。judge_ref 形如 "judge:evaluate_dummy"，只取模块名。"""
    job = tempfile.mkdtemp(prefix="arena_eval_")
    try:
        jobp = Path(job)
        (jobp / "harness.py").write_text(HARNESS, encoding="utf-8")
        module = judge_ref.split(":", 1)[0]
        shutil.copy2(package_dir / f"{module}.py", jobp / "judge.py")
        shutil.copytree(package_dir / eval_decl.tests, jobp / "tests")
        (jobp / "solution.py").write_text(source, encoding="utf-8")
        (jobp / "limits.json").write_text(
            json.dumps({"time_limit_ms": eval_decl.time_limit_ms}), encoding="utf-8"
        )
        mode = os.environ.get("ARENA_EVAL_MODE", "auto").lower()
        n_cases = len(list((jobp / "tests").glob("*.json")))
        budget = max(20, int(n_cases * eval_decl.time_limit_ms / 1000) + 10)

        if mode in ("auto", "docker") and _docker_available():
            out = _run_docker(jobp, eval_decl, budget)
            if out is not None:
                return out
            if mode == "docker":
                return EvalOutcome(status="sandbox_error", mode="docker", log="docker 执行失败")
        return _run_local(jobp, eval_decl, budget)
    except Exception as e:  # noqa: BLE001
        return EvalOutcome(status="sandbox_error", mode="error",
                           log=f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(job, ignore_errors=True)


def _run_docker(job: Path, eval_decl, budget_s: int) -> EvalOutcome | None:
    mount = job.as_posix()
    cmd = [
        "docker", "run", "--rm", "--network", "none", "--read-only",
        "--memory", f"{eval_decl.memory_limit_mb}m",
        "--memory-swap", f"{eval_decl.memory_limit_mb}m",
        "--cpus", "1", "--pids-limit", "64",
        "--tmpfs", "/tmp:rw,size=32m",
        "-v", f"{mount}:/job:ro", "-w", "/job",
        DEFAULT_IMAGE, "python", "-I", "/job/harness.py",
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=budget_s)
    except (subprocess.TimeoutExpired, OSError) as e:
        return EvalOutcome(status="sandbox_error", mode="docker", log=f"{type(e).__name__}: {e}")
    payload = _parse(r.stdout)
    if payload is None:
        log = (r.stdout + "\n" + r.stderr).strip()[-1200:]
        return None if r.returncode != 0 and "docker" in log.lower() else EvalOutcome(
            status="sandbox_error", mode="docker", log=log or "empty harness output"
        )
    return _outcome(payload, "docker", r.stderr.strip()[-400:])


def _run_local(job: Path, eval_decl, budget_s: int) -> EvalOutcome:
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"}
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "C:\\Windows")
    cmd = [sys.executable, "-I", str(job / "harness.py")]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=budget_s,
                           cwd=str(job), env=env)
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
