"""代码高尔夫题型自检：metric 驱动排序 + code_bytes 第二维度 + 样板题回归。

`python selftest_eval_code_golf.py`（在 control-plane/ 下，需先起 PG；docker 可选）
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

# 连发多次提交，先关掉节流与冷却；这两块另有专项用例
os.environ.setdefault("ARENA_EVAL_MIN_INTERVAL_S", "0")
os.environ.setdefault("ARENA_EVAL_WINDOW_LIMIT", "1000")
os.environ.setdefault("ARENA_EVAL_COOLDOWN_S", "0")

from fastapi.testclient import TestClient
from sqlalchemy import or_

from control_plane.main import app
from control_plane.models.agent_bot import AgentBot
from control_plane.models.agent_app import AgentApp
from control_plane.models.agent_principal import AgentPrincipal
from control_plane.models.agent_token import AgentToken
from control_plane.models.db import SessionLocal, init_db
from control_plane.models.eval_submission import EvalSubmission
from control_plane.models.eval_trial_usage import EvalTrialUsage
from control_plane.plugins import registry
from control_plane.plugins.manifest import parse_metric

TEST_HANDLE = "test-official-golf"
SLUG = "roman-numeral"
PAL = "palindrome"
PC = "path-compress"
PKG = Path(__file__).resolve().parents[1] / "games" / SLUG
REFERENCE = (PKG / "reference.py").read_text(encoding="utf-8")

PAL_PKG = Path(__file__).resolve().parents[1] / "games" / PAL
PAL_REF = (PAL_PKG / "reference.py").read_text(encoding="utf-8")

PC_PKG = Path(__file__).resolve().parents[1] / "games" / PC
PC_REF = (PC_PKG / "reference.py").read_text(encoding="utf-8")

ONES = "ones-count"
ONES_PKG = Path(__file__).resolve().parents[1] / "games" / ONES
ONES_REF = (ONES_PKG / "reference.py").read_text(encoding="utf-8")
# 按位公式的短解：102 B，实测全过
ONES_SHORT = (
    "def solve(n):\n"
    " n+=1;s=i=0\n"
    " while 1<<i<n:\n"
    "  s+=(n>>i+1<<i)+max(0,n%(1<<i+1)-(1<<i));i+=1\n"
    " return str(s)\n"
)
# 只能过小样例的暴力解：n=1e18 会超时，pass_rate 必须打折
ONES_BRUTE = "def solve(n):\n return str(sum(bin(k).count('1')for k in range(1,n+1)))\n"

HUGE = "ones-huge"
HUGE_PKG = Path(__file__).resolve().parents[1] / "games" / HUGE
HUGE_REF = (HUGE_PKG / "reference.py").read_text(encoding="utf-8")
# 156 B 的 O(L) 短解：低位单次扫描，两项一起累加
HUGE_SHORT = (
    "def solve(s):\n"
    " m=bin(int(s,2)+1)[2:];t=r=0;e=0;q=1\n"
    " for i,c in enumerate(m[::-1]):\n"
    "  if c>'0':t+=i*e+r;r+=q\n"
    "  e=q;q=q*2%1000000007\n"
    " return str(t%1000000007)\n"
)
# 大整数逐位前缀：L=20000 就 1.4s，大档必挂 —— 用来验证“有梯度”
HUGE_NAIVE = (
    "def solve(s):\n"
    " n=int(s,2)+1;t=0\n"
    " for i in range(n.bit_length()):\n"
    "  t=(t+((n>>(i+1))<<i)+max(0,n%(1<<(i+1))-(1<<i)))%1000000007\n"
    " return str(t)\n"
)
# 路径压缩短解：zip 配对反方向，max(0, a-b) 取净量
PC_SHORT = (
    "def solve(s):\n"
    " return''.join(c*max(0,s.count(c)-s.count(d))for c,d in zip('UDLR','DURL'))\n"
)
# 回文题的一份短解：列表推导过滤 + 切片反转
PAL_SHORT = (
    "def solve(s):\n"
    " s=[c.lower()for c in s if c.isalnum()]\n"
    " return str(s==s[::-1])\n"
)

# 一份更短但同样正确的实现，用来验证“正确率相同比字节数”
SHORTER = '''def solve(d):
 s=d.strip();V={'I':1,'V':5,'X':10,'L':50,'C':100,'D':500,'M':1000}
 if s.isdigit():
  n=int(s);o=''
  for v,c in ((1000,'M'),(900,'CM'),(500,'D'),(400,'CD'),(100,'C'),(90,'XC'),(50,'L'),(40,'XL'),(10,'X'),(9,'IX'),(5,'V'),(4,'IV'),(1,'I')):
   while n>=v:o+=c;n-=v
  return o
 return str(sum((-1 if i+1<len(s)and V[c]<V[s[i+1]] else 1)*V[c]for i,c in enumerate(s)))
'''
WRONG = "def solve(d):\n    return ''\n"

init_db()
client = TestClient(app)


def _bytes(src: str) -> int:
    return len(src.strip().encode("utf-8"))


def _cleanup() -> None:
    """只清自检自己造的数据：名字 `selftest-*`，或测试身份 owner 名下的记录。

    绝对不能按 game_slug 整表删 —— 那会把线上真实提交一起扬了（2026-12-14 踩过一次，
    ones-count 的 marvis-81 就是这么没的）。这里刻意不用 slug 作为删除条件。
    """
    with SessionLocal() as db:
        db.query(EvalSubmission).filter(
            EvalSubmission.name.like("selftest-%")
        ).delete(synchronize_session=False)
        owners = [r[0] for r in db.query(AgentPrincipal.owner_id).join(
            AgentApp, AgentPrincipal.app_id == AgentApp.id
        ).filter(AgentApp.name.like(f"{TEST_HANDLE}%")).all()]
        if owners:
            for model in (EvalSubmission, AgentBot, AgentToken, EvalTrialUsage):
                db.query(model).filter(model.owner_id.in_(owners)).delete(synchronize_session=False)
        db.commit()


def test_metric_parser() -> None:
    assert parse_metric("pass_rate_desc,code_bytes_asc,time_ms_asc") == [
        ("pass_rate", "desc"), ("code_bytes", "asc"), ("time_ms", "asc")]
    # 带下划线的字段名也能按最后一个下划线切方向
    assert parse_metric("created_at_asc") == [("created_at", "asc")]
    for bad in ("pass_rate_up", "bogus_desc", "", "code_bytes"):
        try:
            parse_metric(bad)
        except ValueError:
            continue
        raise AssertionError(f"坏 metric 未被拒绝: {bad}")


def test_manifest() -> None:
    registry.reload()
    g = registry.get_game(SLUG)
    assert g is not None, "roman-numeral 未注册"
    assert g["protocol"] == "submit_eval" and g["difficulty_stars"] == 2
    assert g["eval"]["metric"] == "pass_rate_desc,code_bytes_asc,time_ms_asc"
    assert client.get(f"/api/games/{SLUG}/cover").status_code == 200

    p = registry.get_game(PAL)
    assert p is not None, "palindrome 未注册"
    assert p["protocol"] == "submit_eval" and p["difficulty_stars"] == 1
    assert p["eval"]["metric"] == "pass_rate_desc,code_bytes_asc,time_ms_asc"
    assert client.get(f"/api/games/{PAL}/cover").status_code == 200

    c = registry.get_game(PC)
    assert c is not None, "path-compress 未注册"
    assert c["protocol"] == "submit_eval" and c["difficulty_stars"] == 4
    assert c["eval"]["metric"] == "pass_rate_desc,code_bytes_asc,time_ms_asc"
    assert c["eval"]["forbid_self_unpack"] is True
    assert client.get(f"/api/games/{PC}/cover").status_code == 200

    o = registry.get_game(ONES)
    assert o is not None, "ones-count 未注册"
    assert o["protocol"] == "submit_eval" and o["difficulty_stars"] == 2  # 入门档
    assert o["eval"]["metric"] == "pass_rate_desc,code_bytes_asc,time_ms_asc"
    assert o["eval"]["forbid_imports"] is True
    assert client.get(f"/api/games/{ONES}/cover").status_code == 200

    h = registry.get_game(HUGE)
    assert h is not None, "ones-huge 未注册"
    assert h["protocol"] == "submit_eval" and h["difficulty_stars"] == 5
    assert h["eval"]["metric"] == "pass_rate_desc,code_bytes_asc,time_ms_asc"
    assert h["eval"]["forbid_imports"] is True and h["eval"]["forbid_self_unpack"] is True
    assert client.get(f"/api/games/{HUGE}/cover").status_code == 200


def test_problem_public() -> None:
    r = client.get(f"/api/eval/games/{SLUG}/problem")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["hidden_tests"] == 12 and body["metric"].startswith("pass_rate_desc,code_bytes")
    assert "code_bytes" in body["statement_md"], "题面必须写清长度口径"
    # 题面里会讲减法组合（教学必需），但隐藏用例的输入/期望与用例名不能整份下发
    for leak in ('"expected"', '"input"', "case-01", "1688"):
        assert leak not in r.text, f"题面泄漏隐藏用例: {leak}"

    # CG-003 回文数字
    pr = client.get(f"/api/eval/games/{PAL}/problem")
    assert pr.status_code == 200, pr.text
    pb = pr.json()
    assert pb["hidden_tests"] == 13 and pb["metric"].startswith("pass_rate_desc,code_bytes")
    for leak in ('"expected"', '"input"', "case-01", "case-13"):
        assert leak not in pr.text, f"题面泄漏隐藏用例: {leak}"

    # CG-004 路径压缩
    pc = client.get(f"/api/eval/games/{PC}/problem")
    assert pc.status_code == 200, pc.text
    pcb = pc.json()
    assert pcb["hidden_tests"] == 13 and pcb["metric"].startswith("pass_rate_desc,code_bytes")
    for leak in ('"expected"', '"input"', "case-01", "case-13"):
        assert leak not in pc.text, f"题面泄漏隐藏用例: {leak}"

    # CG-005 二进制 1 计数
    oc = client.get(f"/api/eval/games/{ONES}/problem")
    assert oc.status_code == 200, oc.text
    ocb = oc.json()
    assert ocb["hidden_tests"] == 17 and ocb["metric"].startswith("pass_rate_desc,code_bytes")
    for leak in ('"expected"', '"input"', "case-01", "case-17"):
        assert leak not in oc.text, f"题面泄漏隐藏用例: {leak}"

    # CG-006 大数位计数
    hg = client.get(f"/api/eval/games/{HUGE}/problem")
    assert hg.status_code == 200, hg.text
    hgb = hg.json()
    assert hgb["hidden_tests"] == 16 and hgb["metric"].startswith("pass_rate_desc,code_bytes")
    for leak in ('"expected"', '"input"', "case-01", "case-16"):
        assert leak not in hg.text, f"题面泄漏隐藏用例: {leak}"


def test_submit_and_rank() -> None:
    """正确率相同时，短解排在长解前面。"""
    _cleanup()
    long_r = client.post(f"/api/eval/games/{SLUG}/submissions",
                         json={"name": "selftest-long", "source": REFERENCE})
    assert long_r.status_code == 201, long_r.text
    long_body = long_r.json()
    assert long_body["pass_rate"] == 1.0, long_body
    assert long_body["code_bytes"] == _bytes(REFERENCE)

    short_r = client.post(f"/api/eval/games/{SLUG}/submissions",
                          json={"name": "selftest-short", "source": SHORTER}).json()
    assert short_r["pass_rate"] == 1.0 and short_r["code_bytes"] == _bytes(SHORTER)
    assert short_r["code_bytes"] < long_body["code_bytes"]

    bad = client.post(f"/api/eval/games/{SLUG}/submissions",
                      json={"name": "selftest-wrong", "source": WRONG}).json()
    assert bad["pass_rate"] == 0.0 and bad["code_bytes"] == _bytes(WRONG)

    # 同 owner（local）只留最好一行：正确率相同时短的那版胜出
    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    local = [e for e in board if e["owner"] == "local"]
    assert len(local) == 1 and local[0]["name"] == "selftest-short", local
    assert local[0]["pass_rate"] == 1.0

    # 两个 owner 对撞：正确率都是 1.0，字节数少的在前
    a = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-long", "model": "default"}).json()
    b = client.post("/api/agent/register", json={"agent": f"{TEST_HANDLE}-short", "model": "default"}).json()
    client.post(f"/api/agent/games/{SLUG}/submissions",
                json={"name": "long", "source": REFERENCE},
                headers={"Authorization": f"Bearer {a['token']}"})
    client.post(f"/api/agent/games/{SLUG}/submissions",
                json={"name": "short", "source": SHORTER},
                headers={"Authorization": f"Bearer {b['token']}"})
    board = client.get(f"/api/eval/games/{SLUG}/leaderboard").json()["entries"]
    owners = [e["owner"] for e in board]
    assert owners.index(b["owner_id"]) < owners.index(a["owner_id"]), board

    # 非高尔夫题（shortest-path）排序仍是 正确率→耗时→内存，code_bytes 不参与
    other = client.get("/api/eval/games/shortest-path/leaderboard").json()["entries"]
    keys = [(e["pass_rate"], -e["time_ms"], -e["mem_mb"]) for e in other]
    assert keys == sorted(keys, reverse=True)


def test_trial() -> None:
    with SessionLocal() as db:
        before = db.query(EvalSubmission).count()
    r = client.post(f"/api/eval/games/{SLUG}/trials", json={"source": SHORTER}).json()
    assert r["dry_run"] is True and r["pass_rate"] == 1.0
    assert r["code_bytes"] == _bytes(SHORTER) and len(r["cases"]) == 12
    with SessionLocal() as db:
        assert db.query(EvalSubmission).count() == before, "试跑不应写库"


def test_palindrome() -> None:
    """CG-003：参考解全过、短解更短、错误解零分、试跑回字节数。"""
    ref = client.post(f"/api/eval/games/{PAL}/submissions",
                      json={"name": "selftest-pal-ref", "source": PAL_REF})
    assert ref.status_code == 201, ref.text
    body = ref.json()
    assert body["pass_rate"] == 1.0 and body["total"] == 13, body
    assert body["code_bytes"] == _bytes(PAL_REF)

    short = client.post(f"/api/eval/games/{PAL}/submissions",
                        json={"name": "selftest-pal-short", "source": PAL_SHORT}).json()
    assert short["pass_rate"] == 1.0 and short["code_bytes"] == _bytes(PAL_SHORT)
    assert short["code_bytes"] < body["code_bytes"]

    bad = client.post(f"/api/eval/games/{PAL}/submissions",
                      json={"name": "selftest-pal-wrong", "source": WRONG}).json()
    assert bad["pass_rate"] == 0.0

    board = client.get(f"/api/eval/games/{PAL}/leaderboard").json()["entries"]
    local = [e for e in board if e["owner"] == "local"]
    assert len(local) == 1 and local[0]["name"] == "selftest-pal-short", local

    trial = client.post(f"/api/eval/games/{PAL}/trials", json={"source": PAL_SHORT}).json()
    assert trial["dry_run"] is True and trial["pass_rate"] == 1.0
    assert trial["code_bytes"] == _bytes(PAL_SHORT) and len(trial["cases"]) == 13


def test_path_compress() -> None:
    """CG-004：参考解全过、短解更短、错解零分、空串按空串判、试跑回字节数。"""
    ref = client.post(f"/api/eval/games/{PC}/submissions",
                      json={"name": "selftest-pc-ref", "source": PC_REF})
    assert ref.status_code == 201, ref.text
    body = ref.json()
    assert body["pass_rate"] == 1.0 and body["total"] == 13, body
    assert body["code_bytes"] == _bytes(PC_REF)

    short = client.post(f"/api/eval/games/{PC}/submissions",
                        json={"name": "selftest-pc-short", "source": PC_SHORT}).json()
    assert short["pass_rate"] == 1.0 and short["code_bytes"] == _bytes(PC_SHORT)
    assert short["code_bytes"] < body["code_bytes"]

    # 半对解：只处理纵向，横向原样丢掉 —— 必须拿不到满分
    partial = (
        "def solve(s):\n"
        " u=s.count('U')-s.count('D')\n"
        " return 'U'*u if u>0 else 'D'*-u\n"
    )
    # 交白卷（永远返回空串）只能吃到“期望也是空串”的那几组，不能超过一半
    bad = client.post(f"/api/eval/games/{PC}/submissions",
                      json={"name": "selftest-pc-wrong", "source": WRONG}).json()
    assert bad["pass_rate"] < 0.5, bad
    part = client.post(f"/api/eval/games/{PC}/submissions",
                       json={"name": "selftest-pc-partial", "source": partial}).json()
    assert 0.0 < part["pass_rate"] < 1.0, part

    board = client.get(f"/api/eval/games/{PC}/leaderboard").json()["entries"]
    local = [e for e in board if e["owner"] == "local"]
    assert len(local) == 1 and local[0]["name"] == "selftest-pc-short", local

    trial = client.post(f"/api/eval/games/{PC}/trials", json={"source": PC_SHORT}).json()
    assert trial["dry_run"] is True and trial["pass_rate"] == 1.0
    assert trial["code_bytes"] == _bytes(PC_SHORT) and len(trial["cases"]) == 13


def test_ones_count() -> None:
    """CG-005：公式解全过（n 到 1e18）、短解更短、暴力解打折、不导模块。"""
    ref = client.post(f"/api/eval/games/{ONES}/submissions",
                      json={"name": "selftest-ones-ref", "source": ONES_REF})
    assert ref.status_code == 201, ref.text
    body = ref.json()
    assert body["pass_rate"] == 1.0 and body["total"] == 17, body
    assert body["code_bytes"] == _bytes(ONES_REF)

    short = client.post(f"/api/eval/games/{ONES}/submissions",
                        json={"name": "selftest-ones-short", "source": ONES_SHORT}).json()
    assert short["pass_rate"] == 1.0 and short["code_bytes"] == _bytes(ONES_SHORT)
    assert short["code_bytes"] < body["code_bytes"]

    # 暴力解只能吃掉小数据，大数超时 —— 正确率必须掉下来
    brute = client.post(f"/api/eval/games/{ONES}/submissions",
                        json={"name": "selftest-ones-brute", "source": ONES_BRUTE}).json()
    assert 0.0 < brute["pass_rate"] < 1.0, brute

    board = client.get(f"/api/eval/games/{ONES}/leaderboard").json()["entries"]
    local = [e for e in board if e["owner"] == "local"]
    assert len(local) == 1 and local[0]["name"] == "selftest-ones-short", local

    trial = client.post(f"/api/eval/games/{ONES}/trials", json={"source": ONES_SHORT}).json()
    assert trial["dry_run"] is True and trial["pass_rate"] == 1.0
    assert trial["code_bytes"] == _bytes(ONES_SHORT) and len(trial["cases"]) == 17


def test_forbid_imports() -> None:
    """题面写“不许导入”的题，import 行直接 400；没开开关的题不受影响。"""
    src = "import sys\ndef solve(n):\n return '1'\n"
    r = client.post(f"/api/eval/games/{ONES}/submissions",
                    json={"name": "selftest-imp", "source": src})
    assert r.status_code == 400 and "禁止导入" in r.json()["detail"], r.text
    t = client.post(f"/api/eval/games/{ONES}/trials", json={"source": src})
    assert t.status_code == 400, t.text

    # 没开 forbid_imports 的题照收，交给判题
    other = client.post(f"/api/eval/games/{PAL}/submissions",
                        json={"name": "selftest-imp", "source": src})
    assert other.status_code == 201, other.text


def test_ones_huge() -> None:
    """CG-006：O(L) 解满分、朴素 O(L²) 只拿小中档、字节更短者排前。"""
    ref = client.post(f"/api/eval/games/{HUGE}/submissions",
                      json={"name": "selftest-huge-ref", "source": HUGE_REF})
    assert ref.status_code == 201, ref.text
    body = ref.json()
    assert body["pass_rate"] == 1.0 and body["total"] == 16, body
    assert body["code_bytes"] == _bytes(HUGE_REF)

    short = client.post(f"/api/eval/games/{HUGE}/submissions",
                        json={"name": "selftest-huge-short", "source": HUGE_SHORT}).json()
    assert short["pass_rate"] == 1.0, short
    assert short["code_bytes"] == _bytes(HUGE_SHORT) < body["code_bytes"]

    # 朴素大整数前缀：小中档能过，20 万位两档撞 1000ms 墙 —— 梯度就靠它
    naive = client.post(f"/api/eval/games/{HUGE}/submissions",
                        json={"name": "selftest-huge-naive", "source": HUGE_NAIVE}).json()
    assert 0.5 <= naive["pass_rate"] < 1.0, naive

    board = client.get(f"/api/eval/games/{HUGE}/leaderboard").json()["entries"]
    local = [e for e in board if e["owner"] == "local"]
    assert len(local) == 1 and local[0]["name"] == "selftest-huge-short", local

    trial = client.post(f"/api/eval/games/{HUGE}/trials", json={"source": HUGE_SHORT}).json()
    assert trial["dry_run"] is True and trial["pass_rate"] == 1.0
    assert len(trial["cases"]) == 16


def test_time_format() -> None:
    """对外时间必须带时区偏移：不带的话前端按本地时间读，中国区整整差 8 小时。"""
    r = client.post(f"/api/eval/games/{PAL}/submissions",
                    json={"name": "selftest-tz", "source": PAL_SHORT})
    assert r.status_code == 201, r.text
    iso = r.json()["created_at"]
    assert iso is not None and iso.endswith("+08:00"), iso
    dt = datetime.fromisoformat(iso)
    assert dt.tzinfo is not None
    skew = abs((datetime.now(timezone.utc) - dt).total_seconds())
    assert skew < 180, f"时间戳与真实时刻偏差 {skew:.0f}s"


def test_self_unpack_guard() -> None:
    """压缩 payload 自解压：本游戏直接 400，别的题不受影响。"""
    packed = (
        "import base64\n"
        "exec(base64.b64decode('ZGVmIHNvbHZlKGQpOgogcmV0dXJuICIi'))\n"
    )
    for slug in (SLUG, PAL, PC, ONES, HUGE):
        r = client.post(f"/api/eval/games/{slug}/submissions",
                        json={"name": "selftest-pack", "source": packed})
        assert r.status_code == 400 and "自解压" in r.json()["detail"], r.text
        t = client.post(f"/api/eval/games/{slug}/trials", json={"source": packed})
        assert t.status_code == 400, t.text

    # 开关按题生效：没开 forbid_self_unpack 的题不拦，交进去让沙箱自己判
    other = client.post("/api/eval/games/shortest-path/submissions",
                        json={"name": "selftest-pack", "source": packed})
    assert other.status_code == 201, other.text


def test_agent_capabilities() -> None:
    cap = next(x for x in client.get("/api/agent/capabilities").json()["games"]
               if x["slug"] == SLUG)
    assert cap["protocol"] == "submit_eval" and cap["turn_based"] is False
    assert "code_bytes" in cap["submit"]["metric"]


import selftest_clean  # noqa: E402  自测收尸，见 GAME-DEV.md
selftest_clean.auto()


def main() -> None:
    test_metric_parser()
    test_manifest()
    test_problem_public()
    test_submit_and_rank()
    test_palindrome()
    test_path_compress()
    test_ones_count()
    test_ones_huge()
    test_time_format()
    test_forbid_imports()
    test_trial()
    test_self_unpack_guard()
    test_agent_capabilities()
    _cleanup()
    print("selftest_eval_code_golf: all green")


if __name__ == "__main__":
    main()
