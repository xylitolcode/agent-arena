"""回归：新手开局不能带出上一手摊牌底牌；高牌/普通摊牌不能标成 fold。

动作格式跟内核契约一致：[{"action": "CALL"}, {"action": "STAY"}, ...]
"""
import sys, importlib.util

spec = importlib.util.spec_from_file_location("th", "games/texas-holdem/engine.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["th"] = mod
spec.loader.exec_module(mod)


def run(seed, seats=2):
    eng = mod.TexasHoldem()
    st = eng.init(seed=seed, config={"starting_stack": 200, "sb": 1, "bb": 2, "max_hands": 12}, seats=seats)
    labels, leaks = set(), []
    for _ in range(800):
        if eng.is_terminal(st):
            break
        seat = st.to_act
        legal = eng.observe(st, seat)["legal_actions"]
        mv = "CHECK" if "CHECK" in legal else ("CALL" if "CALL" in legal else "FOLD")
        acts = [{"action": (mv if i == seat else "STAY")} for i in range(seats)]
        st = eng.step(st, acts)
        obs = eng.observe(st, 0)["visible"]
        if obs["street"] != mod.SHOWDOWN and any(p["cards"] for p in obs["players"]):
            leaks.append((seed, obs["street_name"]))
        if st.last_result and st.street == mod.SHOWDOWN:
            labels.add(st.last_result[1])
    return labels, leaks


all_labels, all_leaks = set(), []
for s in range(10):
    lb, lk = run(s)
    all_labels |= lb
    all_leaks += lk

assert not all_leaks, f"底牌泄漏：{all_leaks[:5]}"
assert all_labels - {"fold"}, "摊牌只手牌型标签丢了"
print("摊牌标签:", sorted(all_labels))
print("OK：无底牌泄漏、摊牌牌型齐全")
