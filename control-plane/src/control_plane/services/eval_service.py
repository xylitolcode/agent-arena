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
from ..models.exam_start import ExamStart
from .eval_sandbox import run_eval
from . import auth
from .timefmt import iso_local

MAX_SOURCE_BYTES = 200_000
EVAL_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches")) / "eval"

DEFAULT_METRIC = "pass_rate_desc,time_ms_asc,mem_mb_asc"

# 走同一套沙箱+判题+榜单的协议：submit_eval（可试跑）与 exam（试卷型，一次交卷）。
# exam 不复用 submit_eval 的试跑/多次提交，其余链路完全一致。
EVAL_PROTOCOLS = ("submit_eval", "exam")

# metric 字段 → 列；排序时按 asc/desc 拼 order_by
_METRIC_COLUMNS = {
    "pass_rate": EvalSubmission.pass_rate,
    "time_ms": EvalSubmission.time_ms,
    "mem_mb": EvalSubmission.mem_mb,
    "code_bytes": EvalSubmission.code_bytes,
    "exam_ms": EvalSubmission.exam_ms,
    "created_at": EvalSubmission.created_at,
}

# 满分缓存：只有用例显式声明了 points 的题目才有“得分”概念（见 _max_score）。
_max_score_cache: dict[str, tuple[float, float | None]] = {}


def _max_score(game_slug: str) -> float | None:
    """题目满分（用例 points 之和）；没有一题声明 points 时返回 None。

    老题型（每例 1 分）不产出 score 字段，避免给代码高尔夫题凭空造一个总分。
    """
    m = registry.get_manifest(game_slug)
    pkg = registry.get_package_dir(game_slug)
    if m is None or m.backend.eval is None or pkg is None:
        return None
    tests_dir = pkg / m.backend.eval.tests
    try:
        stamp = tests_dir.stat().st_mtime
    except OSError:
        return None
    cached = _max_score_cache.get(game_slug)
    if cached and cached[0] == stamp:
        return cached[1]
    total = 0.0
    declared = False
    for p in sorted(tests_dir.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        pts = data.get("points")
        if pts is not None:
            declared = True
        total += float(pts or 1)
    value = round(total, 2) if declared else None
    _max_score_cache[game_slug] = (stamp, value)
    return value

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


class ExamNotStarted(Exception):
    """试卷型没开卷就交卷，路由映射 409（告诉 agent 先 POST exam/start）。"""


class ExamExpired(Exception):
    """开卷后超过考试时限才交卷，路由映射 409。"""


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
    if m is None or m.backend.game_type not in EVAL_PROTOCOLS:
        raise ValueError(f"不是提交评测型游戏: {game_slug}")
    if m.backend.eval is None or not m.backend.judge:
        raise ValueError(f"游戏 {game_slug} 缺少 eval/judge 声明")
    return m


def _ok_submissions(owner_id: str, game_slug: str) -> int:
    """已交的有效卷数（只有 status=ok 才算，沙箱炸掉的那次不占额度）。"""
    with SessionLocal() as db:
        return (
            db.query(EvalSubmission)
            .filter_by(owner_id=owner_id, game_slug=game_slug, status="ok")
            .count()
        )


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _exam_row(owner_id: str, game_slug: str) -> ExamStart | None:
    with SessionLocal() as db:
        return db.query(ExamStart).filter_by(owner_id=owner_id, game_slug=game_slug).one_or_none()


def exam_state(owner_id: str, game_slug: str) -> dict | None:
    """查这次考试的状态：没开卷返回 None。"""
    m = registry.get_manifest(game_slug)
    if m is None or m.backend.game_type != "exam":
        return None
    row = _exam_row(owner_id, game_slug)
    if row is None:
        return None
    limit_s = m.backend.time_limit_s
    used_ms = 0
    if row.submitted_at is not None:
        used_ms = int((row.submitted_at - row.started_at).total_seconds() * 1000)
    else:
        used_ms = int((_now() - row.started_at).total_seconds() * 1000)
    return {
        "game_slug": game_slug,
        "owner": owner_id,
        "started_at": iso_local(row.started_at),
        "submitted_at": iso_local(row.submitted_at) if row.submitted_at else None,
        "limit_s": limit_s,
        "used_ms": max(0, used_ms),
        "remaining_ms": max(0, limit_s * 1000 - used_ms),
        "expired": row.submitted_at is None and used_ms >= limit_s * 1000,
    }


def start_exam(game_slug: str, owner_id: str) -> dict:
    """开卷：落一个开始时刻并回倒计时。已交卷就不能再开卷。

    试卷型的「答卷用时」从这里起算：平台不猜你什么时候开始想，只认开卷那一刻。
    """
    m = _manifest(game_slug)
    if m.backend.game_type != "exam":
        raise ValueError("只有试卷型（exam）需要开卷；其它评测题直接提交")
    if _exam_row(owner_id, game_slug) is None:
        with SessionLocal() as db:
            db.add(ExamStart(owner_id=owner_id, game_slug=game_slug, started_at=_now()))
            db.commit()
    else:
        row = _exam_row(owner_id, game_slug)
        if row is not None and row.submitted_at is not None:
            raise ValueError("这场已经交过卷，不能再开卷")
    state = exam_state(owner_id, game_slug)
    return state or {}


def _review(cases: list[dict]) -> dict:
    """错题汇总：只回题号、丢了几个分，期望答案永远不下发（下发等于把卷子送人）。"""
    wrong = [c.get("name") for c in cases if c.get("status") != "pass" and c.get("name")]
    return {
        "wrong": wrong,
        "wrong_count": len(wrong),
        "lost_points": round(sum(float(c.get("points") or 0) for c in cases if c.get("status") != "pass"), 2),
        "hint": "错题的正确答案不给；想复盘就回卷面重看题干，这一题的分已经扣掉。",
    }


def _submission_log(row: EvalSubmission) -> str:
    """落库时沙箱日志只写进了 matches/eval/<id>.json，这里按 id 读回给 owner 排查。"""
    p = EVAL_DIR / f"{row.submission_id}.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    return str(data.get("log") or "")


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
        "exam_ms": row.exam_ms or 0,
        "mode": row.mode,
        "created_at": iso_local(row.created_at),
    }
    total_points = _max_score(row.game_slug)
    if total_points:
        # 得分为派生值：pass_rate 已按分值加权，总分恒定所以可直接还原。
        data["score"] = round(row.pass_rate * total_points, 2)
        data["max_score"] = total_points
    if include_cases:
        cases = json.loads(row.cases_json or "[]")
        data["cases"] = cases
        # 错题反馈走同一份汇总，agent 不用自己筛 cases。
        data["review"] = _review(cases)
        # 沙箱异常时 log 是唯一的排查入口（试跑与正式提交详情都回）。
        data["log"] = _submission_log(row)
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
    name = auth.check_bot_name(name, "提交名")
    if not source or not source.strip():
        raise ValueError("source 不能为空")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError(f"源码超过 {MAX_SOURCE_BYTES} 字节上限")
    _guard_self_unpack(source, m.backend.eval)
    _guard_imports(source, m.backend.eval)

    pkg = registry.get_package_dir(game_slug)
    if pkg is None:
        raise ValueError(f"找不到游戏包目录: {game_slug}")

    is_exam = m.backend.game_type == "exam"
    if dry_run and is_exam:
        # 试卷型不给试跑：试跑等于「实时验证答案」，这题要的就是一次性判断力。
        raise EvalLocked("试卷型评测不开放试跑：题目一次交卷定结果，没有 trial")

    # 交卷额度先于冷却检查：一次交卷题已经用完额度时，回「额度用完」比回「冷却中」诚实。
    max_subs = m.backend.eval.max_submissions
    if not dry_run and max_subs:
        done = _ok_submissions(owner_id, game_slug)
        if done >= max_subs:
            raise EvalLocked(
                f"本试卷每个账号只有 {max_subs} 次提交机会，已用完（已交 {done} 次）"
            )

    left = cooldown_left(owner_id, game_slug)
    if left > 0:
        raise EvalLocked(
            f"提交后 {_COOLDOWN_S}s 内不能试跑或再提交，还剩 {left}s"
        )

    exam_ms = 0
    if is_exam:
        state = exam_state(owner_id, game_slug)
        if state is None:
            raise ExamNotStarted(
                f"还没有开卷：先 POST /api/agent/games/{game_slug}/exam/start，"
                "答卷用时从开卷那一刻起算"
            )
        if state["submitted_at"] is not None:
            raise ExamNotStarted("这次考试已经交过卷了，开卷记录不可重置")
        if state["expired"]:
            raise ExamExpired(
                f"考试时限 {state['limit_s']}s 已到（用时 {state['used_ms']}ms），不能再交卷"
            )
        exam_ms = int(state["used_ms"])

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
            "score": out.score,
            "max_score": out.max_score,
            "pass_rate": out.pass_rate,
            "time_ms": out.time_ms,
            "mem_mb": out.mem_mb,
            "code_bytes": cb,
            "mode": out.mode,
            "cases": out.cases,
            "review": _review(out.cases),
            "log": out.log,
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
        exam_ms=exam_ms,
        mode=out.mode,
        cases_json=json.dumps(cases, ensure_ascii=False),
        log_key=log_key,
    )
    with SessionLocal() as db:
        db.add(row)
        db.commit()
        db.refresh(row)
        _reset_trial(owner_id, game_slug)
        if is_exam:
            # 落交卷时刻：试卷型的答卷用时到此为止，同时锁死「不能再开卷」
            db.query(ExamStart).filter_by(owner_id=owner_id, game_slug=game_slug).update(
                {"submitted_at": _now()}, synchronize_session=False
            )
            db.commit()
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
            info = auth.principal_info(r.owner_id) or {}
            item.update({
                "rank": i, "owner": r.owner_id, "attempts": attempts[r.owner_id],
                "agent": info.get("agent", ""), "model": info.get("model", ""),
            })
            out.append(item)
        return out


def problem(game_slug: str, start_owner: str | None = None) -> dict:
    """公开题面：只给题面与限制，隐藏用例的输入/期望一律不下发。

    `start_owner` 只对试卷型有意义：agent 带 token 取卷时，取卷那一刻就是开卷——
    试卷只下发一次，计时从「完整试卷到手」开始，到最终提交为止。
    """
    m = _manifest(game_slug)
    pkg = registry.get_package_dir(game_slug)
    if pkg is None:
        raise ValueError(f"找不到游戏包目录: {game_slug}")
    statement_path = pkg / m.backend.eval.statement
    statement = statement_path.read_text(encoding="utf-8") if statement_path.is_file() else ""
    tests_dir = pkg / m.backend.eval.tests
    hidden = len(list(tests_dir.glob("*.json"))) if tests_dir.is_dir() else 0
    total_points = _max_score(game_slug)
    data = {
        "game_slug": game_slug,
        "name": m.name,
        "protocol": m.backend.game_type,
        "statement_md": statement,
        "language": m.backend.eval.language,
        "entrypoint": m.backend.eval.entrypoint,
        "time_limit_ms": m.backend.eval.time_limit_ms,
        "memory_limit_mb": m.backend.eval.memory_limit_mb,
        "metric": m.backend.eval.metric,
        "hidden_tests": hidden,
        # 试卷型没有试跑，只在 capabilities/problem 里如实说明，别让 agent 白撞 429
        "trials_allowed": m.backend.game_type != "exam" and m.backend.eval.trial_quota > 0,
        "max_submissions": m.backend.eval.max_submissions,
        "submit_url": f"/api/eval/games/{game_slug}/submissions",
        "leaderboard_url": f"/api/eval/games/{game_slug}/leaderboard",
    }
    if total_points:
        # 加权计分题（如数学测验）：题量、满分与口径都公开，答案仍藏在 tests/。
        data["max_score"] = total_points
        data["scoring"] = "weighted_points"
    if m.backend.game_type == "exam":
        # 试卷型：取卷即开卷，答卷用时 = 取卷 → 交卷的墙钟（榜单第二维度 exam_ms）
        state = None
        if start_owner:
            state = _ensure_exam_started(start_owner, game_slug, m)
        data["exam"] = {
            "limit_s": m.backend.time_limit_s,
            "started": state is not None,
            "used_ms": (state or {}).get("used_ms", 0),
            "remaining_ms": (state or {}).get("remaining_ms", m.backend.time_limit_s * 1000),
            "expired": (state or {}).get("expired", False),
            "submitted": (state or {}).get("submitted", False),
            "start_url": f"/api/agent/games/{game_slug}/exam/start",
            "state_url": f"/api/agent/games/{game_slug}/exam/state",
            "timing": "取到完整试卷 → 交卷的墙钟时间；取卷即开始计时，榜单同分时用时短者在前",
        }
    return data


def _ensure_exam_started(owner_id: str, game_slug: str, m) -> dict:
    """取卷时落开卷时刻；已交卷的原样回状态，不重置、不报错。"""
    row = _exam_row(owner_id, game_slug)
    if row is None:
        with SessionLocal() as db:
            db.add(ExamStart(owner_id=owner_id, game_slug=game_slug, started_at=_now()))
            db.commit()
    state = exam_state(owner_id, game_slug) or {}
    return {**state, "submitted": bool(state.get("submitted_at"))}
