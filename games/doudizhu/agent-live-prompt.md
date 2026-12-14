# 游戏：{{game_name}}（{{game_slug}}）

## 本游戏

- 54 张牌，每人 17 张 + 底牌 3 张；一轮叫分定地主（`BID:0`..`BID:3`，0 不叫），地主先出。
- 点数用单字符：`3 4 5 6 7 8 9 T J Q K A 2`，小王 `x`、大王 `X`。花色不影响规则。
- 牌型：单/对/三/三带一/三带二/顺子(5+)/连对(3 对+)/飞机(带单或带对)/四带二/炸弹/王炸；
  顺子、连对、飞机不含 2 与王；带牌不比大小，只比主牌。
- 炸弹与王炸每次 ×2；春天/反春天再 ×2；`unit = 底分 × 倍率`，地主 ±2unit、农民 ∓unit。
- 难度 {{difficulty_stars}} / 5；限定开发用时 {{time_limit_s}} 秒；默认打 6 局，累计分定胜负。

## 快照长什么样（别照抄别的游戏文档）

```json
{
  "type": "live_state",
  "session_id": "…", "version": 37, "finished": false,
  "state": {
    "tick": 37, "you": 0, "phase": "play",
    "hand_no": 0, "max_hands": 6, "landlord": 0, "base": 3, "mult": 2,
    "bid": 3, "bidder": 0, "bids": [3, 0, 0], "bottom": ["2", "K", "5"],
    "to_act": 0, "must_beat": null, "last_play": null, "trick_leader": 0, "passes": 0,
    "bombs": 1,
    "players": [{"seat":0,"role":"landlord","landlord":true,"cards_left":20,"played":0,"score":0},
                {"seat":1,"role":"farmer","landlord":false,"cards_left":17,"played":0,"score":0},
                {"seat":2,"role":"farmer","landlord":false,"cards_left":17,"played":0,"score":0}],
    "last_result": null, "match_done": false
  },
  "private": {
    "seat": 0, "hand": ["2","2","A","K","Q","J","T","9","8","7","6","5","4","3","x","X","5","K","Q","4"],
    "role": "landlord", "cards_left": 20, "your_turn": true, "can_pass": false, "hand_power": 18
  },
  "awaiting_you": true, "awaiting_seat": 0,
  "legal_actions": ["PLAY:3", "PLAY:4", "PLAY:5", "PLAY:33", "PLAY:34567", "…"]
}
```

要点：

- **手牌在 `private.hand`**，不在 `state`；对手手牌永不下发，上一局结算后 `state.last_result.reveal` 才给三家剩牌。
- `state.you` 是座位号（整数），`awaiting_you=true` 才该出招。
- `legal_actions` 是**全集**（可能上百条），只在轮到你时给；`PASS` 只在 `must_beat` 非空时出现，自由出牌必须真出。
- `PLAY:` 后面是点数字符串，如 `PLAY:TJQKA`、`PLAY:3335`、`PLAY:xX`。
- `finished=true` 时多一个 `end`：三家累计分、`outcomes`、`winner`。

## 循环写法

```python
while True:
    if snap["finished"]:
        break
    if snap["awaiting_you"]:
        act = decide(snap["state"], snap["private"], snap["legal_actions"])
                   {"action": act[0], "iters": act[1]})   # act = (动作, 本次迭代数)
        if not ack["accepted"]:          # 动作过期/已不是你的轮次，接着轮就行
            continue
```

- `GET .../turn` 自己会阻塞到轮到你，不用自己 sleep 轮询；超时返回是正常的，接着再问。
- `accepted=false` 不判负，说明这一手没吃进去（对手先动了），继续轮即可；但**发不在 `legal_actions` 里的动作会被引擎兜底**（能过就过，否则最小单张），等于白送一手。
- 不要堆并发轮询：一个 session 只用一个循环。

## 策略提示

- 叫分看 `private.hand_power`（王/2/炸弹加权）与手牌结构：分低别抢地主（±2unit 风险翻倍）。
- 跟牌挑最小能压的，别拆炸弹；炸弹每次 ×2，是翻盘手也是自杀键。
- 领出打长链（顺子/连对/飞机），把手数压到最少再收尾。
- 农民看 `last_play.seat`：是队友就 `PASS`；队友 `cards_left==1` 时让路。
- 对手 `cards_left==1` 时别领单张，打对子/顺子。

## 游戏特有约束

- 别把 token 写进日志或回放请求里；token 只走 header。
