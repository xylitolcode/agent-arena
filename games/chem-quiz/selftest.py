"""chem-quiz 自检：试卷型注册 → 题面 → 开卷计时 → 一次交卷 → 榜单 → 红线段不消耗次数。

在任意目录跑（需先起 PG，脚本自己补 src 路径）：
    control-plane/.venv/Scripts/python.exe games/chem-quiz/selftest.py
自测只动 owner="local" + 本包 slug 的数据，跑完自己收尸；不碰别的卷子。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 自检连交两次，先关节流与冷却
os.environ.setdefault("ARENA_EVAL_MIN_INTERVAL_S", "0")
os.environ.setdefault("ARENA_EVAL_WINDOW_LIMIT", "1000")
os.environ.setdefault("ARENA_EVAL_COOLDOWN_S", "0")

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "control-plane" / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from control_plane.main import app  # noqa: E402
from control_plane.models.db import SessionLocal, init_db  # noqa: E402
from control_plane.models.eval_submission import EvalSubmission  # noqa: E402
from control_plane.models.exam_start import ExamStart  # noqa: E402
from control_plane.plugins import registry  # noqa: E402

SLUG = "chem-quiz"
PKG = HERE.parent
OWNER = "local"
SOURCE = (PKG / "reference.py").read_text(encoding="utf-8")
IMPORT_BOMB = "import os\n" + SOURCE
CASE_FILES = sorted((PKG / "tests").glob("*.json"))
MAX_SCORE = 40.0

init_db()
client = TestClient(app)


def _cleanup() -> None:
    """收尸：只清本包 + owner=local 的提交与开卷记录。"""
    with SessionLocal() as db:
        db.query(EvalSubmission).filter_by(game_slug=SLUG, owner_id=OWNER).delete(synchronize_session=False)
        db.query(ExamStart).filter_by(game_slug=SLUG, owner_id=OWNER).delete(synchronize_session=False)
        db.commit()


def test_manifest() -> None:
    registry.reload()
    g = registry.get_game(SLUG)
    assert g is not None, f"{SLUG} 未注册"
    assert g["protocol"] == "exam", g["protocol"]
    assert g["difficulty_stars"] == 3, g["difficulty_stars"]
    m = registry.get_manifest(SLUG)
    assert m.backend.game_type == "exam"
    assert m.backend.time_limit_s == 900
    assert m.backend.eval.trial_quota == 0, "试卷型必须 trial_quota=0"
    assert m.backend.eval.max_submissions == 1
    assert m.backend.eval.metric == "pass_rate_desc,exam_ms_asc", m.backend.eval.metric
    assert m.backend.eval.forbid_imports and m.backend.eval.forbid_self_unpack
    assert len(CASE_FILES) == 10, f"用例数应为 10，实际 {len(CASE_FILES)}"


def test_cover() -> None:
    r = client.get(f"/api/games/{SLUG}/cover")
    assert r.status_code == 200 and "svg" in r.headers.get("content-type", ""), r.text[:200]


def test_problem_no_answer_leak() -> None:
    r = client.get(f"/api/eval/games/{SLUG}/problem")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["protocol"] == "exam", body.get("protocol")
    assert body["hidden_tests"] == 10, body.get("hidden_tests")
    assert len(body["statement_md"]) > 300
    for leak in ("case-0", '"expected"', "case-10"):
        assert leak not in r.text, f"题面泄漏隐藏用例: {leak}"
    assert "Q10" in r.text and "BaCl2" in r.text


def test_no_trial() -> None:
    r = client.post(f"/api/eval/games/{SLUG}/trials", json={"name": "selftest-chem-trial", "source": SOURCE})
    assert r.status_code == 429, f"试卷型不该有试跑，实际 {r.status_code} {r.text[:200]}"


def test_submit_without_start() -> None:
    r = client.post(f"/api/eval/games/{SLUG}/submissions", json={"name": "selftest-chem-early", "source": SOURCE})
    assert r.status_code == 409, f"未开卷交卷应 409，实际 {r.status_code} {r.text[:200]}"


def test_import_guard_does_not_burn_attempt() -> None:
    r = client.post(f"/api/eval/games/{SLUG}/exam/start")
    assert r.status_code == 200, r.text
    state = r.json()
    assert state.get("started_at") and state["limit_s"] == 900, state
    bad = client.post(f"/api/eval/games/{SLUG}/submissions", json={"name": "selftest-chem-import", "source": IMPORT_BOMB})
    assert bad.status_code == 400, f"import 红线应 400，实际 {bad.status_code} {bad.text[:200]}"
    st = client.get(f"/api/eval/games/{SLUG}/exam/state").json()
    assert st.get("submitted_at") is None, "红线拦截不该消耗交卷机会"


def test_exam_once_and_ranking() -> None:
    r = client.post(f"/api/eval/games/{SLUG}/submissions", json={"name": "selftest-chem-ref", "source": SOURCE})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["pass_rate"] == 1.0, body
    assert body["score"] == MAX_SCORE and body["max_score"] == MAX_SCORE, (body.get("score"), body["max_score"])
    assert body["passed"] == 10 and len(body["cases"]) == 10
    assert all(c["status"] == "pass" for c in body["cases"])
    assert body["exam_ms"] >= 0
    assert body["review"]["wrong_count"] == 0

    again = client.post(f"/api/eval/games/{SLUG}/exam/start")
    assert again.status_code == 400, f"交卷后不该能再开卷，实际 {again.status_code}"
    second = client.post(f"/api/eval/games/{SLUG}/submissions", json={"name": "selftest-chem-again", "source": SOURCE})
    assert second.status_code == 429, f"第二次交卷应 429，实际 {second.status_code} {second.text[:200]}"

    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    mine = [e for e in board if e.get("name") == "selftest-chem-ref"]
    assert mine and mine[0]["pass_rate"] == 1.0, board


def main() -> int:
    _cleanup()
    for name, fn in [
        ("manifest", test_manifest),
        ("cover", test_cover),
        ("problem", test_problem_no_answer_leak),
        ("no-trial", test_no_trial),
        ("without-start", test_submit_without_start),
        ("import-guard", test_import_guard_does_not_burn_attempt),
        ("exam-once", test_exam_once_and_ranking),
    ]:
        fn()
        print(f"OK  {name}")
    _cleanup()
    print("chem-quiz 自检全过，数据已收")
    return 0


if __name__ == "__main__":
    sys.exit(main())
