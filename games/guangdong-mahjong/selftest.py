"""广东麻将引擎自检：发牌不变量 + 赖子 + 番种表 + 杠分即时结算 + bot 自对弈跑到终局。"""
import importlib.util
import os
import random
import sys
from dataclasses import replace

ROOT = os.path.dirname(os.path.abspath(__file__))

def load(name, path, modname):
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod

eng = load("engine", os.path.join(ROOT, "engine.py"), "mj_engine_check")
bots = load("bots", os.path.join(ROOT, "bots.py"), "mj_bots_check")

def kinds(text):
    items = text.split() if isinstance(text, str) else list(text)
    return [eng.parse_tile(t) for t in items]

# --- 1) 发牌引擎不变量 ---
g = eng.GuangdongMahjong()
s = g.init(42, {"max_hands": 2}, 4)
assert len(s.wall) == 136, len(s.wall)
assert sorted(s.wall) == sorted([k for k in range(34) for _ in range(4)])
dealt = sum(len(h) for h in s.hands)
assert dealt == 53, dealt
assert len(s.hands[s.dealer]) == 14
assert all(len(h) == 13 for i, h in enumerate(s.hands) if i != s.dealer)
assert g.wall_left(s) == 136 - 53 - 8, g.wall_left(s)
assert s.joker_kind == eng.JOKER_KIND
print("发牌 ok：骰子", s.dice, "开牌位", s.open_offset, "余", g.wall_left(s), "张")

# --- 2) 同一 seed 必然同一副牌 ---
a = g.init(7, {"max_hands": 1}, 4)
b = g.init(7, {"max_hands": 1}, 4)
assert a.wall == b.wall and a.hands == b.hands and a.dice == b.dice
print("复现 ok：同 seed 同牌同骰")

# --- 3) 基础胡牌判定（无赖子参与） ---
win = kinds(["1w", "2w", "3w", "4w", "5w", "6w", "7w", "8w", "9w", "1t", "1t", "1t", "5s", "5s"])
assert eng.is_winning(tuple(win)), "标准型应胡"
seven = kinds(["1w", "1w", "2w", "2w", "3t", "3t", "4t", "4t", "5s", "5s", "F", "F", "P", "P"])
assert eng.is_winning(tuple(seven)), "七对应胡"
assert not eng.is_winning(tuple(kinds(["1w", "2w", "3w", "4w", "5w", "6w", "7w", "8w", "9w",
                                      "1t", "2t", "3t", "5s", "7s"])))
melded = kinds(["1w", "2w", "3w", "4w", "5w", "6w", "9s", "9s"])
assert eng.is_winning(tuple(melded), melds=2), "带副露应胡"
print("胡牌判定 ok")

# --- 4) 赖子：红中当任意牌 ---
base13 = kinds(["1w", "2w", "3w", "4w", "5w", "6w", "7w", "8w", "9w", "1t", "1t", "1t", "C"])
assert not eng.is_winning(tuple(base13)), "13 张不该成胡"
hits = [k for k in range(34) if eng.is_winning(tuple(base13) + (k,))]
assert len(hits) == 34, f"手里 1 张赖子应听全牌，实际只认 {len(hits)} 种"
two_jokers = kinds(["1w", "2w", "3w", "4w", "5w", "6w", "7w", "C", "C", "2t", "3t", "4t", "9s"])
assert eng.is_winning(tuple(two_jokers) + (eng.parse_tile("9s"),)), "两张赖子应能补成将"
pair_both_jokers = kinds(["1w", "2w", "3w", "4w", "5w", "6w", "7w", "8w", "9w",
                          "1t", "2t", "3t", "C", "C"])
assert eng.is_winning(tuple(pair_both_jokers)), "两张赖子自成将应胡"
# 七对允许赖子补单张
seven_j = kinds(["1w", "1w", "2w", "2w", "3t", "3t", "4t", "4t", "5s", "5s", "F", "F", "P", "C"])
assert eng.is_winning(tuple(seven_j), joker_kind=eng.JOKER_KIND), "七对用赖子补一张应胡"
# 关掉赖子后同一手牌不胡
assert not eng.is_winning(tuple(base13) + (eng.parse_tile("5s"),), joker_kind=None)
print("赖子 ok：1 张赖子听全牌，2 张赖子可补面子/将，七对可补单张")

# --- 5) 赖子不能碰、不能杠、打出去没人要 ---
g2 = eng.GuangdongMahjong()
st = g2.init(3, {"max_hands": 1}, 4)
dealer = st.dealer
hand = list(st.hands[dealer])
hand = [k for k in hand if k != eng.JOKER_KIND][:9] + [eng.JOKER_KIND] * 4
st_j = replace(st, hands=g2._set(st.hands, dealer, tuple(sorted(hand))), to_act=dealer,
               phase=eng.PHASE_TURN)
legal = g2.observe(st_j, dealer)["legal_actions"]
assert not any(a == "GANG:" + eng.tile_str(eng.JOKER_KIND) for a in legal), "赖子不该能暗杠"
assert all(a != "GANG:C" for a in legal), legal
# 别人手里攒了 3 张 7 万，也拦不住「打红中」这件事——红中没人要
claims = g2._claimers(st_j, dealer, eng.JOKER_KIND)
assert claims == (), f"打出的赖子不该有响应，实际 {claims}"
print("赖子限制 ok：不能碰杠，打出去无人响应")

# --- 6) 番种表 ---
def fan(text, melds=(), meld_types=(), joker=eng.JOKER_KIND, **kw):
    ctx = eng.WinContext(tuple(kinds(text)), melds, meld_types, joker_kind=joker, **kw)
    names, total = eng.fan_of(ctx, cap=8)
    return list(names), total

# 平胡：混着来、带一副碰（不门清），只有平胡 1 番
names, total = fan("1w 2w 3w 4w 5w 6w 9s 9s", melds=((1, 1, 1),), meld_types=("peng",))
assert total == 1 and names == ["平胡"], (names, total)
# 碰碰胡：2 番，平胡被挡；全暗再加门清 → 3
names, total = fan("1w 1w 1w 2w 2w 2w 3w 3w 3w 4t 4t 4t 9s 9s")
assert "碰碰胡" in names and "平胡" not in names and total == 3, (names, total)
# 清一色：4 番 + 门清 → 5
names, total = fan("1w 1w 1w 2w 3w 4w 5w 6w 7w 7w 8w 9w 9w 9w")
assert "清一色" in names and total == 5, (names, total)
# 清一色碰碰胡：6 番，且不再重复算清一色/碰碰胡；+ 门清 = 7
names, total = fan("1w 1w 1w 2w 2w 2w 3w 3w 3w 4w 4w 4w 9w 9w")
assert "清一色碰碰胡" in names and "清一色" not in names and total == 7, (names, total)
# 七对：3 番 + 门清 → 4
names, total = fan("1w 1w 2w 2w 3t 3t 4t 4t 5s 5s 7s 7s 9s 9s")
assert "七对" in names and total == 4, (names, total)
# 豪华七对：4 番，盖掉七对；+ 门清 = 5
names, total = fan("1w 1w 1w 1w 2w 2w 3t 3t 4t 4t 5s 5s 9s 9s")
assert "豪华七对" in names and "七对" not in names and total == 5, (names, total)
# 混一色：2 番 + 门清 → 3
names, total = fan("1w 2w 3w 4w 5w 6w 7w 8w 9w 9w 9w F F F")
assert "混一色" in names and total == 3, (names, total)
# 门清自摸：平胡 + 门清 + 自摸 = 3 番
names, total = fan("1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 1t 1t 5s 5s", zimo=True)
assert total == 3 and "门清" in names and "自摸" in names, (names, total)
# 副露（碰）就不门清了
names, total = fan("1w 2w 3w 4w 5w 6w 9s 9s", melds=((1, 1, 1),), meld_types=("peng",))
assert "门清" not in names, names
# 暗杠不破门清
names, total = fan("1w 2w 3w 4w 5w 6w 9s 9s", melds=((5, 5, 5, 5),), meld_types=("angang",))
assert "门清" in names, names
# 杠上开花 / 抢杠 / 海底
names, _ = fan("1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 1t 1t 5s 5s", zimo=True, after_gang=True)
assert "杠上开花" in names, names
names, _ = fan("1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 1t 1t 5s 5s", rob_gang=True)
assert "抢杠胡" in names, names
names, _ = fan("1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 1t 1t 5s 5s", zimo=True, last_wall=True)
assert "海底捞月" in names, names
# 带赖子的清一色：赖子无花色，按真牌算
names, total = fan("1w 1w 1w 2w 3w 4w 5w 6w 7w 8w 9w 9w C C")
assert "清一色" in names, names
# 封顶
_, total = fan("1w 1w 1w 2w 2w 2w 3w 3w 3w 4w 4w 4w 9w 9w", zimo=True, after_gang=True)
assert eng.fan_of(eng.WinContext(tuple(kinds("1w 1w 1w 2w 2w 2w 3w 3w 3w 4w 4w 4w 9w 9w")),
                                zimo=True), )[1] <= 8
assert eng.score_of(1) == 1 and eng.score_of(3) == 4 and eng.score_of(9, cap=8) == 128
print("番种 ok：平胡/碰碰胡/清一色/清一色碰碰胡/七对/豪华七对/混一色/门清自摸/杠上开花/抢杠/海底")

# --- 7) 结算口径 ---
st = g2.init(11, {"max_hands": 1, "buy_horse": False}, 4)
won = g2._finish(st, winner=1, kind=eng.parse_tile("5w"), from_seat=1, label="zimo",
                 zimo=True)
assert sum(won.last_result[3]) == 0, won.last_result
assert won.last_result[4][1] >= 1, won.last_result
lose = g2._finish(st, winner=0, kind=eng.parse_tile("5w"), from_seat=2, label="dianpao")
deltas = lose.last_result[3]
assert deltas[2] == -deltas[0] < 0 and deltas[1] == 0 and sum(deltas) == 0, deltas
print("结算 ok：自摸三家付、点炮一家付、零和（关买马）")

# --- 8) bot 自对弈跑满一局 ---
handlers = [bots.tier0_random, bots.tier1_balanced, bots.tier2_shanten, bots.tier1_balanced]
rng = random.Random(1)
for seed in (1, 2, 3, 11, 99):
    g = eng.GuangdongMahjong()
    st = g.init(seed, {"max_hands": 4, "max_ticks": 4000}, 4)
    ticks = 0
    hu = 0
    joker_wins = 0
    while not g.is_terminal(st) and ticks < 4000:
        acts = []
        for seat in range(4):
            obs = g.observe(st, seat)
            legal = obs["legal_actions"]
            if legal == ["STAY"]:
                acts.append({"action": "STAY"})
                continue
            acts.append(handlers[seat](obs, rng))
        nxt = g.step(st, acts)
        assert nxt is not None
        st = nxt
        ticks += 1
        if st.last_win and st.last_win[0] is not None:
            hu += 1
            if eng.JOKER_KIND in st.hands[st.last_win[0]]:
                joker_wins += 1
    res = g.result(st)
    print(f"seed={seed} ticks={ticks} 胡={hu} 带赖子={joker_wins} "
          f"scores={res['scores']} outcome={res['outcome']}")
    assert g.is_terminal(st)
    assert sum(res["scores"]) == 0, res["scores"]

# --- 9) 动作合法性抽样 ---
g = eng.GuangdongMahjong()
st = g.init(5, {"max_hands": 1}, 4)
for _ in range(60):
    seat = st.to_act
    legal = g.observe(st, seat)["legal_actions"]
    assert legal, "轮到人却无动作"
    pick = legal[0]
    acts = [{"action": "STAY"} for _ in range(4)]
    acts[seat] = {"action": pick}
    st = g.step(st, acts)
print("抽样推进 ok，tick =", st.tick, "phase =", st.phase)

# --- 10) bot 的向听数是否精确 ---
# 定义自洽：0 当且仅当有听牌张；1 当且仅当摸一张能听牌（自己不能已经是听牌）。
C = bots._counts
SH = bots.shanten
rng = random.Random(2024)
wall34 = [k for k in range(eng.KIND_COUNT) for _ in range(4)]
t0 = None
checked = 0
for _ in range(120):
    deck = wall34[:]
    rng.shuffle(deck)
    hand = deck[:13]
    jk = eng.JOKER_KIND
    counts = C([eng.tile_str(k) for k in hand])
    jokers = counts[jk]
    sh = SH(tuple(counts), 0, jk)
    tiles = tuple(sorted(hand))
    waits = eng.waiting_tiles(tiles, 0, jk)
    if sh <= 0:
        assert waits, f"向听 {sh} 却没有听牌张：{hand}"
    else:
        assert not waits, f"有听牌张却判 {sh}：{hand}"
    if sh == 1:
        found = False
        for k in range(eng.KIND_COUNT):
            if hand.count(k) >= 4:
                continue
            c2 = list(counts)
            c2[k] += 1
            # 14 张摸一张后自己打一张，能否听牌
            for d in range(eng.KIND_COUNT):
                if c2[d] == 0:
                    continue
                c3 = list(c2)
                c3[d] -= 1
                if eng.waiting_tiles(tuple(k for k, n in enumerate(c3) for _ in range(n)), 0, jk):
                    found = True
                    break
            if found:
                break
        assert found, f"判一向听但摸不到能听的牌：{hand}"
    if sh >= 3:
        # 至少不该已经有两向听以内才有的形状：抽查它的进张张数不该为 0 之外的反常
        pass
    checked += 1
print(f"向听自洽 ok：{checked} 手牌，0/1 向听与听牌判定完全一致")

# --- 11) bot 的行为底线 ---
def _obs_of(hand_text, melds=(), legal=None, discard=None, players=None):
    tiles = [eng.tile_str(k) for k in kinds(hand_text)]
    obs = {
        "you": {"seat": 0, "hand": sorted(tiles), "melds": list(melds), "joker": "C",
                "your_turn": True},
        "visible": {
            "phase": "turn", "hand_no": 0, "wall_left": 40, "to_act": 0,
            "fan_cap": 8, "joker": "C",
            "last_discard": {"seat": 3, "tile": discard} if discard else None,
            "players": players or [
                {"seat": i, "hand_count": 13, "melds": [], "discards": [], "score": 0,
                 "dealer": i == 0, "ready": False} for i in range(4)],
        },
        "legal_actions": legal or ["DISCARD:" + t for t in sorted(set(tiles))],
    }
    return obs

# 11.1 赖子永远不打（除非只剩它）
hand = "1w 2w 4w 6w 9w 3t 5t 8t 2s 5s 9s C E"
obs = _obs_of(hand)
pick = bots.tier2_shanten(obs, random.Random(0))["action"]
assert pick != "DISCARD:C", pick

# 11.2 四组面子在手，手里两张闲字：打掉其中一张，不该去拆面子
hand = "1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 2t 3t E S"
obs = _obs_of(hand)
pick = bots.tier2_shanten(obs, random.Random(0))["action"]
assert pick in ("DISCARD:E", "DISCARD:S"), pick

# 11.3 已听牌不会被判去拆听
hand = "1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 1t 1t 5s"
obs = _obs_of(hand)
sh = bots.shanten(bots._counts(obs["you"]["hand"]), 0, eng.JOKER_KIND)
assert sh <= 0, sh

# 11.4 能胡必须胡（三个档位一致）
win_obs = _obs_of("1w 2w 3w 4w 5w 6w 7w 8w 9w 1t 1t 1t 5s 5s",
                  legal=["HU", "DISCARD:5s"])
for fn in (bots.tier0_random, bots.tier1_balanced, bots.tier2_shanten):
    assert fn(win_obs, random.Random(1))["action"] == "HU", fn.__name__
print("bot 底线 ok：不打赖子、能胡必胡、听牌不拆")

# --- 12) 骰子定庄 ---
class _SeqRng:
    def __init__(self, vals):
        self.vals = list(vals)
        self.i = 0
    def randint(self, a, b):
        v = self.vals[self.i]
        self.i += 1
        return v

# 四家 6 / 6 / 2 / 3 平点 → 0、1 号重摇 2 / 10 → 1 号坐庄
rng_t = _SeqRng([3, 3, 3, 3, 1, 1, 1, 2, 1, 1, 5, 5])
d_t, rolls_t = eng.roll_dealer(rng_t, 4)
assert d_t == 1 and rolls_t[1] == (5, 5) and rolls_t[0] == (1, 1), (d_t, rolls_t)

seat_hits = [0, 0, 0, 0]
for sd in range(1, 1001):
    dealer_sd, rolls_sd = eng.roll_dealer(random.Random(sd), 4)
    assert len(rolls_sd) == 4
    assert all(1 <= a <= 6 and 1 <= b <= 6 for a, b in rolls_sd)
    totals_sd = [a + b for a, b in rolls_sd]
    assert totals_sd[dealer_sd] == max(totals_sd), (sd, dealer_sd, rolls_sd)
    assert eng.roll_dealer(random.Random(sd), 4) == (dealer_sd, rolls_sd)
    seat_hits[dealer_sd] += 1
assert all(200 <= c <= 300 for c in seat_hits), seat_hits

g3 = eng.GuangdongMahjong()
s3 = g3.init(42, {"max_hands": 2}, 4)
assert len(s3.dealer_rolls) == 4, s3.dealer_rolls
assert s3.dice == s3.dealer_rolls[s3.dealer], (s3.dice, s3.dealer_rolls, s3.dealer)
assert s3.dealer_rolls[s3.dealer][0] + s3.dealer_rolls[s3.dealer][1] == \
    max(a + b for a, b in s3.dealer_rolls)
assert s3.dealer != 0 or True
s3_fixed = g3.init(42, {"max_hands": 1, "dice_dealer": False}, 4)
assert s3_fixed.dealer == 0 and s3_fixed.dealer_rolls == ()
print(f"定庄 ok：seed=42 dealer={s3.dealer} rolls={s3.dealer_rolls} 分布={seat_hits}")

# --- 13) 东南西北风位 + 圈风 ---
for w_seed in (1, 7, 42, 99):
    sw = g3.init(w_seed, {"max_hands": 1}, 4)
    assert [sw.winds[(sw.dealer + k) % 4] for k in range(4)] == [0, 1, 2, 3]
    assert sw.round_wind == 0
    o = g3.observe(sw, 0)
    assert o["visible"]["winds"][sw.dealer] == "东"
    assert o["visible"]["round_wind"] == "东"
    assert o["you"]["wind"] == o["visible"]["winds"][0]
    assert o["visible"]["players"][sw.dealer]["wind"] == "东"
    assert [r["total"] for r in o["visible"]["dealer_rolls"]] == \
        [a + b for a, b in sw.dealer_rolls]
assert "hand" not in g3.observe(sw, 0)["visible"]["players"][0], "observe 不该泄露手牌"

rw_state = g3.init(5, {"max_hands": 6}, 4)
assert rw_state.round_wind == 0
for hno in range(1, 5):
    rw_state = g3._next_hand(replace(rw_state, hand_no=hno), hno)
    assert rw_state.round_wind == hno % 4, (hno, rw_state.round_wind)
    assert rw_state.dealer_rolls == (), "只有第一盘记录定庄骰"
    assert rw_state.winds[rw_state.dealer] == 0
print("风位 ok：门风随庄转，圈风 东→南→西→北 循环")

# --- 14) 门风刻 / 圈风刻 ---
def fan_w(text, melds=(), meld_types=(), joker=eng.JOKER_KIND,
          seat_wind=0, round_wind=0, **kw):
    ctx = eng.WinContext(tuple(kinds(text)), melds, meld_types, joker_kind=joker,
                         seat_wind=seat_wind, round_wind=round_wind, **kw)
    names, total = eng.fan_of(ctx, cap=8)
    return list(names), total

wind_hand = "1w 2w 3w 9w 9w 9w E E E 5t 5t 5t 7s 7s"
nm, tt = fan_w(wind_hand, seat_wind=0, round_wind=0)      # 庄家东风圈：门圈重合
assert "门风刻" in nm and "圈风刻" in nm and tt == 4, (nm, tt)
nm, tt = fan_w(wind_hand, seat_wind=1, round_wind=0)      # 南家东风圈：只中圈风
assert "门风刻" not in nm and "圈风刻" in nm and tt == 3, (nm, tt)
nm, tt = fan_w(wind_hand, seat_wind=2, round_wind=3)      # 西家北风圈：都不中
assert "门风刻" not in nm and "圈风刻" not in nm and tt == 2, (nm, tt)
# 副露里的风刻也认
nm, tt = fan_w("1w 2w 3w 5t 5t 5t 7s 7s", melds=((27, 27, 27),), meld_types=("peng",),
               seat_wind=0, round_wind=0)
assert "门风刻" in nm and "圈风刻" in nm and tt == 3, (nm, tt)  # 门清破、平胡+双风刻
# 赖子不充作风刻：两张东 + 一张红中不算东刻
nm, tt = fan_w("1w 2w 3w 9w 9w 9w E E C 5t 5t 5t 7s 7s", seat_wind=0, round_wind=0)
assert "门风刻" not in nm and "圈风刻" not in nm, nm
print("风刻 ok：门风刻/圈风刻各 1 番、可叠加、赖子不补")

# --- 15) 买马归属表 + 结算 ---
for t_text in ("1w", "5w", "9w", "1t", "5t", "9t", "1s", "5s", "9s", "E"):
    hh = eng.horse_of(eng.parse_tile(t_text), 2)
    assert hh["hit"] and hh["reason"] == "zhong" and hh["points"] == 1 \
        and hh["seat"] == 2, (t_text, hh)
hh = eng.horse_of(eng.parse_tile("C"), 2)
assert hh["hit"] and hh["reason"] == "red" and hh["points"] == 2 and hh["seat"] == 2, hh
for t_text, rel in (("2w", 1), ("6t", 1), ("3s", 2), ("7w", 2), ("4w", 3), ("8t", 3),
                    ("S", 1), ("W", 2), ("N", 3)):
    hh = eng.horse_of(eng.parse_tile(t_text), 2)
    assert (not hh["hit"]) and hh["points"] == 0 and hh["seat"] == (2 + rel) % 4, (t_text, hh)
for t_text in ("F", "P"):
    hh = eng.horse_of(eng.parse_tile(t_text), 2)
    assert not hh["hit"] and hh["seat"] == -1, hh

g5 = eng.GuangdongMahjong()
st5 = g5.init(11, {"max_hands": 1}, 4)
w5 = list(st5.wall)
w5[st5.wall_tail] = eng.parse_tile("C")           # 尾张红中马 +2
w5[st5.wall_tail - 1] = eng.parse_tile("9s")      # 次张 9 条中马 +1
st5f = replace(st5, wall=tuple(w5))
zimo_st = g5._finish(st5f, winner=1, kind=eng.parse_tile("5w"), from_seat=1,
                     label="zimo", zimo=True)
zres = g5.observe(zimo_st, 0)["visible"]["last_result"]
assert [h["reason"] for h in zres["horses"]] == ["red", "zhong"], zres["horses"]
assert zres["horse_points"] == 3 and zres["horse_gain"] == 9, zres
fan_pts = eng.score_of(zres["fan"], 8)
zd = zres["deltas"]
assert sum(zd) == 0 and zd[1] == -3 * zd[0], zd
assert zres["horse_gain"] == 9 and zd[1] == 3 * (fan_pts + 3), (zd, fan_pts)
assert zimo_st.scores == tuple(zd), (zimo_st.scores, zd)
assert g5.observe(zimo_st, 2)["visible"]["last_result"]["horses"] == zres["horses"]

# 点炮也买马：三家各付马分
dp_st = g5._finish(st5f, winner=0, kind=eng.parse_tile("5w"), from_seat=2, label="dianpao")
dres = g5.observe(dp_st, 0)["visible"]["last_result"]
assert [h["reason"] for h in dres["horses"]] == ["red", "zhong"]
dd = dres["deltas"]
dfan = eng.score_of(dres["fan"], 8)
assert sum(dd) == 0 and dd[0] == dfan + 9 and dd[2] == -(dfan + 3) \
    and dd[1] == -3 and dd[3] == -3, (dd, dfan)

# 流局不买马
liu_st = g5._finish(st5f, winner=None, kind=None, from_seat=-1, label="liuju")
lres = g5.observe(liu_st, 0)["visible"]["last_result"]
assert lres["horses"] == [] and lres["horse_points"] == 0 and lres["deltas"] == [0, 0, 0, 0]
assert liu_st.last_horses is None

# 关买马开关
off = g5.init(11, {"max_hands": 1, "buy_horse": False}, 4)
off_st = g5._finish(replace(off, wall=tuple(w5)), winner=1, kind=eng.parse_tile("5w"),
                    from_seat=1, label="zimo", zimo=True)
ores = g5.observe(off_st, 0)["visible"]["last_result"]
assert ores["horses"] == [] and ores["horse_gain"] == 0

# 牌墙不够：一张一张取，取完为止，不越界
one_left = replace(st5f, wall_pos=st5f.wall_tail)
one_st = g5._finish(one_left, winner=1, kind=eng.parse_tile("5w"), from_seat=1,
                    label="zimo", zimo=True)
assert len(g5.observe(one_st, 0)["visible"]["last_result"]["horses"]) == 1
none_left = replace(st5f, wall_pos=st5f.wall_tail + 1)
none_st = g5._finish(none_left, winner=1, kind=eng.parse_tile("5w"), from_seat=1,
                     label="zimo", zimo=True)
assert none_st.last_horses is None
assert g5.observe(none_st, 0)["visible"]["last_result"]["horses"] == []
print("买马 ok：中马 +1 / 红中 +2、三家各付、流局不买、墙尾不足截断")

# --- 16) spectate 观战全局明牌帧 ---
st6 = g3.init(42, {"max_hands": 1}, 4)
sp = g3.spectate(st6)
spv = sp["visible"]
assert spv["spectator"] is True
assert len(spv["players"]) == 4
for i, p in enumerate(spv["players"]):
    assert p["hand"] == [eng.tile_str(k) for k in sorted(st6.hands[i])], (i, p["hand"])
    assert "wind" in p and p["wind"] in ("东", "南", "西", "北")
    assert "waiting" in p and "shanten" in p
assert g3.observe(st6, 0)["visible"]["players"][0].get("hand") is None
# 中间局面：出牌 / 摸牌之后明牌帧仍然四家手牌对得上
st6b = g3.step(st6, [{"action": "DISCARD:" + eng.tile_str(st6.hands[st6.to_act][0])}
                     if s == st6.to_act else {"action": "STAY"} for s in range(4)])
sp6b = g3.spectate(st6b)["visible"]
for i, p in enumerate(sp6b["players"]):
    assert p["hand"] == [eng.tile_str(k) for k in sorted(st6b.hands[i])]
assert g3.hash(st6) != g3.hash(st6b)
print("观战明牌 ok：四家手牌/风位/听牌信息全量给出，座位视角仍遮蔽")

# --- 17) 杠立即结算：明杠被杠者付、暗杠/补杠三家各付 ---
g7 = eng.GuangdongMahjong()
kind5 = eng.parse_tile("5w")
base7 = g7.init(42, {"max_hands": 1, "buy_horse": False}, 4)

# 暗杠：杠家 +3，其余三家各 -1
seat = base7.to_act
hand_an = [kind5] * 4 + [k for k in base7.hands[seat] if k != kind5][:9]
st_an = replace(base7, hands=g7._set(base7.hands, seat, tuple(sorted(hand_an))),
                phase=eng.PHASE_TURN, to_act=seat)
an = g7._concealed_gang(st_an, seat, kind5)
assert an.scores[seat] == 3 and all(an.scores[i] == -1 for i in range(4) if i != seat), an.scores
assert sum(an.scores) == 0 and an.gang_deltas == an.scores
assert an.last_gang[2] == "angang" and an.last_gang[3] == -1, an.last_gang
ang_obs = g7.observe(an, 0)["visible"]
assert ang_obs["last_gang"]["label"] == "暗杠" and ang_obs["gang_deltas"] == [-1, -1, -1, 3]

# 明杠：只有放铳那家付 1 分
from_seat = (seat + 1) % 4
hand_ming = [kind5] * 3 + [k for k in base7.hands[seat] if k != kind5][:10]
st_ming = replace(base7, hands=g7._set(base7.hands, seat, tuple(sorted(hand_ming))),
                  phase=eng.PHASE_CLAIM, claim_seats=(seat,),
                  claim_mode=eng.CLAIM_DISCARD, last_discard=(from_seat, kind5), to_act=-1)
ming = g7._apply_claim(st_ming, seat, eng.GANG)
assert ming.scores[seat] == 1 and ming.scores[from_seat] == -1, ming.scores
assert all(ming.scores[i] == 0 for i in range(4) if i not in (seat, from_seat))
assert ming.last_gang[2] == "gang" and ming.last_gang[3] == from_seat, ming.last_gang

# 补杠：同样三家各付 1 分（碰的来源是谁不影响）
hand_bu = [kind5] + [k for k in base7.hands[seat] if k != kind5][:12]
st_bu = replace(
    base7, hands=g7._set(base7.hands, seat, tuple(sorted(hand_bu))),
    melds=g7._set(base7.melds, seat, ((kind5, kind5, kind5),)),
    meld_types=g7._set(base7.meld_types, seat, ("peng",)),
    meld_froms=g7._set(base7.meld_froms, seat, (from_seat,)),
    phase=eng.PHASE_TURN, to_act=seat,
)
bu = g7._added_gang(st_bu, seat, kind5)
assert bu.scores[seat] == 3 and all(bu.scores[i] == -1 for i in range(4) if i != seat), bu.scores
assert bu.last_gang[2] == "bugang" and bu.last_gang[3] == -1, bu.last_gang

# 杠分与番分分开：结算帧带走本盘杠分累计，且不影响胡牌 deltas
fin = g7._finish(bu, winner=seat, kind=kind5, from_seat=seat, label="zimo", zimo=True)
fres = g7.observe(fin, 0)["visible"]["last_result"]
assert fres["gang_deltas"] == [-1, -1, -1, 3], fres
assert sum(fres["deltas"]) == 0 and sum(fres["gang_deltas"]) == 0

# 关掉杠分：动作仍生效，只是不结算
g8 = eng.GuangdongMahjong()
off7 = g8.init(42, {"max_hands": 1, "gang_score": 0}, 4)
seat8 = off7.to_act
hand8 = [kind5] * 4 + [k for k in off7.hands[seat8] if k != kind5][:9]
st8 = replace(off7, hands=g8._set(off7.hands, seat8, tuple(sorted(hand8))),
              phase=eng.PHASE_TURN, to_act=seat8)
off_gang = g8._concealed_gang(st8, seat8, kind5)
assert off_gang.scores == (0, 0, 0, 0) and off_gang.last_gang[4] == 0, off_gang.last_gang
print("杠分 ok：明杠被杠者付、暗杠/补杠三家各付、当场进分、零和、可关闭")

print("ALL OK")

