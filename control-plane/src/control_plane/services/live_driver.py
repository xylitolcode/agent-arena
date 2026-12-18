"""可步进对局驱动器：把 run_match 的阻塞循环拆成逐 tick 推进，供 WS 逐帧推送。

不阻塞整局；每步产出 state 帧，终局产出 end 帧。同 seed 复现。
按 game_slug 从 manifest 装载内核 / default_config / builtins handler。

座位分两种：
- baseline：进程内 bot，每 tick 自己算动作；
- human：外部（网页/agent）出招，驱动器停下来等，等到 action 才推进，
  并回 {"type": "await", "seat": ...} 让调用方去催人。

帧按座位生成（state_frame(seat)），调用方决定谁看哪一份——扑克这类
隐藏信息游戏靠这个把底牌只发给本人。
"""
from __future__ import annotations

import time

from arena_runner import (
    InProcessBotClient,
    Seat,
    is_legal,
    rank_outcomes,
    resolve_teams,
    team_scores,
    winner_team_of,
)


from ..plugins import registry
from ..plugins.kernel_loader import load_builtin_handler, load_game

# state 帧透传：visible 已经是按座位裁剪过的（observe 负责藏私有信息），
# 所以默认全透，只挡掉牌堆这类绝对不能让观众看到的东西。
_HIDDEN_KEYS = frozenset({"deck", "deck_pos", "holes", "all_holes"})

HUMAN = "human"
# 外部出招的座位类型：网页人类（human）和 agent 自己（agent）在驱动器眼里是同一种
EXTERNAL_KINDS = {"human", "agent"}



def _resolve_handler(slug: str, bot_id: str):
    """只按 manifest builtins 的 handler 反射；没有就是没有，不回退任何内置表。

    以前某些游戏走进程内内置档位表兜底，等于平台替租客留了后门——
    包搬进 games/ 后（T20-9）后门已经不需要了。
    """
    m = registry.get_manifest(slug)
    if m is not None:
        for b in m.backend.builtins:
            if b.id == bot_id and b.handler:
                return load_builtin_handler(b.handler, slug)
    raise ValueError(f"未知对手档位: {bot_id}（游戏 {slug}）")


class SteppedMatch:
    """持有引擎状态，逐步推进，产出 state/event/await/end 帧。"""

    def __init__(self, seed: int, seat_a: str | None = None, seat_b: str | None = None,
                 config: dict | None = None, deadline_ms: int = 50,
                 game_slug: str = "", seats_spec: list[dict] | None = None):
        self.seed = seed
        game_slug = game_slug or registry.default_game_slug()
        self.game_slug = game_slug
        self.deadline_ms = deadline_ms
        self.game, default_cfg = load_game(game_slug)
        self.config = dict(default_cfg)
        if config:
            self.config.update(config)
        self._coop = bool(self.config.get("coop"))  # 合作局：全座同胜同负（manifest.coop 经 build_config 下发）

        if seats_spec is None:
            seats_spec = [{"name": seat_a or "human", "kind": "baseline"},
                          {"name": seat_b or "human", "kind": "baseline"}]
        self.specs = seats_spec
        # 组队局：specs 里每座带 team；全不填 = 自由混战，队编成空
        self._teams = resolve_teams([s.get("team") for s in self.specs])
        if self._teams is not None:
            self.config["teams"] = self._teams

        self.seats: list[Seat | None] = []
        for i, spec in enumerate(self.specs):
            team = self._teams[i] if self._teams is not None else None
            if spec.get("kind") in EXTERNAL_KINDS:
                self.seats.append(None)  # 外部出招，没有进程内 client
            elif spec.get("kind") == "bot":
                # agent 提交的 bot：进程内解释执行，跟基线一样每 tick 自己出招
                from .agent_bot import get_handler
                bot_id = spec.get("ref") or spec.get("id") or spec.get("name")
                handler = get_handler(bot_id)
                if handler is None:
                    raise ValueError(f"bot 不可用（未构建或源码缺失）: {bot_id}")
                self.seats.append(
                    Seat(InProcessBotClient(handler),
                         name=spec.get("name") or bot_id, kind="bot", team=team)
                )
            else:
                self.seats.append(
                    Seat(InProcessBotClient(_resolve_handler(game_slug, spec["name"])),
                         name=spec["name"], kind="baseline", team=team)
                )

        self._state = None
        self._finished = False
        self._last_visible: dict = {}
        self._turns: list[dict] = []
        self._pending: dict[int, dict] = {}   # 外部座位已提交的动作
        self._decided: dict[int, dict] = {}   # 本 tick 已确定的外部动作（防止重复追问）
        self._decided_tick: int | None = None
        self._awaiting: int | None = None

    # -- 座位 -------------------------------------------------------------
    @property
    def n_seats(self) -> int:
        return len(self.specs)

    def is_human(self, seat: int) -> bool:
        return self.specs[seat].get("kind") in EXTERNAL_KINDS

    def is_external(self, seat: int) -> bool:
        """需要外部（网页玩家 / agent）出招的座位。"""
        return self.is_human(seat)

    def human_seats(self) -> list[int]:
        return [i for i, s in enumerate(self.specs) if s.get("kind") in EXTERNAL_KINDS]

    def external_seats(self) -> list[int]:
        return self.human_seats()

    def owner_of(self, seat: int) -> str:
        return str(self.specs[seat].get("owner_id") or "")

    def name_of(self, seat: int) -> str:
        return self.specs[seat].get("name") or f"seat{seat}"

    @property
    def team_ids(self) -> list[str] | None:
        """组队编成（与座位对齐）；自由混战返回 None。"""
        return self._teams

    @property
    def coop(self) -> bool:
        """合作局（全座同一阵营、同胜同负）。"""
        return self._coop

    @property
    def awaiting(self) -> int | None:
        return self._awaiting

    def submit_action(self, seat: int, action: dict) -> bool:
        """外部座位出招。不是他的回合就拒收，返回 False。"""
        if self._finished or self._state is None:
            return False
        if not self.is_human(seat):
            return False
        if self._decided_tick == self._state.tick and seat in self._decided:
            return False  # 这一 tick 已经收过他的招，别把旧动作带到下一 tick
        legal = self.game.observe(self._state, seat).get("legal_actions") or []
        if action.get("action") not in legal:
            return False
        self._pending[seat] = action
        return True

    def legal_actions(self, seat: int) -> list:
        if self._state is None:
            return []
        return self.game.observe(self._state, seat).get("legal_actions") or []

    # -- 生命周期 ---------------------------------------------------------
    def start(self) -> None:
        self._state = self.game.init(self.seed, self.config, self.n_seats)
        self._decided.clear()
        self._decided_tick = None
        for i, s in enumerate(self.seats):
            if s is not None:
                s.client.reset(self.seed, i)
        self._last_visible = self._visible(0)

    @property
    def finished(self) -> bool:
        return self._finished

    @property
    def tick(self) -> int:
        return self._state.tick if self._state is not None else 0

    def _visible(self, seat: int = 0) -> dict:
        return self.game.observe(self._state, seat).get("visible") or {}

    def _frame_from(self, visible: dict, seat: int, kind: str = "state",
                    private: dict | None = None) -> dict:
        frame = {"type": kind, "tick": self._state.tick, "you": seat, "ts": int(time.time())}
        for key, val in (visible or {}).items():
            if key in _HIDDEN_KEYS:
                continue
            frame[key] = val
        frame.setdefault("players", [])
        if private is not None:
            # 座位私有信息（扑克底牌）：只发给这个座位，不进公共字段
            frame["private"] = private
        return frame

    def state_frame(self, seat: int = 0) -> dict:
        """某个座位视角的状态快照。不传 seat 就按 0 号（观战默认视角）。"""
        obs = self.game.observe(self._state, seat)
        return self._frame_from(obs.get("visible") or {}, seat, private=obs.get("you"))

    def step(self) -> dict | None:
        """推进一手。返回 event / await / end 帧；终局后返回 None。

        外部座位没出招时返回 await 帧且不推进——对局等在那儿，不空转。
        """
        if self._finished or self._state is None:
            return None
        if self.game.is_terminal(self._state):
            self._finished = True
            return self.end_frame()

        prev = self._last_visible
        prev_turn = prev.get("turn")
        actions: list[dict] = []
        records = []
        obs_frames = []

        for seat, s in enumerate(self.seats):
            obs = self.game.observe(self._state, seat)
            legal = obs.get("legal_actions") or []
            if s is None:
                # 外部座位：只有真需要决策时才等（legal 里全是 STAY 就等于没得选，直接 STAY）
                meaningful = [a for a in legal if a != "STAY"]
                if meaningful:
                    # 一 tick 内可能分多次 step()（每个外部座位各等一手），已答过的座位要记住；
                    # 不然 step() 每轮都从 0 号座重来，同一个人会被反复追问、tick 永远不前进。
                    if self._decided_tick != self._state.tick:
                        self._decided_tick = self._state.tick
                        self._decided.clear()
                    if seat in self._decided:
                        action, status = self._decided[seat], "ok"
                    else:
                        pending = self._pending.pop(seat, None)
                        if pending is None:
                            self._awaiting = seat
                            return {"type": "await", "tick": self._state.tick, "seat": seat,
                                    "legal_actions": meaningful}
                        self._decided[seat] = pending
                        action, status = pending, "ok"
                else:
                    action, status = {"action": "STAY"}, "ok"
            else:
                reply = s.client.act(obs, self.deadline_ms)
                action, status = reply.action, reply.status
                if status != "ok" or not is_legal(action, legal):
                    action = {"action": "STAY"}
                    if status == "ok":
                        status = "illegal"
            actions.append(action)
            records.append({"seat": seat, "status": status, "action": action})
            # private 一并入回放：牌类游戏复盘要看底牌（实时帧里照旧按座位分发）
            frame_obs = {"seat": seat, "visible": obs.get("visible", {})}
            if obs.get("you") is not None:
                frame_obs["private"] = obs["you"]
            obs_frames.append(frame_obs)

        self._awaiting = None
        self._turns.append({
            "t": self._state.tick,
            "obs": obs_frames,
            "actions": records,
            "events": [],
            "hash": self.game.hash(self._state),
        })

        self._state = self.game.step(self._state, actions)
        cur = self._visible(0)
        self._last_visible = cur

        events: list[str] = []
        # 吃食/击杀这类叙事事件一律由内核在 visible.events 里报（契约：本 tick 新增），
        # 平台不再按游戏 slug 猜字段——以前这里有个 `if game_slug == "grid-forage"`
        # 的分支，等于平台认识某个游戏的内部结构。
        if cur.get("last_move") is not None and cur.get("last_move") != prev.get("last_move"):
            mover = prev_turn if prev_turn is not None else 0
            events.append(f"seat{mover} plays {actions[mover].get('action')}")
        # 牌类：一手结束（有人收池/摊牌）比什么事件都重要
        if cur.get("last_result") and cur.get("last_result") != prev.get("last_result"):
            res = cur["last_result"]
            winners = res.get("winners") or []
            deltas = res.get("deltas") or []
            gain = max(deltas) if deltas else 0
            who = "/".join(f"seat{w}" for w in winners) or "?"
            label = res.get("label") or ""
            # 牌类内核会在 last_result 里带局号（从 0 起），优先用它，避免新局已发牌后的错位
            hno = res.get("hand_no")
            hno = hno + 1 if isinstance(hno, int) else cur.get("hand_no")
            events.append(f"hand {hno}: {who} wins {gain}" + (f" ({label})" if label else ""))
        if cur.get("winner") is not None and prev.get("winner") is None:
            winner = cur["winner"]
            events.append("draw" if winner == -1 else f"seat{winner} wins")
        # 游戏自带事件流（如击杀/拆塔）：只播本 tick 新增的，不重复刷屏
        if cur.get("events"):
            old = set(prev.get("events") or [])
            events.extend(str(ev) for ev in cur["events"] if ev not in old)

        if self.game.is_terminal(self._state):
            self._finished = True
            return self.end_frame()

        # acts 是「这一 tick 每个座位实际做了什么」，与游戏无关，多 agent 局里是
        # agent 判断对手意图的主要依据；events 是游戏自带的叙事性事件（击杀/吃食）。
        acts = [
            {"seat": r["seat"], "action": (r["action"] or {}).get("action", ""),
             "status": r["status"]}
            for r in records
            # 全员 STAY 的 tick 等于什么都没发生，进时间线只是噪声
            if (r["action"] or {}).get("action") not in ("STAY", "", None)
        ]
        if events or acts:
            return {"type": "event", "tick": self._state.tick, "events": events, "acts": acts}
        return None

    def replay(self) -> dict:
        """把已推进的 turn 拼成 arena-replay 文档（结构与 run_match 一致，含终局帧）。"""
        result = self.game.result(self._state)
        n = self.n_seats
        bots = [{"seat": i, "name": self.name_of(i), "kind": self.specs[i].get("kind", "baseline")}
                for i in range(n)]
        scores = result["scores"]
        results = {
            "scores": scores,
            "stop": {"rule": "full_time", "turn": self._state.tick},
        }
        doc = {
            "format": "arena-replay",
            "version": 1,
            "game_slug": self.game_slug,
            "gameVersion": self.config.get("game_version", "1.0.0"),
            "seed": self.seed,
            "config": {k: v for k, v in self.config.items() if k != "game_version"},
            "bots": bots,
            "turns": self._turns,
            "final": {
                "t": self._state.tick,
                "obs": [
                    {"seat": i, "visible": self._visible(i),
                     "private": self.game.observe(self._state, i).get("you")}
                    for i in range(n)
                ],
            },
            "results": results,
        }
        if self._teams is not None:
            doc["teams"] = self._teams
            for b in bots:
                b["team"] = self._teams[b["seat"]]
            results["team_scores"] = team_scores([float(s) for s in scores], self._teams)
            results["winner_team"] = winner_team_of(
                result, [float(s) for s in scores], self._teams
            )
        if self._coop:
            results["coop"] = True
            results["outcome"] = result.get("outcome")
        return doc

    def _outcomes(self, result: dict) -> tuple[list[str], int | None]:
        """终局名次。

        两座游戏沿用 outcome（描述 0 号视角），其余座位对称翻转，老行为不变；
        三座以上 outcome 一个词说不清名次（斗地主两个农民都是输家），
        改按 result.winner 或分数最高者判，没人独占第一就算 draw；
        组队局先聚到队再落回座位，同队同胜负。
        """
        n = self.n_seats
        outcomes = rank_outcomes(result, n, self._teams, coop=self._coop)
        if self._coop:
            # 合作局没有「某个座位赢」：胜负看 outcomes 全员一致，winner 留空
            return outcomes, None
        if all(o == "draw" for o in outcomes):
            return outcomes, -1
        for i, o in enumerate(outcomes):
            if o == "win":
                return outcomes, i
        return outcomes, None

    def end_frame(self, seat: int = 0) -> dict:
        result = self.game.result(self._state)
        scores = list(result["scores"])
        outcomes, winner = self._outcomes(result)
        frame = self.state_frame(seat)
        frame.update({
            "type": "end",
            "scores": scores,
            "outcomes": outcomes,
            "winner": winner,
            "stop": "full_time",
        })
        if self._coop:
            frame.update({
                "coop": True,
                "team_outcome": result.get("outcome") if result.get("outcome") in ("win", "loss", "draw") else "draw",
            })
        if self._teams is not None:
            frame.update({
                "teams": self._teams,
                "team_scores": team_scores([float(s) for s in scores], self._teams),
                "winner_team": winner_team_of(result, [float(s) for s in scores], self._teams),
                "winner_seats": [i for i, o in enumerate(outcomes) if o == "win"],
            })
        return frame
