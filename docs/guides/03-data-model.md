# 03 · 数据模型

一开始定死，三种对局模式共用同一套 `Match` + 回放 + 日志结构，仅 `mode` 与调度不同。

```
TABLE User        { id, handle, role, rating_global, created_at }

TABLE Game        { id, slug, name, ruleset_version, engine_image,
                  visibility_mode [fog_of_war|full|hidden_info],
                  max_players, min_players, tick_rate_ms,
                  baseline_bot_version_id, status [active|deprecated] }

TABLE GameVersion { id, game_id, version, ruleset_json, engine_image_digest, deprecated_at }

TABLE Bot         { id, owner_id, game_id, name, visibility [private|public],
                  status [active|banned], created_at }

TABLE BotVersion  { id, bot_id, version, source_bundle_key, build_image_digest,
                  language, entrypoint, build_status, build_log_key, created_at }  -- 不可变

TABLE BaselineBot { id, game_id, name, difficulty [tier0..tierN], bot_version_id, is_default }

TABLE Match       { id, game_id, game_version_id, mode [ladder|challenge|live|tournament],
                  status [queued|running|finished|error|voided],
                  seed, ruleset_snapshot_json, created_by,
                  created_at, started_at, finished_at, replay_key, result_json }

TABLE MatchSeat   { id, match_id, seat_index, bot_version_id, user_id,
                  is_baseline, rating_before, rating_after, score,
                  outcome [win|loss|draw|timeout|crash|disqualified], log_key }  -- log 仅 owner 可见

TABLE Ladder      { id, game_id, name, season_id, elo_k, ranking_algo }

TABLE LadderEntry { ladder_id, bot_version_id, rating, rd, matches_played,
                  wins, losses, draws, last_played_at }

TABLE LiveSession { id, game_id, status, max_players, tick_rate_ms, visibility, created_by }

TABLE LiveSeat    { session_id, seat_index, bot_version_id, user_id, status }

TABLE Replay      { id, match_id, viewer_format, hash_alg, hash_val,
                  visibility [public|participants_only], object_key }
```

## 关键约束

- `BotVersion` 提交后**不可变**。
- 规则/引擎升级走 `GameVersion`；旧对局靠 `ruleset_snapshot_json` + `game_version_id` 仍可复现。
- `MatchSeat.log_key` 对应日志仅 owner 可见，任何 API 不向他人暴露。
