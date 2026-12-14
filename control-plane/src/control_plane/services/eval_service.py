"""提交评测服务：校验题目 → 沙箱跑隐藏用例 → 落库 → 字典序榜单。

协议见 docs/guides/09：SubmitEval 不走 tick 循环，制品进评测沙箱，
产出 (pass_rate, time_ms, mem_mb)；源码只落库给 owner 自见，公开响应不回传。
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

from ..plugins import registry
from ..plugins.manifest import parse_metric
from ..models.db import SessionLocal
from ..models.eval_submission import EvalSubmission
from ..models.eval_trial_usage import EvalTrialUsage
from .eval_sandbox import run_eval
from .timefmt import iso_local

MAX_SOURCE_BYTES = 200_000
EVAL_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches")) / "eval"

DEFAULT_METRIC = "pass_rate_desc,time_ms_asc,mem_mb_asc"

# metric 字段 → 列；排序时按 asc/desc 拼 order_by
_METRIC_COLUMNS = {
    "pass_rate": EvalSubmission.pass_rate,
    "time_ms": EvalSubmission.time_ms,
    "mem_mb": EvalSubmission.mem_mb,
    "code_bytes": EvalSubmission.code_bytes,
    "created_at": EvalSubmission.created_at,
}

# 提交节流：同一 owner 两次提交至少间隔 N 秒，窗口内总次数也设上限。
# 评测是同步跑沙箱，不限流就是给刷榜开闸。0 表示关闭（自检用）。
_MIN_INTERVAL_S = float(os.environ.get("ARENA_EVAL_MIN_INTERVAL_S", "5"))
_WINDOW_S = 60.0
_WINDOW_LIMIT = int(os.environ.get("ARENA_EVAL_WINDOW_LIMIT", "12"))
_last_submit_at: dict[str, float] = {}
_submit_hits: dict[str, deque] = defaultdict(deque)


class EvalRateLimited(Exception):
    """提交过频，路由映射 429。"""


# 正式提交后的冷却：同一 owner 在冷却期内既不能试跑也不能再提交。
# 默认 600s（10 分钟），自检/联调可用 ARENA_EVAL_COOLDOWN_S=0 关掉。
_COOLDOWN_S = int(os.environ.get("ARENA_EVAL_COOLDOWN_S", "600"))


class EvalLocked(Exception):
    """冷却中或试跑额度用尽，路由映射 429。"""


def _last_submission_at(owner_id: str, game_slug: str):
    with SessionLocal() as db:
        return (
            db.query(EvalSubmission.created_at)
            .filter_by(owner_id=owner_id, game_slug=game_slug)
            .order_by(EvalSubmission.created_at.desc())
            .limit(1)
            .scalar()
        )


def cooldown_left(owner_id: str, game_slug: str) -> int:
    """距离下次可试跑/可提交还剩几秒，0 表示已解锁。"""
    if _COOLDOWN_S <= 0:
        return 0
    last = _last_submission_at(owner_id, game_slug)
    if last is None:
        return 0
    elapsed = (datetime.now(timezone.utc).replace(tzinfo=None) - last).total_seconds()
    return max(0, int(_COOLDOWN_S - elapsed + 0.999))


def trial_state(owner_id: str, game_slug: str, quota: int) -> tuple[int, int]:
    """返回 (已用, 剩余)。"""
    with SessionLocal() as db:
        row = db.query(EvalTrialUsage).filter_by(
            owner_id=owner_id, game_slug=game_slug
        ).one_or_none()
        used = row.used if row else 0
    return used, max(0, quota - used)


def _consume_trial(owner_id: str, game_slug: str, quota: int) -> int:
    """扣一次试跑额度，返回扣完后的已用次数；额度用尽抛 EvalLocked。"""
    with SessionLocal() as db:
        row = db.query(EvalTrialUsage).filter_by(
            owner_id=owner_id, game_slug=game_slug
        ).one_or_none()
        if row is None:
            row = EvalTrialUsage(owner_id=owner_id, game_slug=game_slug, used=0)
            db.add(row)
        if row.used >= quota:
            raise EvalLocked(f"试跑额度已用尽（上限 {quota} 次），正式提交后才能重新获得")
        row.used += 1
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return row.used


def _reset_trial(owner_id: str, game_slug: str) -> None:
    with SessionLocal() as db:
        db.query(EvalTrialUsage).filter_by(
            owner_id=owner_id, game_slug=game_slug
        ).delete(synchronize_session=False)
        db.commit()


def _throttle(owner_id: str) -> None:
    now = time.monotonic()
    if _MIN_INTERVAL_S > 0:
        last = _last_submit_at.get(owner_id)
        if last is not None and now - last < _MIN_INTERVAL_S:
            raise EvalRateLimited(f"提交过于频繁，两次提交至少间隔 {_MIN_INTERVAL_S:g}s")
    q = _submit_hits[owner_id]
    while q and now - q[0] > _WINDOW_S:
        q.popleft()
    if len(q) >= _WINDOW_LIMIT:
        raise EvalRateLimited(f"提交过频，{_WINDOW_S:g}s 内上限 {_WINDOW_LIMIT} 次")
    _last_submit_at[owner_id] = now
    q.append(now)


def _manifest(game_slug: str):
    m = registry.get_manifest(game_slug)
    if m is None or m.backend.game_type != "submit_eval":
        raise ValueError(f"不是提交评测型游戏: {game_slug}")
    if m.backend.eval is None or not m.backend.judge:
        raise ValueError(f"游戏 {game_slug} 缺少 eval/judge 声明")
    return m


def _view(row: EvalSubmission, include_cases: bool = False) -> dict:
    data = {
        "submission_id": row.submission_id,
        "game_slug": row.game_slug,
        "name": row.name,
        "language": row.language,
        "status": row.status,
        "passed": row.passed,
        "total": row.total,
        "pass_rate": row.pass_rate,
        "time_ms": row.time_ms,
        "mem_mb": row.mem_mb,
        "code_bytes": row.code_bytes or 0,
        "mode": row.mode,
        "created_at": iso_local(row.created_at),
    }
    if include_cases:
        data["cases"] = json.loads(row.cases_json or "[]")
    return data


def _code_bytes(source: str) -> int:
    """代码高尔夫的“杆数”：strip 掉首尾空白后的 UTF-8 字节数。

    中间的空行/注释照算 —— 扣的话就得写解析器，还容易被绕，规矩越简单越吵不起来。
    """
    return len((source or "").strip().encode("utf-8"))


# 自解压 payload 的识别：编解码/压缩库 + 动态执行，两个都出现就拦。
# 单独用 exec 或单独 import base64 不拦（可能是正经写法），组合起来才没有正当理由。
_CODEC_RE = re.compile(
    r"\b(base64|b64decode|b32decode|b16decode|b85decode|a85decode|urllib\.parse|"
    r"zlib|gzip|lzma|bz2|marshal|codecs|decompress|unhexlify|fromhex)\b",
    re.IGNORECASE,
)
_EXEC_RE = re.compile(r"\b(exec|eval|compile)\s*\(", re.IGNORECASE)


def _guard_self_unpack(source: str, eval_decl) -> None:
    """按清单开关拦“压缩代码再 exec”这一类投机写法。命中抛 ValueError（路由 400）。"""
    if not getattr(eval_decl, "forbid_self_unpack", False):
        return
    codec = _CODEC_RE.search(source)
    if codec and _EXEC_RE.search(source):
        raise ValueError(
            f"本游戏禁止把代码压缩/编码后自解压（检测到 {codec.group(1)} 与 exec/eval）。"
            "这道题比的是写法本身，请提交可直接阅读的源码。"
        )


# 本题级别的“不许导入”规则：只做文本级 lint，明确不承诺挡住 __import__ 拼串
_IMPORT_RE = re.compile(r"(?m)^\s*(?:import|from)\s+\S")


def _guard_imports(source: str, eval_decl) -> None:
    """按清单开关拦 import/from 行，命中抛 ValueError（路由 400）。"""
    if not getattr(eval_decl, "forbid_imports", False):
        return
    hit = _IMPORT_RE.search(source or "")
    if hit:
        raise ValueError(
            f"本游戏禁止导入任何模块（检测到 `{hit.group(0).strip()}`）。"
            "标准库也不给，纯手写。"
        )


def _order_terms(game_slug: str):
    """按 manifest.metric 生成 SQLAlchemy order_by 项；清单缺失时退回默认口径。"""
    m = registry.get_manifest(game_slug)
    metric = m.backend.eval.metric if m and m.backend.eval else DEFAULT_METRIC
    try:
        terms = parse_metric(metric)
    except ValueError:
        terms = parse_metric(DEFAULT_METRIC)
    if all(field != "created_at" for field, _ in terms):
        terms.append(("created_at", "asc"))  # 兜底：同分同长先到先得，顺序才稳定
    return [(_METRIC_COLUMNS[f].desc() if d == "desc" else _METRIC_COLUMNS[f].asc())
            for f, d in terms]


def submit(game_slug: str, owner_id: str, name: str, source: str, dry_run: bool = False) -> dict:
    """同步评测一次提交。异常只抛 ValueError（参数/题目问题），沙箱错误落 status。

    dry_run=True 是试跑：照跑隐藏用例，回同样的指标与 cases，但不落库、不上榜。
    调参阶段用它，别拿正式提交当试错。
    """
    m = _manifest(game_slug)
    name = (name or "").strip()
    if dry_run and not name:
        name = "trial"
    if not 1 <= len(name) <= 64:
        raise ValueError("name 长度需在 1..64")
    if not source or not source.strip():
        raise ValueError("source 不能为空")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError(f"源码超过 {MAX_SOURCE_BYTES} 字节上限")
    _guard_self_unpack(source, m.backend.eval)
    _guard_imports(source, m.backend.eval)

    pkg = registry.get_package_dir(game_slug)
    if pkg is None:
        raise ValueError(f"找不到游戏包目录: {game_slug}")

    left = cooldown_left(owner_id, game_slug)
    if left > 0:
        raise EvalLocked(
            f"提交后 {_COOLDOWN_S}s 内不能试跑或再提交，还剩 {left}s"
        )

    quota = m.backend.eval.trial_quota
    used = None
    if dry_run:
        if quota <= 0:
            raise EvalLocked("本游戏不开放试跑，请直接提交")
        used = _consume_trial(owner_id, game_slug, quota)

    _throttle(f"{owner_id}:dry" if dry_run else owner_id)
    cb = _code_bytes(source)
    out = run_eval(pkg, m.backend.eval, m.backend.judge, source)

    if dry_run:
        return {
            "dry_run": True,
            "game_slug": game_slug,
            "name": name,
            "status": out.status,
            "passed": out.passed,
            "total": out.total,
            "pass_rate": out.pass_rate,
            "time_ms": out.time_ms,
            "mem_mb": out.mem_mb,
            "code_bytes": cb,
            "mode": out.mode,
            "cases": out.cases,
            "trial_quota": quota,
            "trial_used": used,
            "trial_remaining": max(0, quota - used),
        }

    submission_id = "e_" + uuid.uuid4().hex[:12]
    cases = out.cases
    log_key = f"eval/{submission_id}.json"
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    (EVAL_DIR / f"{submission_id}.json").write_text(
        json.dumps({"submission_id": submission_id, "game_slug": game_slug,
                    "code_bytes": cb, **out.as_dict()},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    row = EvalSubmission(
        submission_id=submission_id,
        game_slug=game_slug,
        owner_id=owner_id,
        name=name,
        language=m.backend.eval.language,
        source=source,
        status=out.status,
        passed=out.passed,
        total=out.total,
        pass_rate=out.pass_rate,
        time_ms=out.time_ms,
        mem_mb=out.mem_mb,
        code_bytes=cb,
        mode=out.mode,
        cases_json=json.dumps(cases, ensure_ascii=False),
        log_key=log_key,
    )
    with SessionLocal() as db:
        db.add(row)
        db.commit()
        db.refresh(row)
        _reset_trial(owner_id, game_slug)
        data = _view(row, include_cases=True)
        data["cooldown_s"] = _COOLDOWN_S
        return data


def get_submission(submission_id: str) -> dict | None:
    with SessionLocal() as db:
        row = db.query(EvalSubmission).filter_by(submission_id=submission_id).one_or_none()
        return _view(row, include_cases=True) if row else None


def get_source(submission_id: str) -> dict | None:
    """网页端学习用：拿一条提交的源码。Agent 通道（capabilities/submit 响应）仍不回源码。"""
    with SessionLocal() as db:
        row = db.query(EvalSubmission).filter_by(submission_id=submission_id).one_or_none()
        if row is None:
            return None
        return {
            "submission_id": row.submission_id,
            "game_slug": row.game_slug,
            "name": row.name,
            "owner": row.owner_id,
            "language": row.language,
            "status": row.status,
            "pass_rate": row.pass_rate,
            "time_ms": row.time_ms,
            "mem_mb": row.mem_mb,
            "code_bytes": row.code_bytes or 0,
            "source": row.source,
        }


def list_submissions(game_slug: str, owner_id: str, limit: int = 50) -> list[dict]:
    with SessionLocal() as db:
        rows = (
            db.query(EvalSubmission)
            .filter_by(game_slug=game_slug, owner_id=owner_id)
            .order_by(EvalSubmission.created_at.desc())
            .limit(limit)
            .all()
        )
        return [_view(r) for r in rows]


def leaderboard(game_slug: str, limit: int = 100) -> list[dict]:
    """按 manifest.eval.metric 的字典序排名（默认：正确率降序 → 耗时升序 → 内存升序）。

    代码高尔夫题把第二维换成源码字节数（pass_rate_desc,code_bytes_asc,...），
    这里不再写死 SQL，完全由清单驱动。

    每个 owner 只占一行（取最好成绩），name 是他最好那一版的提交名，attempts 是
    有效提交次数。这样 agent 换多少版本刷都不会把榜单灌乱；版本细节去自己的
    /submissions 里看。
    """
    order_by = _order_terms(game_slug)
    with SessionLocal() as db:
        rows = (
            db.query(EvalSubmission)
            .filter(EvalSubmission.game_slug == game_slug, EvalSubmission.status == "ok")
            .order_by(*order_by)
            .all()
        )
        best: dict[str, EvalSubmission] = {}
        attempts: dict[str, int] = defaultdict(int)
        for r in rows:
            attempts[r.owner_id] += 1
            best.setdefault(r.owner_id, r)
        ordered = list(best.values())[:limit]
        out = []
        for i, r in enumerate(ordered, start=1):
            item = _view(r)
            item.update({"rank": i, "owner": r.owner_id, "attempts": attempts[r.owner_id]})
            out.append(item)
        return out


def problem(game_slug: str) -> dict:
    """公开题面：只给题面与限制，隐藏用例的输入/期望一律不下发。"""
    m = _manifest(game_slug)
    pkg = registry.get_package_dir(game_slug)
    if pkg is None:
        raise ValueError(f"找不到游戏包目录: {game_slug}")
    statement_path = pkg / m.backend.eval.statement
    statement = statement_path.read_text(encoding="utf-8") if statement_path.is_file() else ""
    tests_dir = pkg / m.backend.eval.tests
    hidden = len(list(tests_dir.glob("*.json"))) if tests_dir.is_dir() else 0
    return {
        "game_slug": game_slug,
        "name": m.name,
        "protocol": "submit_eval",
        "statement_md": statement,
        "language": m.backend.eval.language,
        "entrypoint": m.backend.eval.entrypoint,
        "time_limit_ms": m.backend.eval.time_limit_ms,
        "memory_limit_mb": m.backend.eval.memory_limit_mb,
        "metric": m.backend.eval.metric,
        "hidden_tests": hidden,
        "submit_url": f"/api/eval/games/{game_slug}/submissions",
        "leaderboard_url": f"/api/eval/games/{game_slug}/leaderboard",
    }
