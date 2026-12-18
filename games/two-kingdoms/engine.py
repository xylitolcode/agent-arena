"""双王共治（two-kingdoms）内核：双人合作 · 限期王命 + 事件投票 + 五轨。

固定 2 座、全员合作（manifest backend.coop=true）：
  seat 0 = 掌玺大臣（内务牌堆：金币/粮草/工匠/人情/药草）
  seat 1 = 护国元帅（外务牌堆：兵员/密探/军粮/佣兵/使节/囚犯）
两座共享五条轨道（民心/军心/国库/圣眷/王意）和同一个圣债池，同胜同负。
信息分割：投票事件两位大臣各得一条「密报」（指向不同选项的暗中得失，只有本人可见），
议事时必须互相通气才能避开暗坑；密报内容只在 observe.you.note 里，不进 visible。

每个朝会（1..40）拆成 4 个阶段，每个 step 推进一个原子动作（tick += 1）：
  start   自动：王意漂移 → 各抽 1 张 → 翻王命 → 翻事件
  vote    双方同一 tick 各交一个 VOTE（同时亮票）；两票相同→执行，不同→僵持(中立+王意+1)；
          [内]/[外] 专属选项只有对应大臣能投，投出即单独拍板执行（不与对方僵持）
  play    座位 0 先、再座位 1，每人最多 2 次出牌（PLAY/FOLD/CHAR/PAY），可 END
  resolve 自动：查王命逾期 → 查五轨阈值与结局 → 进入下一朝会
自动阶段（start/resolve）与等待对方出牌的座位，legal_actions 只有 ["STAY"]，动作被忽略。

契约：arena_engine.GameKernel 六方法；纯标准库；状态 frozen；随机只从 (seed, *parts) 派生。
"""
from __future__ import annotations

import hashlib
import importlib.util
import random
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from arena_engine.kernel import GameKernel


def _load_content():
    """按文件路径装载同目录 content.py：平台加载器是命名空间隔离的，不走包导入。"""
    name = "_two_kingdoms_content"
    mod = sys.modules.get(name)
    if mod is not None:
        return mod
    path = Path(__file__).resolve().with_name("content.py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


C = _load_content()
TRACK_INDEX = {name: i for i, name in enumerate(C.TRACKS)}


def _rng(seed: int, *parts) -> random.Random:
    """按 (seed, *parts) 派生独立随机源：状态里不存 RNG，回放才能逐拍对上。"""
    key = ":".join([str(seed), *(str(p) for p in parts)])
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def _clamp(v: int) -> int:
    return max(C.TRACK_MIN, min(C.TRACK_MAX, v))


def _eid_key(eid: str) -> tuple[int, str]:
    """"E01b" → (1, "b")：同朝会多条事件按编号排队。"""
    body = eid[1:]
    digits = body.rstrip("b")
    return int(digits), body[len(digits):]


def _cond_ok(cond, tracks: dict, flags: set, seen: set) -> bool:
    """条件串："" / "王意>=5" / "国库<=4" / "seen:E04"。"""
    if not cond:
        return True
    if cond.startswith("seen:"):
        return cond.split(":", 1)[1] in seen
    for op in (">=", "<="):
        if op in cond:
            name, val = cond.split(op, 1)
            cur = tracks[name.strip()]
            return cur >= int(val) if op == ">=" else cur <= int(val)
    return True


@dataclass(frozen=True)
class Slot:
    side: str       # inner | outer
    label: str      # 资源标签（金币/兵员/...）
    filled: bool = False


@dataclass(frozen=True)
class Edict:
    eid: str        # R00..R15
    due: int        # 到期朝会（含当天）：到期结算时仍未喂饱 → 绞架与乌鸦
    slots: tuple[Slot, ...]


@dataclass(frozen=True)
class HandCard:
    uid: str        # 手牌实例 id，如 c17（动作里用它指定手牌）
    label: str      # 牌面标签：金币/兵员/...


@dataclass(frozen=True)
class KingdomsState:
    seed: int = 0
    tick: int = 0
    court: int = 1
    max_courts: int = 40
    hand_cap: int = 6
    plays_per_turn: int = 2
    gold_per_debt: int = 2
    phase: str = "start"          # start | vote | play | resolve | over
    to_act: int = -1              # play 阶段轮到谁（0/1）；其余阶段 -1
    tracks: tuple[int, ...] = (5, 5, 5, 5, 2)   # 民心 军心 国库 圣眷 王意
    debt: int = 20
    debt_bonus_given: bool = False
    hands: tuple[tuple[HandCard, ...], tuple[HandCard, ...]] = ((), ())
    chars: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())   # 人物牌（不占手牌上限）
    decks: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())
    discards: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())
    reshuffles: tuple[int, int] = (0, 0)
    edict_order: tuple[str, ...] = ()       # 本局 12 张王命的出场顺序
    edicts_revealed: int = 0
    table: tuple[Edict, ...] = ()
    event: str = ""               # 今日事件 id（""=平安无事）
    event_auto: bool = False      # 今日事件是不是无选项自动结算（E11b/E20b）
    votes: tuple[str, str] = ("", "")
    vote_gap: bool = False        # 今日投票是否僵持
    # 今日投票的密报：每位大臣一条 (选项 key, 轨道, 增减)，只有本人看得到；无事时 ("","",0)
    notes: tuple[tuple[str, str, int], tuple[str, str, int]] = (("", "", 0), ("", "", 0))
    event_queue: tuple[str, ...] = ()
    seen_events: frozenset = frozenset()
    timed_done: frozenset = frozenset()     # "E02@10" 之类的已触发标记
    chain_done: frozenset = frozenset()
    flags: frozenset = frozenset()
    plays_left: tuple[int, int] = (0, 0)
    finished: tuple[bool, bool] = (False, False)
    ending: str = ""
    ending_detail: str = ""
    log: tuple[str, ...] = ()               # 上一步播报（observe.visible.events）
    history: tuple[str, ...] = ()           # 全程大事记（截断保留最近若干条）
    uid_seq: int = 0


class TwoKingdoms(GameKernel):
    """双王共治：两人合作喂王命、投票、还圣债，撑满 40 个朝会。"""

    # -- 1. 开局 ------------------------------------------------------------
    def init(self, seed: int, config: dict, seats: int) -> KingdomsState:
        if seats != 2:
            raise ValueError(f"双王共治是双人合作局，需要 2 座，收到 {seats}")
        max_courts = int(config.get("max_courts", C.MAX_COURTS))
        hand_cap = int(config.get("hand_cap", C.HAND_CAP))
        plays_per_turn = int(config.get("plays_per_turn", C.PLAYS_PER_TURN))
        debt_total = int(config.get("debt_total", C.DEBT_TOTAL))
        gold_per_debt = int(config.get("gold_per_debt", C.GOLD_PER_DEBT))
        if max_courts < 1 or hand_cap < 1 or plays_per_turn < 1 or gold_per_debt < 1:
            raise ValueError("max_courts / hand_cap / plays_per_turn / gold_per_debt 必须 ≥ 1")

        decks = []
        for side_i, spec in enumerate((C.INNER_DECK, C.OUTER_DECK)):
            pile = [label for label, n in spec.items() for _ in range(n)]
            _rng(seed, "deck", side_i).shuffle(pile)
            decks.append(tuple(pile))

        pool = [rid for rid in C.EDICTS if rid != C.EDICT_POOL_FIRST]
        _rng(seed, "edicts").shuffle(pool)
        edict_order = (C.EDICT_POOL_FIRST,) + tuple(pool[:C.EDICT_POOL_DRAW])

        return KingdomsState(
            seed=seed, tick=0, court=1, max_courts=max_courts, hand_cap=hand_cap,
            plays_per_turn=plays_per_turn, gold_per_debt=gold_per_debt,
            phase="start", to_act=-1,
            tracks=tuple(C.START_TRACKS[t] for t in C.TRACKS), debt=debt_total,
            hands=((), ()),
            chars=(tuple(C.START_CHARS[0]), tuple(C.START_CHARS[1])),
            decks=tuple(decks), discards=((), ()), reshuffles=(0, 0),
            edict_order=edict_order, edicts_revealed=0, table=(),
            log=("林登王国，白塔城。四十个朝会之后，债不到，冠归教廷。",),
        )

    # -- 2. 观察（明牌合作；唯一隐藏信息是投票时的密报，只进 you.note）---------
    def observe(self, state: KingdomsState, seat: int) -> dict:
        if seat not in (0, 1):
            seat = 0
        over = self.is_terminal(state)
        tracks = {name: state.tracks[i] for i, name in enumerate(C.TRACKS)}
        return {
            "tick": state.tick,
            "you": {
                "seat": seat,
                "role": C.ROLES[seat],
                "side": C.ROLE_SIDE[seat],
                "side_label": C.SIDE_LABEL[C.ROLE_SIDE[seat]],
                "hand": [{"id": c.uid, "card": c.label} for c in state.hands[seat]],
                "chars": [{"id": ch, "name": C.CHARS[ch]["name"]} for ch in state.chars[seat]],
                "plays_left": state.plays_left[seat] if state.phase == "play" else 0,
                "finished": bool(state.finished[seat]) if state.phase == "play" else False,
                # 密报：只给自己看的那一份（投票事件才有；无事为 None）
                "note": self._note_view(state, seat),
            },
            "visible": {
                "court": state.court,
                "max_courts": state.max_courts,
                "phase": state.phase,
                "to_act": state.to_act,
                "tracks": tracks,
                "debt": state.debt,
                "debt_total": C.DEBT_TOTAL,
                "gold_per_debt": state.gold_per_debt,
                "hands": [
                    [{"id": c.uid, "card": c.label} for c in state.hands[s]]
                    for s in (0, 1)
                ],
                "chars": [
                    [{"id": ch, "name": C.CHARS[ch]["name"]} for ch in state.chars[s]]
                    for s in (0, 1)
                ],
                "decks_left": [len(state.decks[0]), len(state.decks[1])],
                "table": [self._edict_view(state, e) for e in state.table],
                "event": self._event_view(state),
                "flags": sorted(state.flags),
                "events": list(state.log),
                "history": list(state.history[-12:]),
                "over": over,
                "outcome": self._outcome(state) if over else "",
                "ending": state.ending if over else "",
                "ending_title": C.ENDINGS[state.ending]["title"] if over and state.ending else "",
            },
            "legal_actions": self._legal(state, seat),
        }

    # -- 3. 推进一步（每个 step = 一个原子动作）-------------------------------
    def step(self, state: KingdomsState, actions: list[dict]) -> KingdomsState:
        if self.is_terminal(state):
            return state

        def act_of(seat: int) -> str:
            if isinstance(actions, list) and seat < len(actions) and isinstance(actions[seat], dict):
                return str(actions[seat].get("action") or "")
            return ""

        if state.phase == "start":
            return self._do_start(state)
        if state.phase == "vote":
            return self._do_vote(state, act_of(0), act_of(1))
        if state.phase == "play":
            return self._do_play(state, state.to_act, act_of(state.to_act))
        if state.phase == "resolve":
            return self._do_resolve(state)
        return state

    # -- 4. 结算 ------------------------------------------------------------
    def result(self, state: KingdomsState) -> dict:
        ending = state.ending
        if not ending:
            return {"scores": [0, 0], "outcome": "draw", "ending": "", "ending_title": ""}
        spec = C.ENDINGS[ending]
        win = bool(spec["win"])
        score = (1000 if win else 0) + sum(state.tracks) * 10 + (100 if state.debt == 0 else 0)
        score += {"pendulum_stop": 200, "dual_regency": 100, "loyal_end": 80, "raven": 60}.get(ending, 0)
        return {
            "scores": [score, score],   # 合作局：两座同分
            "outcome": "win" if win else "loss",
            "ending": ending,
            "ending_title": spec["title"],
            "ending_text": spec["text"],
            "detail": state.ending_detail,
            "court": state.court,
            "tracks": {name: state.tracks[i] for i, name in enumerate(C.TRACKS)},
            "debt": state.debt,
        }

    # -- 5. 终局 ------------------------------------------------------------
    def is_terminal(self, state: KingdomsState) -> bool:
        return state.phase == "over" or bool(state.ending)

    # -- 6. 指纹 ------------------------------------------------------------
    def hash(self, state: KingdomsState) -> str:
        payload = (
            state.seed, state.tick, state.court, state.max_courts, state.hand_cap,
            state.plays_per_turn, state.gold_per_debt, state.phase, state.to_act,
            state.tracks, state.debt, state.debt_bonus_given,
            tuple(tuple((c.uid, c.label) for c in h) for h in state.hands),
            state.chars, state.decks, state.discards, state.reshuffles,
            state.edict_order, state.edicts_revealed,
            tuple((e.eid, e.due, tuple((s.side, s.label, s.filled) for s in e.slots))
                  for e in state.table),
            state.event, state.event_auto, state.votes, state.vote_gap, state.event_queue,
            tuple(sorted(state.seen_events)), tuple(sorted(state.timed_done)),
            tuple(sorted(state.chain_done)), tuple(sorted(state.flags)),
            state.plays_left, state.finished, state.ending, state.ending_detail,
            state.uid_seq, state.log, state.history,
        )
        return hashlib.sha256(repr(payload).encode("utf-8")).hexdigest()

    # ======================================================================
    # 阶段实现
    # ======================================================================
    def _hist(self, state: KingdomsState, log: list[str]) -> tuple[str, ...]:
        return (state.history + tuple(log))[-C.HISTORY_KEEP:]

    def _do_start(self, state: KingdomsState) -> KingdomsState:
        court = state.court
        log = [f"── 第 {court} 朝会 ──"]
        tracks = list(state.tracks)

        # 1) 王意漂移：每第 3 个朝会 +1
        if court % C.DRIFT_EVERY == 0:
            tracks[TRACK_INDEX["王意"]] = _clamp(tracks[TRACK_INDEX["王意"]] + 1)
            log.append("王意漂移 +1")

        # 2) 各抽 1 张（上限 6，超出弃最旧；牌堆空则弃牌堆洗回）
        hands = [list(h) for h in state.hands]
        decks = [list(d) for d in state.decks]
        discards = [list(d) for d in state.discards]
        reshuffles = list(state.reshuffles)
        uid_seq = state.uid_seq
        for seat in (0, 1):
            if not decks[seat] and discards[seat]:
                pile = list(discards[seat])
                _rng(state.seed, state.tick, "reshuffle", seat, reshuffles[seat]).shuffle(pile)
                decks[seat] = pile
                discards[seat] = []
                reshuffles[seat] += 1
                log.append(f"{C.ROLES[seat]}的弃牌堆洗回牌堆")
            if decks[seat]:
                label = decks[seat].pop(0)
                card = HandCard(f"c{uid_seq}", label)
                uid_seq += 1
                hands[seat].append(card)
                log.append(f"{C.ROLES[seat]}抽到「{label}」({card.uid})")
                while len(hands[seat]) > state.hand_cap:
                    old = hands[seat].pop(0)
                    discards[seat].append(old.label)
                    log.append(f"{C.ROLES[seat]}手牌已满 {state.hand_cap}，弃掉最旧的「{old.label}」({old.uid})")

        # 3) 翻王命：第 1,4,7,...,34 朝会各 1 张；桌上最多 2 张，满了顺延
        table = list(state.table)
        revealed = state.edicts_revealed
        scheduled = sum(1 for c in C.REVEAL_COURTS if c <= court)
        while (revealed < scheduled and revealed < len(state.edict_order)
               and len(table) < C.MAX_TABLE_EDICTS):
            eid = state.edict_order[revealed]
            spec = C.EDICTS[eid]
            ed = Edict(
                eid=eid, due=court + spec["days"] - 1,
                slots=tuple([Slot("inner", l) for l in spec["inner"]]
                            + [Slot("outer", l) for l in spec["outer"]]),
            )
            table.append(ed)
            revealed += 1
            log.append(
                f"王命 {eid}「{spec['title']}」：{spec['text']}"
                f"（内务 {'/'.join(spec['inner'])}｜外务 {'/'.join(spec['outer'])}"
                f"｜期限 {spec['days']} 朝会，第 {ed.due} 朝会到期）"
            )
        if revealed < scheduled:
            log.append("桌上王命已满 2 张，新王命顺延到空位再翻")

        # 4) 翻事件：定时 > 连锁 > 池事件(50%) / 平安无事
        flags = set(state.flags)
        seen = set(state.seen_events)
        timed_done = set(state.timed_done)
        chain_done = set(state.chain_done)
        tmap = {name: tracks[i] for i, name in enumerate(C.TRACKS)}
        new_items: list[tuple[int, tuple[int, str], str]] = []
        for eid in C.TIMED_IDS:
            ev = C.EVENTS[eid]
            for c in ev["courts"]:
                key = f"{eid}@{c}"
                if c != court or key in timed_done:
                    continue
                timed_done.add(key)
                if not _cond_ok(ev["cond"], tmap, flags, seen):
                    log.append(f"（定时事件 {eid}「{ev['title']}」条件不满足，跳过）")
                    continue
                new_items.append((0, _eid_key(eid), eid))
        for eid in C.CHAIN_IDS:
            ev = C.EVENTS[eid]
            c = ev["courts"][0]
            key = f"{eid}@{c}"
            if court >= c and ev["flag"] in flags and key not in chain_done:
                chain_done.add(key)
                new_items.append((1, _eid_key(eid), eid))
        new_items.sort()
        queue = list(state.event_queue) + [eid for _, _, eid in new_items]

        event_id = ""
        event_auto = False
        votes: tuple[str, str] = ("", "")
        if queue:
            event_id = queue.pop(0)
        else:
            eligible, weights = [], []
            for eid in C.POOL_IDS:
                if eid in seen:
                    continue
                ev = C.EVENTS[eid]
                w = ev["window"]
                if w and not (w[0] <= court <= w[1]):
                    continue
                if not _cond_ok(ev["cond"], tmap, flags, seen):
                    continue
                eligible.append(eid)
                weights.append(3 if eid == "E10" and tmap["民心"] <= 3 else 1)
            roll = _rng(state.seed, court, "event_roll").random()
            if roll < C.POOL_EVENT_CHANCE and eligible:
                event_id = _rng(state.seed, court, "event_pick").choices(
                    eligible, weights=weights, k=1)[0]

        if event_id:
            ev = C.EVENTS[event_id]
            seen.add(event_id)
            log.append(f"事件 {event_id}「{ev['title']}」：{ev['text']}")
            if ev["options"]:
                log.append("（进入投票）")
            else:
                event_auto = True
                votes = ("auto", "auto")
                auto = ev["auto"]
                if auto["kind"] == "roll":
                    ok = _rng(state.seed, "alchemy").random() < C.ALCHEMY_SUCCESS_CHANCE
                    eff = auto["success"] if ok else auto["fail"]
                    for k, v in eff.items():
                        tracks[TRACK_INDEX[k]] = _clamp(tracks[TRACK_INDEX[k]] + v)
                    log.append(
                        ("炼金判定：成功（公开掷 seed）→ " if ok else "炼金判定：失败（公开掷 seed）→ ")
                        + "、".join(f"{k}{C.signed(v)}" for k, v in eff.items())
                    )
                else:
                    eff = auto["tracks"]
                    for k, v in eff.items():
                        tracks[TRACK_INDEX[k]] = _clamp(tracks[TRACK_INDEX[k]] + v)
                    log.append("无选项自动结算 → " + "、".join(f"{k}{C.signed(v)}" for k, v in eff.items()))
        else:
            log.append("今日平安无事")

        if event_id and not event_auto:
            phase, to_act = "vote", -1
        else:
            phase, to_act = "play", 0

        # 5) 密报（信息分割）：投票事件给两位大臣各发一条，指向不同的普通选项
        notes: tuple[tuple[str, str, int], tuple[str, str, int]] = (("", "", 0), ("", "", 0))
        if event_id and not event_auto:
            ev = C.EVENTS[event_id]

            def votable(s: int, o: dict) -> bool:
                if o["side"]:
                    return False
                cost = o["cost"]
                if cost and cost["seat"] == s and not o["soft"]:
                    return any(c.label == cost["card"] for c in hands[s])
                return True

            c0 = [o for o in ev["options"] if votable(0, o)]
            c1 = [o for o in ev["options"] if votable(1, o)]
            if c0 and c1:
                nrng = _rng(state.seed, court, "notes")
                o0 = nrng.choice(c0)
                rest = [o for o in c1 if o["key"] != o0["key"]] or c1
                o1 = nrng.choice(rest)
                notes = (self._roll_note(nrng, o0["key"]), self._roll_note(nrng, o1["key"]))
                log.append("（两位大臣各收到一份密报，只有本人可见：它指向今日某个选项的暗中得失）")

        return replace(
            state, tick=state.tick + 1, phase=phase, to_act=to_act,
            tracks=tuple(tracks),
            hands=(tuple(hands[0]), tuple(hands[1])),
            decks=(tuple(decks[0]), tuple(decks[1])),
            discards=(tuple(discards[0]), tuple(discards[1])),
            reshuffles=tuple(reshuffles), uid_seq=uid_seq,
            table=tuple(table), edicts_revealed=revealed,
            event=event_id, event_auto=event_auto, votes=votes, vote_gap=False, notes=notes,
            event_queue=tuple(queue), seen_events=frozenset(seen),
            timed_done=frozenset(timed_done), chain_done=frozenset(chain_done),
            flags=frozenset(flags),
            plays_left=(state.plays_per_turn, state.plays_per_turn),
            finished=(False, False),
            log=tuple(log), history=self._hist(state, log),
        )

    def _do_vote(self, state: KingdomsState, a0: str, a1: str) -> KingdomsState:
        ev = C.EVENTS[state.event]
        opts = {o["key"]: o for o in ev["options"]}
        log: list[str] = []
        tracks = list(state.tracks)
        hands = [list(state.hands[0]), list(state.hands[1])]
        discards = [list(state.discards[0]), list(state.discards[1])]
        chars = [list(state.chars[0]), list(state.chars[1])]
        flags = set(state.flags)
        debt = state.debt
        debt_bonus = state.debt_bonus_given

        def parse(seat: int, raw: str) -> str:
            legal = self._legal_votes(state, seat)
            if raw not in legal:
                if raw not in ("", "STAY"):
                    log.append(f"{C.ROLES[seat]}提交了非法投票 {raw!r}，按 {legal[0]} 兜底")
                raw = legal[0]
            return raw.split(":", 1)[1]

        v0, v1 = parse(0, a0), parse(1, a1)
        votes = (v0, v1)
        log.append(f"投票：{C.ROLES[0]}→{v0}，{C.ROLES[1]}→{v1}")

        def pay_cost(seat: int, opt: dict) -> bool:
            """投带代价选项的大臣当场弃 1 张；弃出来返回 True。"""
            cost = opt["cost"]
            if not cost or cost["seat"] != seat:
                return True
            idx = next((i for i, c in enumerate(hands[seat]) if c.label == cost["card"]), None)
            if idx is None:
                return False
            card = hands[seat].pop(idx)
            discards[seat].append(card.label)
            log.append(f"{C.ROLES[seat]}当场弃掉「{card.label}」({card.uid})")
            return True

        def apply_eff(eff: dict) -> None:
            for k, v in (eff or {}).items():
                tracks[TRACK_INDEX[k]] = _clamp(tracks[TRACK_INDEX[k]] + v)

        stalled = False
        # [内]/[外] 专属选项只有对应大臣能投，投出即视为「自家地盘单独拍板」——
        # 直接执行，不与对方僵持；普通选项仍然要两票相同，不同就僵持。
        excl = [v for v in votes if opts[v]["side"]]
        if v0 == v1 or excl:
            key_exec = excl[0] if excl else v0
            o = opts[key_exec]
            voters = [s for s, v in ((0, v0), (1, v1)) if v == key_exec]
            paid = {0: True, 1: True}
            for s in voters:
                paid[s] = pay_cost(s, o)
            if o["cost"] and o["soft"] and not paid[o["cost"]["seat"]]:
                apply_eff(o["soft"])
                log.append(f"弃不出「{o['cost']['card']}」，改判："
                           + "、".join(f"{k}{C.signed(v)}" for k, v in o["soft"].items()))
            else:
                apply_eff(o["tracks"])
            # 密报应验：谁手里的密报正好指向被执行的这一项，谁的暗账就兑现
            for ns in (0, 1):
                nk, ntrack, ndelta = state.notes[ns]
                if nk and nk == key_exec:
                    tracks[TRACK_INDEX[ntrack]] = _clamp(tracks[TRACK_INDEX[ntrack]] + ndelta)
                    log.append(f"密报应验（{C.ROLES[ns]}）：{ntrack}{C.signed(ndelta)}")
            if o["debt"]:
                debt = max(0, debt + o["debt"])
            if o["flag"]:
                flags.add(o["flag"])
            cs = 0 if (o["char"] and C.CHARS[o["char"]]["side"] == "inner") else 1
            if o["char"] and o["char"] not in chars[cs]:
                chars[cs].append(o["char"])
            if debt == 0 and not debt_bonus and state.debt > 0:
                tracks[TRACK_INDEX["圣眷"]] = _clamp(tracks[TRACK_INDEX["圣眷"]] + 1)
                debt_bonus = True
                log.append("圣债清偿！圣眷 +1（一次性）")
            if v0 == v1:
                log.append(f"两票一致，执行「{o['label']}」：{C.describe_option(o)}")
            else:
                owner = 0 if o["side"] == "inner" else 1
                log.append(f"{C.ROLES[owner]}动用{C.SIDE_LABEL[o['side']]}专属拍板权，"
                           f"执行「{o['label']}」：{C.describe_option(o)}")
        else:
            stalled = True
            for s, v in ((0, v0), (1, v1)):
                pay_cost(s, opts[v])
            tracks[TRACK_INDEX["王意"]] = _clamp(tracks[TRACK_INDEX["王意"]] + 1)
            log.append("两票不同 → 僵持：事件不了了之（中立结果 = 无效果），王意 +1")

        return replace(
            state, tick=state.tick + 1, phase="play", to_act=0,
            tracks=tuple(tracks),
            hands=(tuple(hands[0]), tuple(hands[1])),
            discards=(tuple(discards[0]), tuple(discards[1])),
            chars=(tuple(chars[0]), tuple(chars[1])),
            flags=frozenset(flags), debt=debt, debt_bonus_given=debt_bonus,
            votes=votes, vote_gap=stalled,
            notes=(("", "", 0), ("", "", 0)),
            plays_left=(state.plays_per_turn, state.plays_per_turn),
            finished=(False, False),
            log=tuple(log), history=self._hist(state, log),
        )

    def _do_play(self, state: KingdomsState, seat: int, act: str) -> KingdomsState:
        side = C.ROLE_SIDE[seat]
        log: list[str] = []
        legal = self._legal_play(state, seat)
        if act not in legal:
            log.append(f"{C.ROLES[seat]}提交了非法动作 {act!r}，按 END 兜底")
            act = "END"

        tracks = list(state.tracks)
        hands = [list(state.hands[0]), list(state.hands[1])]
        discards = [list(state.discards[0]), list(state.discards[1])]
        chars = [list(state.chars[0]), list(state.chars[1])]
        table = list(state.table)
        plays_left = list(state.plays_left)
        finished = list(state.finished)
        debt = state.debt

        def take_card(uid_: str):
            idx = next((i for i, c in enumerate(hands[seat]) if c.uid == uid_), None)
            if idx is None:
                return None
            return hands[seat].pop(idx)

        def edict_index(eid: str):
            return next((i for i, e in enumerate(table) if e.eid == eid), None)

        def fill_slots(ed_idx: int, n: int, want_label: str | None = None) -> int:
            ed = table[ed_idx]
            slots = list(ed.slots)
            got = 0
            for i, s in enumerate(slots):
                if got >= n:
                    break
                if s.side != side or s.filled:
                    continue
                if want_label is not None and s.label != want_label:
                    continue
                slots[i] = Slot(s.side, s.label, True)
                got += 1
            table[ed_idx] = replace(ed, slots=tuple(slots))
            return got

        def complete_check(ed_idx: int) -> None:
            ed = table[ed_idx]
            if any(not s.filled for s in ed.slots):
                return
            spec = C.EDICTS[ed.eid]
            table.pop(ed_idx)
            for k, v in spec["reward"].items():
                tracks[TRACK_INDEX[k]] = _clamp(tracks[TRACK_INDEX[k]] + v)
            log.append(
                f"王命 {ed.eid}「{spec['title']}」喂饱！奖励："
                + "、".join(f"{k}{C.signed(v)}" for k, v in spec["reward"].items())
            )

        played = False
        if act == "END":
            finished[seat] = True
            log.append(f"{C.ROLES[seat]}结束出牌")
        elif act.startswith("PAY:"):
            card = take_card(act.split(":")[1])
            if card is None:
                finished[seat] = True
                log.append(f"{C.ROLES[seat]}动作失效，按 END 兜底")
            else:
                discards[seat].append(card.label)
                before = debt
                debt = max(0, debt - state.gold_per_debt)
                log.append(f"{C.ROLES[seat]}还债：投「{card.label}」({card.uid})，债点 {before}→{debt}（不占出牌次数）")
                if debt == 0 and not state.debt_bonus_given and state.debt > 0:
                    tracks[TRACK_INDEX["圣眷"]] = _clamp(tracks[TRACK_INDEX["圣眷"]] + 1)
                    log.append("圣债清偿！圣眷 +1（一次性）")
        elif act.startswith("PLAY:"):
            _, uid_, eid = act.split(":", 2)
            card = take_card(uid_)
            ed_idx = edict_index(eid)
            if card is None or ed_idx is None:
                finished[seat] = True
                log.append(f"{C.ROLES[seat]}动作失效，按 END 兜底")
            else:
                got = fill_slots(ed_idx, 1, want_label=card.label)
                discards[seat].append(card.label)
                plays_left[seat] -= 1
                played = True
                log.append(f"{C.ROLES[seat]}出「{card.label}」({card.uid}) → 王命 {eid}，填 {got} 槽（剩 {plays_left[seat]} 次出牌）")
        elif act.startswith("FOLD:"):
            _, pair, eid = act.split(":", 2)
            u1, u2 = pair.split(",")
            c1, c2 = take_card(u1), take_card(u2)
            ed_idx = edict_index(eid)
            if c1 is None or c2 is None or ed_idx is None:
                finished[seat] = True
                log.append(f"{C.ROLES[seat]}动作失效，按 END 兜底")
            else:
                discards[seat].extend([c1.label, c2.label])
                got = fill_slots(ed_idx, 1)
                plays_left[seat] -= 1
                played = True
                log.append(f"{C.ROLES[seat]}折算：弃「{c1.label}」({c1.uid})「{c2.label}」({c2.uid}) → 王命 {eid}，顶 {got} 槽（剩 {plays_left[seat]} 次出牌）")
        elif act.startswith("CHAR:"):
            _, ch, eid = act.split(":", 2)
            ed_idx = edict_index(eid)
            if ch not in chars[seat] or ed_idx is None:
                finished[seat] = True
                log.append(f"{C.ROLES[seat]}动作失效，按 END 兜底")
            else:
                chars[seat].remove(ch)
                got = fill_slots(ed_idx, 2)
                plays_left[seat] -= 1
                played = True
                log.append(f"{C.ROLES[seat]}打出人物牌「{C.CHARS[ch]['name']}」→ 王命 {eid}，顶 {got} 槽（剩 {plays_left[seat]} 次出牌）")
        else:
            finished[seat] = True

        if played:
            ed_idx = next((i for i, e in enumerate(table) if e.eid == act.split(":")[-1]), None)
            if ed_idx is not None:
                complete_check(ed_idx)
            if plays_left[seat] <= 0:
                finished[seat] = True

        other = 1 - seat
        if finished[seat]:
            if finished[other]:
                phase, to_act = "resolve", -1
            else:
                phase, to_act = "play", other
        else:
            phase, to_act = "play", seat

        return replace(
            state, tick=state.tick + 1, phase=phase, to_act=to_act,
            tracks=tuple(tracks),
            hands=(tuple(hands[0]), tuple(hands[1])),
            discards=(tuple(discards[0]), tuple(discards[1])),
            chars=(tuple(chars[0]), tuple(chars[1])),
            table=tuple(table), plays_left=tuple(plays_left), finished=tuple(finished),
            debt=debt,
            debt_bonus_given=state.debt_bonus_given or (state.debt > 0 and debt == 0),
            log=tuple(log), history=self._hist(state, log),
        )

    def _do_resolve(self, state: KingdomsState) -> KingdomsState:
        log = ["── 朝会结算 ──"]
        overdue = [e for e in state.table if e.due <= state.court]
        if overdue:
            e = overdue[0]
            log.append(f"王命 {e.eid}「{C.EDICTS[e.eid]['title']}」到期没喂饱——钟摆王不需要办不成事的人")
            return self._end(state, "gallows", f"王命 {e.eid} 逾期未喂饱", log)

        ending = self._judge(state)
        if ending:
            detail = self._ending_detail(ending, state)
            log.append(f"结局：{C.ENDINGS[ending]['title']}（{detail}）")
            return self._end(state, ending, detail, log)

        court = state.court + 1
        log.append(f"朝会结算完毕，进入第 {court} 朝会")
        return replace(
            state, tick=state.tick + 1, court=court, phase="start", to_act=-1,
            event="", event_auto=False, votes=("", ""), vote_gap=False,
            plays_left=(0, 0), finished=(False, False),
            log=tuple(log), history=self._hist(state, log),
        )

    def _end(self, state: KingdomsState, ending: str, detail: str, log: list[str]) -> KingdomsState:
        return replace(
            state, tick=state.tick + 1, phase="over", to_act=-1,
            ending=ending, ending_detail=detail,
            log=tuple(log), history=self._hist(state, log),
        )

    def _judge(self, state: KingdomsState) -> str:
        t = {name: state.tracks[i] for i, name in enumerate(C.TRACKS)}
        f = state.flags
        if t["王意"] >= 8 and all(x in f for x in C.MONEY_FLAGS) and t["国库"] <= 3:
            return "raven"
        if t["王意"] >= 9:
            return "gallows"
        if t["民心"] <= 1:
            return "people_bell"
        if t["军心"] <= 1 or (t["军心"] >= 9 and t["王意"] >= 6):
            return "swords_council"
        if t["国库"] <= 1:
            return "empty_treasury"
        if t["圣眷"] <= 1 or t["圣眷"] >= 9:
            return "white_crown"
        if state.court >= state.max_courts:
            if all(x in f for x in C.PAGES_FLAGS) and t["王意"] >= 6:
                return "pendulum_stop"
            if state.debt == 0 and t["民心"] >= 7 and t["军心"] >= 7 and t["王意"] <= 5:
                return "dual_regency"
            if state.debt == 0 and t["王意"] <= 8:
                return "loyal_end"
            return "white_crown"
        return ""

    def _ending_detail(self, ending: str, state: KingdomsState) -> str:
        t = {name: state.tracks[i] for i, name in enumerate(C.TRACKS)}
        if ending == "pendulum_stop":
            return "集齐密诏残页·壹/贰/叁 + 撑满 40 朝会 + 终局王意 ≥6"
        if ending == "dual_regency":
            return "撑满 40 朝会 + 圣债清偿 + 民心≥7 + 军心≥7 + 王意≤5"
        if ending == "loyal_end":
            return "撑满 40 朝会 + 圣债清偿 + 五轨无崩盘 + 王意≤8"
        if ending == "raven":
            return "王意≥8 + 两张私房钱齐 + 国库≤3"
        if ending == "gallows":
            return f"王意 {t['王意']}≥9"
        if ending == "people_bell":
            return f"民心 {t['民心']}≤1"
        if ending == "swords_council":
            return f"军心 {t['军心']} 触线（≤1，或 ≥9 且王意 {t['王意']}≥6）"
        if ending == "empty_treasury":
            return f"国库 {t['国库']}≤1"
        if ending == "white_crown":
            if state.court >= state.max_courts and state.debt > 0:
                return f"第 {state.max_courts} 朝会结束，圣债还欠 {state.debt} 点"
            return f"圣眷 {t['圣眷']} 触线（≤1 或 ≥9）"
        return ""

    # ======================================================================
    # 合法动作
    # ======================================================================
    def _legal(self, state: KingdomsState, seat: int) -> list[str]:
        if self.is_terminal(state):
            return ["STAY"]
        if state.phase == "vote":
            return self._legal_votes(state, seat)
        if state.phase == "play" and state.to_act == seat:
            return self._legal_play(state, seat)
        return ["STAY"]

    def _can_vote(self, state: KingdomsState, seat: int, opt: dict) -> bool:
        if opt["side"] and opt["side"] != C.ROLE_SIDE[seat]:
            return False
        cost = opt["cost"]
        if cost and cost["seat"] == seat and not opt["soft"]:
            return any(c.label == cost["card"] for c in state.hands[seat])
        return True

    def _legal_votes(self, state: KingdomsState, seat: int) -> list[str]:
        ev = C.EVENTS.get(state.event)
        if not ev or not ev["options"]:
            return ["STAY"]
        out = [f"VOTE:{o['key']}" for o in ev["options"] if self._can_vote(state, seat, o)]
        return out or [f"VOTE:{ev['options'][0]['key']}"]

    def _legal_play(self, state: KingdomsState, seat: int) -> list[str]:
        side = C.ROLE_SIDE[seat]
        hand = state.hands[seat]
        out: list[str] = []
        for e in state.table:
            open_slots = [s for s in e.slots if s.side == side and not s.filled]
            if not open_slots:
                continue
            labels_open = {s.label for s in open_slots}
            for c in hand:
                if c.label in labels_open:
                    out.append(f"PLAY:{c.uid}:{e.eid}")
            if len(hand) >= 2:
                for i in range(len(hand)):
                    for j in range(i + 1, len(hand)):
                        out.append(f"FOLD:{hand[i].uid},{hand[j].uid}:{e.eid}")
            if len(open_slots) >= 2:
                for ch in state.chars[seat]:
                    out.append(f"CHAR:{ch}:{e.eid}")
        if seat == 0 and state.debt > 0:
            for c in hand:
                if c.label == C.DEBT_CARD:
                    out.append(f"PAY:{c.uid}")
        out.append("END")
        return out

    # ======================================================================
    # 视图辅助
    # ======================================================================
    def _roll_note(self, rng: random.Random, key: str) -> tuple[str, str, int]:
        kind = "risk" if rng.random() < C.NOTE_RISK_CHANCE else "boon"
        track, delta = rng.choice(C.NOTE_POOL[kind])
        return (key, track, int(delta))

    def _note_view(self, state: KingdomsState, seat: int) -> dict | None:
        """密报视图：只给本人（observe.you.note），不进 visible。"""
        if state.phase != "vote" or not state.event or state.event not in C.EVENTS:
            return None
        key, track, delta = state.notes[seat] if seat in (0, 1) else ("", "", 0)
        if not key or not delta:
            return None
        ev = C.EVENTS[state.event]
        label = next((o["label"] for o in ev["options"] if o["key"] == key), key)
        # 王意涨是坏事、跌是好事，其余三轨反过来
        bad = (delta > 0) if track == "王意" else (delta < 0)
        if bad:
            tail = "若照此办，只怕要出岔子"
        else:
            tail = "若照此办，底下藏着的好处也就到手了"
        text = (f"密报（仅你可见）：「{label}」这一条有外人不知道的底细——"
                f"{tail}：{track}{C.signed(delta)}。")
        return {
            "opt": key, "opt_label": label, "track": track, "delta": int(delta),
            "kind": "risk" if bad else "boon", "text": text,
        }

    def _edict_view(self, state: KingdomsState, e: Edict) -> dict:
        spec = C.EDICTS[e.eid]
        inner = [s for s in e.slots if s.side == "inner"]
        outer = [s for s in e.slots if s.side == "outer"]
        return {
            "id": e.eid,
            "title": spec["title"],
            "category": spec["category"],
            "text": spec["text"],
            "due": e.due,
            "days_left": e.due - state.court + 1,
            "slots": {
                "inner": [{"label": s.label, "filled": s.filled} for s in inner],
                "outer": [{"label": s.label, "filled": s.filled} for s in outer],
            },
            "inner_left": sum(1 for s in inner if not s.filled),
            "outer_left": sum(1 for s in outer if not s.filled),
            "reward": dict(spec["reward"]),
        }

    def _event_view(self, state: KingdomsState):
        if not state.event or state.event not in C.EVENTS:
            return None
        ev = C.EVENTS[state.event]
        opts = []
        for o in ev["options"]:
            opts.append({
                "key": o["key"],
                "label": o["label"],
                "side": o["side"],
                "effects": C.describe_option(o),
                "tracks": dict(o["tracks"]),
                "debt": o["debt"],
                "flag": o["flag"],
                "char": o["char"],
                "cost": dict(o["cost"]) if o["cost"] else None,
                "soft": dict(o["soft"]) if o["soft"] else None,
                "available": [self._can_vote(state, s, o) for s in (0, 1)],
            })
        return {
            "id": ev["id"],
            "title": ev["title"],
            "text": ev["text"],
            "options": opts,
            "auto": bool(ev["auto"]),
            "votes": list(state.votes),
            "stalled": bool(state.vote_gap),
            # 今天两位大臣手里有没有密报（内容不公开）
            "rumored": any(n[0] for n in state.notes),
        }

    def _outcome(self, state: KingdomsState) -> str:
        if not state.ending:
            return ""
        return "win" if C.ENDINGS[state.ending]["win"] else "loss"