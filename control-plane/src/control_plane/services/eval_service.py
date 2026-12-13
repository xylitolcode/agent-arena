"""提交评测服务：校验题目 → 沙箱跑隐藏用例 → 落库 → 字典序榜单。

协议见 docs/guides/09：SubmitEval 不走 tick 循环，制品进评测沙箱，
产出 (pass_rate, time_ms, mem_mb)；源码只落库给 owner 自见，公开响应不回传。
"""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from ..plugins import registry
from ..models.db import SessionLocal
from ..models.eval_submission import EvalSubmission
from .eval_sandbox import run_eval

MAX_SOURCE_BYTES = 200_000
EVAL_DIR = Path(os.environ.get("ARENA_MATCH_DIR", Path(__file__).resolve().parents[3] / "matches")) / "eval"

_RANK_ORDER = "pass_rate desc, time_ms asc, mem_mb asc, created_at asc"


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
        "mode": row.mode,
        "created_at": row.created_at.isoformat(),
    }
    if include_cases:
        data["cases"] = json.loads(row.cases_json or "[]")
    return data


def submit(game_slug: str, owner_id: str, name: str, source: str) -> dict:
    """同步评测一次提交。异常只抛 ValueError（参数/题目问题），沙箱错误落 status。"""
    m = _manifest(game_slug)
    name = (name or "").strip()
    if not 1 <= len(name) <= 64:
        raise ValueError("name 长度需在 1..64")
    if not source or not source.strip():
        raise ValueError("source 不能为空")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise ValueError(f"源码超过 {MAX_SOURCE_BYTES} 字节上限")

    pkg = registry.get_package_dir(game_slug)
    if pkg is None:
        raise ValueError(f"找不到游戏包目录: {game_slug}")

    out = run_eval(pkg, m.backend.eval, m.backend.judge, source)

    submission_id = "e_" + uuid.uuid4().hex[:12]
    cases = out.cases
    log_key = f"eval/{submission_id}.json"
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    (EVAL_DIR / f"{submission_id}.json").write_text(
        json.dumps({"submission_id": submission_id, "game_slug": game_slug, **out.as_dict()},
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
        mode=out.mode,
        cases_json=json.dumps(cases, ensure_ascii=False),
        log_key=log_key,
    )
    with SessionLocal() as db:
        db.add(row)
        db.commit()
        db.refresh(row)
        return _view(row, include_cases=True)


def get_submission(submission_id: str) -> dict | None:
    with SessionLocal() as db:
        row = db.query(EvalSubmission).filter_by(submission_id=submission_id).one_or_none()
        return _view(row, include_cases=True) if row else None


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
    """字典序排名：pass_rate 降序 → time_ms 升序 → mem_mb 升序 → 先提交。

    同一 (owner, name) 只取最好的一次，避免自己刷榜把榜单灌满。
    """
    with SessionLocal() as db:
        rows = (
            db.query(EvalSubmission)
            .filter(EvalSubmission.game_slug == game_slug, EvalSubmission.status == "ok")
            .order_by(EvalSubmission.pass_rate.desc(),
                      EvalSubmission.time_ms.asc(),
                      EvalSubmission.mem_mb.asc(),
                      EvalSubmission.created_at.asc())
            .all()
        )
        best: dict[tuple[str, str], EvalSubmission] = {}
        for r in rows:
            best.setdefault((r.owner_id, r.name), r)
        ordered = list(best.values())[:limit]
        out = []
        for i, r in enumerate(ordered, start=1):
            item = _view(r)
            item.update({"rank": i, "owner": r.owner_id})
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
