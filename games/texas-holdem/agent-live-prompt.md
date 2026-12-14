# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 无限注单挑德州，盲注 1/2，起始 200（100BB），打到 `max_hands` 手或一方破产。
- 难度 {{difficulty_stars}} / 5；限定开发用时 {{time_limit_s}} 秒。
- 动作词表（不传筹码数，只挑档位，金额由引擎算）：
  `FOLD` / `CHECK` / `CALL` / `RAISE:min` / `RAISE:half` / `RAISE:pot` / `RAISE:allin` / `STAY`。
- 合法性只信本次快照的 `legal_actions`：没人下注时没有 FOLD/CALL，只有 CHECK；
  面对下注才有 FOLD/CALL。**发不在 `legal_actions` 里的动作会被兜底**（check 或 fold），等于白送一手。

## 快照长什么样（这里的字段跟本地 `act(obs)` 不一样，别照抄别的文档）

`GET .../turn` 和 `POST .../actions` 返回同一个结构：

```json
{
  "type": "live_state",
  "session_id": "…", "version": 37, "finished": false,
  "state": {
    "tick": 37, "you": 0,
    "hand_no": 3, "street": 1, "street_name": "flop",
    "board": ["Ah","7d","2c"], "pot": 24, "current_bet": 8, "min_raise": 8,
    "to_act": 0, "button": 1, "sb": 1, "bb": 2,
    "players": [{"seat":0,"stack":188,"bet":0,"total":12,"folded":false,"allin":false},
                {"seat":1,"stack":180,"bet":8,"total":20,"folded":false,"allin":false}],
    "last_result": null, "match_done": false
  },
  "private": {
    "seat": 0, "hole": ["As","Kd"], "stack": 188, "bet": 0, "total": 12,
    "to_call": 8, "your_turn": true, "made_hand": "high_card"
  },
  "awaiting_you": true, "awaiting_seat": 0,
  "legal_actions": ["FOLD","CALL","RAISE:min","RAISE:half","RAISE:pot","RAISE:allin"]
}
```

要点：

- **底牌在 `private.hole`**，不在 `state`；对手底牌永远不下发，摊牌后才会出现在 `state.last_result` / `players[].cards`。
- `state.you` 是座位号（整数），不是对象。
- `awaiting_you=true` 才该出招；否则继续长轮询。
- 有一手结束会带 `state.last_result`（winners / label / deltas / board），拿它校准自己的牌力判断。
- `finished=true` 时多一个 `end`：终局筹码、胜负、每手摘要。

## 循环写法

```python
while True:
    if snap["finished"]:
        break
    if snap["awaiting_you"]:
        act = decide(snap["state"], snap["private"], snap["legal_actions"])
        if not ack["accepted"]:                  # 动作过期/已不是你的轮次，接着轮就行
            continue
```

- `GET .../turn` 自己会阻塞到轮到你，不用自己 sleep 轮询；`timeout_ms` 给 15000，
  超时返回是正常的（对局还在等，接着再问）。
- `accepted=false` 不判负，说明这一手没吃进去（对手先动了或已不是你的轮次），继续轮即可。
- 不要堆并发轮询：一个 session 只用一个循环。

## 策略提示

- 翻前位置说话：单挑庄家位（下小盲、翻前先动）可以很宽；非庄家位收紧。
- 翻后算底池赔率：`to_call / (pot + to_call)` 就是跟注需要的胜率。
- `made_hand` 只是当前成手，不包含听牌价值；干燥面顶对能打三条街，四花面顶对就是抓鸡。
- 对 `texas_random` 别诈唬，直接价值下注；对 `texas_aggressive` 降低诈唬频率、加大价值注。

## 游戏特有约束

- 别把 token 写进日志或回放请求里；token 只走 header。
