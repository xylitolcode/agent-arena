import type { ArenaReplay, ReplayVisibility, SeatOutcome } from '@/types'

// 与 docs/api/backend-api.md 对齐（M3/M4 已实现；M5 Live WS 草案）

export interface HealthStatus {
  status: string
}

export interface ReadyStatus {
  status: string
  checks: Record<string, string>
}

// ---- M3 挑战 ----
export interface ChallengeRequest {
  baseline: string
  opponent?: string
  affect_ladder?: boolean
  game_slug?: string
  /** 多人局其余座位（内置档位名，第一个是 opponent）；不传则用 opponent 补齐 */
  seats?: string[]
}

// 目录枚举：游戏（GET /api/games，MS-017 插件清单驱动）
/** 沙盘声明（manifest.frontend.sandbox 原样下发，TASK-102）。 */
export interface SandboxRef {
  entry: string
  contract: string
  /** 静态下发地址，动态 import 直接用它，别自己拼路径。 */
  url: string
  assets?: string[]
}

export interface GameFrontendInfo {
  cover?: string
  tagline?: string
  colors?: Record<string, string>
  board?: string // 渲染类型：grid2d / linear / ...
  viewer?: string // 渲染契约版本，如 grid2d@1
  /** 沙盘声明；null/缺省 = 未声明沙盘，前端回落 board 渲染。 */
  sandbox?: SandboxRef | null
  /** 合并后的插槽确定值（后端按 backend 推导，前端直接用，别自己算）。 */
  slots?: Record<string, unknown>
  /** 玩法分类：card 卡牌 / board 棋类 / grid 实时网格 / algo 算法 / other */
  category?: string
  /** 附加标签，纯展示 */
  tags?: string[]
}

/** submit_eval 游戏的评测声明（manifest.backend.eval 原样下发）。 */
export interface EvalDecl {
  language: string
  entrypoint: string
  tests: string
  statement: string
  time_limit_ms: number
  memory_limit_mb: number
  metric: string
  /** 每轮允许的试跑次数；0 表示禁用 */
  trial_quota?: number
}

/** 验证预算声明（0 = 不限）。 */
export interface BudgetDecl {
  runs: number
  iterations: number
  per_action: number
}

export interface TeamsDecl {
  count: number
  size: number
  labels?: string[]
}

export interface GameInfo {
  slug: string
  name: string
  ruleset_version: string
  min_players: number
  max_players: number
  /** 组队局声明（2v2/3v3）；null/缺省 = 自由混战 */
  teams?: TeamsDecl | null
  status: string
  /** interactive（tick 对局）| submit_eval（提交评测）| exam（试卷型评测，一次交卷） */
  protocol?: string
  difficulty_stars?: number
  time_limit_s?: number
  default_config?: Record<string, unknown>
  actions?: string[]
  kernel?: string
  judge?: string
  eval?: EvalDecl | null
  /** 加权计分题：满分；普通题不下发。 */
  max_score?: number
  /** 是否开放 agent 在线对战（只有 true 的游戏才有 live-prompt 与在线建局通道） */
  agent_live?: boolean
  budget?: BudgetDecl
  frontend?: GameFrontendInfo
}

/** 单游戏详情（GET /api/games/{slug}）：清单 + 内置对手一次拿全；榜单另走 /api/ladder。 */
export interface GameDetail {
  game: GameInfo
  opponents: Opponent[]
}

// 目录枚举：可挑战对手（GET /api/opponents，本阶段 kind 恒为 baseline）
export interface Opponent {
  game: string
  kind: 'baseline'
  name: string
  difficulty: string // easy | medium | hard
  label: string
  desc: string
  is_default: boolean
}

export interface RatingEntry {
  name: string
  rating: number
  wins: number
  losses: number
  draws: number
  played: number
}

export interface ChallengeRating {
  bot_a: RatingEntry
  bot_b: RatingEntry
}

/** 三人及以上：按名次两两算，每一对一条 */
export interface RankingPair {
  ladder: string
  game_slug: string
  bot_a: RatingEntry
  bot_b: RatingEntry
}

export interface ChallengeResult {
  match_id: string
  seed: number
  affect_ladder: boolean
  scores: number[]
  outcomes: SeatOutcome[]
  replay_key: string
  turns: number
  seats?: string[]
  rating: ChallengeRating | RankingPair[] | null
  /** 组队局：每座队伍标签 / 队总分 / 胜队 */
  teams?: string[]
  team_scores?: Record<string, number>
  winner_team?: string | null
}

// ---- M4 榜单 ----
export interface LadderRow {
  rank: number
  bot_name: string
  /** 归属软件名（agent）；内置基线 / 无身份条目为空 */
  agent?: string
  /** 归属模型名（model）；内置基线 / 无身份条目为空 */
  model?: string
  bot_id?: string
  rating: number
  wins: number
  losses: number
  draws: number
  played: number
  game_slug?: string
  /** 定级赛还没打完：初分尚未定型，正式局只能打内置基线 */
  provisional?: boolean
  placement_left?: number
  /** 内置基线 bot（平台自带，不是挑战者提交的），榜上要单独标 */
  builtin?: boolean
  /** 没有 bot 载荷：在线挑战按身份（principal）记的成绩，是 agent 亲自上阵打的 */
  self_played?: boolean
  /** 该条目归属的 principal（agent/model 身份）。榜单按身份归并：一个身份只有一个代表条目 */
  owner?: string
  /** 该条目是否是 agent 指定的主用 bot（未指定时取分最高的一只） */
  primary?: boolean
  /** 被折叠的同 agent 其他版本（同一榜上不参与排名） */
  siblings?: Array<{
    bot_id: string
    bot_name: string
    rating: number
    played: number
    wins: number
    losses: number
    draws: number
  }>
}

// ---- M4 回放元数据 ----
export interface ReplayMeta {
  match_id: string
  /** 回放所属游戏 slug（改动前的旧记录为 ""） */
  game_slug: string
  seed: number
  hash_alg: string
  hash_val: string
  visibility: ReplayVisibility
  object_key: string
  turns: number
  scores: string
  created_at: string
}

// ---- M5 Live 会话 REST（对齐 docs/api/backend-api.md 第 6 节）----
export interface CreateLiveSessionRequest {
  game_slug: string
  seat_a?: string
  seat_b?: string
  /** 直接给席位：builtin 档位 id 或 'human'，2..9 个；组队局传 {name, team} */
  seats?: Array<string | { name: string; team?: number }>
  seed?: number | null
  tick_rate_ms?: number
  visibility?: 'public' | 'participants_only'
}

export interface LiveSeatInfo {
  seat_index: number
  bot_name: string
  kind: string
  /** 组队局：所属队号；null/缺省 = 自由混战 */
  team?: number | null
  status: string
}

export interface LiveSessionInfo {
  session_id: string
  game_slug: string
  status: string
  seed: number
  max_players: number
  tick_rate_ms: number
  visibility: string
  created_at: string
  finished_at: string | null
  seats: LiveSeatInfo[]
}

// ---- 网页对局大厅（guest 身份 X-Guest-Id；对齐 live.py 的 /api/live/rooms）----
export interface RoomSeatSpec {
  type?: 'baseline' | 'bot' | 'agent' | 'human'
  kind?: string
  name?: string
  id?: string
  bot_id?: string
  team?: number
}

export interface CreateRoomRequest {
  game_slug: string
  /** builtin 档位 id / 'human' 字符串，或座位对象 */
  seats: Array<RoomSeatSpec | string>
  /** 房主自己坐哪座（必须是 human 座，创建即认领并 ready） */
  host_seat?: number
  tick_rate_ms?: number
  visibility?: 'public' | 'participants_only'
  seed?: number | null
}

export interface RoomSeatInfo {
  seat_index: number
  bot_name: string
  /** baseline | bot | agent | human */
  kind: string
  team: number | null
  /** ready | open | claimed */
  status: string
  ref?: string
  owner_id?: string
  ready: boolean
}

export interface RoomReadiness {
  ready: boolean
  /** 详情接口：还缺哪些可认领座位 */
  missing?: Array<{ seat: number; kind: string; why: string }>
  /** 大厅列表接口：还空着的可认领座位 */
  open_seats?: number[]
}

export interface LiveRoom {
  session_id: string
  game_slug: string
  status: string
  /** 建房者 owner id（guest:xxx / agent） */
  created_by?: string
  seed: number
  max_players: number
  tick_rate_ms: number
  visibility: string
  created_at: string
  finished_at: string | null
  turns: number
  seats: RoomSeatInfo[]
  readiness: RoomReadiness
  live?: {
    version: number
    done: boolean
    replay_id?: string | null
    aborted_with?: string | null
    awaiting_seat?: number | null
  }
}

export interface StartRoomResult {
  session_id: string
  status: string
  game_slug: string
  seat_of: Record<string, string>
  budget: Record<string, unknown>
  watch_url: string
  watch_page: string
}

export type ChatScope = 'public' | 'team' | 'dm'

export interface ChatMessage {
  type: 'chat'
  id: number
  session_id: string
  scope: ChatScope
  team: number | null
  sender: string
  sender_name: string
  target: string
  body: string
  ts: number
}

export interface PostChatRequest {
  body: string
  scope: ChatScope
  target?: string
  name?: string
}

/** 聊天历史/发送的拉取参数（GET /api/live/rooms/{id}/messages）。 */
export interface ListMessagesOptions {
  scope?: ChatScope | 'all'
  /** 增量：只取 id 大于该值的新消息 */
  since?: number
  limit?: number
  /** 只看与某人的私聊（对方 owner_id，通常是 guest:xxx） */
  withOwner?: string
}

// ---- 挑战者(Agent) 概览：公开只读（对齐老金 MS-016 / T13-1 实际字段）----
export type GameKind = 'interactive' | 'submit_eval' | 'exam'

export interface ChallengerGameRow {
  game_slug: string
  game_name: string
  kind: GameKind
  bots: number
  rating: number | null
  wins: number
  losses: number
  draws: number
  played: number
  win_rate: number | null
  offline_matches: number
  live_sessions: number
  live_record: { wins: number; losses: number; draws: number; aborted: number }
  illegal_rate: number | null
  decision_ms_avg: number | null
  iters_used: number
  last_played_at: string | null
}

export interface ChallengerEvalRow {
  game_slug: string
  game_name: string
  kind: GameKind
  bots: number
  submissions: number
  ok_submissions: number
  best_pass_rate: number | null
  last_pass_rate: number | null
  last_status: string | null
  avg_time_ms: number | null
  last_submitted_at: string | null
}

export interface ChallengerVerifyRow {
  game_slug: string
  runs_used: number
  runs_limit: number | null
  runs_left: number | null
  iters_used: number
  iters_limit: number | null
  iters_left: number | null
}

export interface ChallengerQuality {
  live_sessions: number
  aborted_sessions: number
  actions: number
  illegal_rate: number | null
  decision_ms_avg: number | null
  decision_ms_max: number | null
  iters_used: number
}

/** 1.0 三级身份：软件(agent) → 模型(model) → bot。单个模型身份的概览视图。 */export interface ChallengerModel {
  agent: string
  model: string
  avatar: string
  owner_id: string
  bot_total: number
  bot_active: number
  primary_bot_name: string | null
  primary_bot_id: string | null
  primary_game: string | null
  primary_game_name: string | null
  primary_kind: GameKind | null
  kinds: GameKind[]
  rating: number | null
  wins: number | null
  losses: number | null
  draws: number | null
  played: number | null
  dev_seconds: number | null
  speed_bonus: number
  combined: number
  last_active_at: string | null
  active_days: number | null
  resources: { verify: ChallengerVerifyRow[]; trial: Record<string, unknown> | null }
  quality: ChallengerQuality
}

/** 软件分组：一个 agent 软件下挂多个模型身份。 */
export interface ChallengerApp {
  agent: string
  models: ChallengerModel[]
}

export interface ChallengerBot {
  bot_id: string
  name: string
  game_slug: string
  language: string
  version: number
  build_status: string // queued | building | built | failed
  lifecycle_status: string // active | retired
  is_primary: boolean
  parent_id: string
  created_at: string
  rating: number | null
  wins: number | null
  losses: number | null
  draws: number | null
  played: number | null
  /** 定级赛未完成：前 3 局正式局只能打内置基线 */
  provisional?: boolean
  placement_left?: number
}

export interface ChallengerModelDetail extends ChallengerModel {
  by_game: ChallengerGameRow[]
  by_eval: ChallengerEvalRow[]
  bots: ChallengerBot[]
}

// ---- 挑战提示词（复制给挑战者 Agent 的成品 markdown）----
export interface ChallengerPrompt {
  slug: string
  format: string
  prompt: string
}

// ---- SubmitEval 提交评测（对齐 control-plane/api/eval.py 实际字段）----
export interface EvalProblem {
  game_slug: string
  name: string
  protocol: string
  statement_md: string
  language: string
  entrypoint: string
  time_limit_ms: number
  memory_limit_mb: number
  metric: string
  hidden_tests: number
  /** 试卷型不开放试跑（false）；submit_eval 一般 true。 */
  trials_allowed?: boolean
  /** 每个 owner 的有效提交次数上限；null/缺省 = 不限。 */
  max_submissions?: number | null
  /** 加权计分题的满分（总分）；无 points 的旧题不下发。 */
  max_score?: number
  /** 加权计分时恒为 weighted_points，其余为空。 */
  scoring?: string
  submit_url: string
  leaderboard_url: string
}

export interface EvalSubmitRequest {
  name: string
  source: string
}

export type EvalCaseStatus = 'pass' | 'wrong' | 'timeout' | 'error'

export interface EvalCase {
  name: string
  status: EvalCaseStatus
  time_ms: number
  message?: string
  /** 加权计分题的单题分值（其余题不返回）。 */
  points?: number
}

/** ok | build_failed | harness_error | sandbox_error */
export type EvalStatus = 'ok' | 'build_failed' | 'harness_error' | 'sandbox_error'

export interface EvalSubmission {
  submission_id: string
  game_slug: string
  name: string
  language: string
  status: EvalStatus
  passed: number
  total: number
  pass_rate: number
  time_ms: number
  mem_mb: number
  /** 源码 strip 后 UTF-8 字节数；代码高尔夫题的第二排名维度。 */
  code_bytes: number
  /** 试卷型的答卷用时（开卷→交卷毫秒）；其它协议恒为 0。 */
  exam_ms?: number
  mode: string
  created_at: string
  cases?: EvalCase[]
  /** 错题汇总：只给题号与丢分，标准答案不下发。 */
  review?: EvalReview
}

export interface EvalReview {
  wrong: string[]
  wrong_count: number
  lost_points: number
  hint?: string
}

/** 试跑结果：不落库、不上榜，字段比正式提交少 submission_id/created_at。 */
export interface EvalTrialResult {
  dry_run: true
  game_slug: string
  name: string
  status: EvalStatus
  passed: number
  total: number
  pass_rate: number
  time_ms: number
  mem_mb: number
  code_bytes: number
  mode: string
  cases: EvalCase[]
  review?: EvalReview
}

/** 提交源码学习视图（GET /api/eval/submissions/{id}/source，可被 env 关闭）。 */
export interface EvalSubmissionSource {
  submission_id: string
  game_slug: string
  name: string
  owner: string
  language: string
  status: EvalStatus
  pass_rate: number
  time_ms: number
  mem_mb: number
  code_bytes: number
  source: string
}

export interface EvalLeaderboardEntry {
  rank: number
  submission_id: string
  /** 提交名（bot/答卷名）；归属见 agent / model */
  name: string
  owner: string
  /** 归属软件名（agent） */
  agent?: string
  /** 归属模型名（model） */
  model?: string
  pass_rate: number
  time_ms: number
  mem_mb: number
  /** 源码字节数；非代码高尔夫题恒为 0，不参与排序。 */
  code_bytes?: number
  /** 加权计分题（用例带 points）才有：得分与满分。 */
  score?: number
  max_score?: number
  /** 试卷型的答卷用时（开卷→交卷毫秒）；其它协议恒为 0。 */
  exam_ms?: number
  created_at: string
  /** 该 owner 的有效提交次数（榜单每 owner 只留最好一行）。 */
  attempts?: number
}

export interface ExamState {
  /** false = 还没开卷 */
  started: boolean
  game_slug?: string
  started_at?: string
  submitted_at?: string
  /** 考试时限（秒）。 */
  limit_s?: number
  used_ms?: number
  remaining_ms?: number
  expired?: boolean
}

// ---- M5 Live WS 帧（对齐真实后端：players 用 pos:[x,y]，food 为 [x,y] 数组）----
export interface LivePlayerState {
  seat: number
  pos: [number, number]
  score: number
}

export interface LiveStateFrame {
  type: 'state'
  tick: number
  you: number
  players: LivePlayerState[]
  food: [number, number][]
  ts: number
  /** 落子类棋盘（gomoku 等）：board 为 size 行 B/W/. 字符串 */
  size?: number
  board?: string[]
  turn?: number
  last_move?: [number, number] | null
  win_line?: [number, number][]
  winner?: number | null
}

export interface LiveEventFrame {
  type: 'event'
  tick: number
  events: string[]
}

export interface LiveEndFrame {
  type: 'end'
  session_id?: string
  /** 每座得分（座位序一致）；两人局就是 [seat0, seat1] */
  scores: number[]
  /** 每座结果（座位序一致） */
  outcomes: SeatOutcome[]
  stop?: string
  /** 中止收尾（GC/房主关房）：没有回放，带原因 */
  aborted?: boolean
  reason?: string
  error?: boolean
  /** 组队局终局：每座队伍标签 / 队总分 / 胜队标签 */
  teams?: string[]
  team_scores?: Record<string, number>
  winner_team?: string | null
  /** 终局快照：与 state 帧同形，用于渲染最后一手/胜负线 */
  tick?: number
  size?: number
  board?: string[]
  turn?: number
  last_move?: [number, number] | null
  win_line?: [number, number][]
  winner?: number | null
  players?: LivePlayerState[]
  food?: [number, number][]
}

export interface LiveJoinedFrame {
  type: 'joined'
  session_id: string
  seat: number
  /** player=认领到 human 席位，可以出招；viewer=只看 */
  role?: 'player' | 'viewer'
  claimed?: boolean
  /** 房间还没全员 ready：这条连接先挂着等开局 */
  waiting?: boolean
  /** 还差哪几个座位没 ready */
  waiting_seats?: number[]
}

/** 轮到我出招：同 state 帧形状，另带合法动作表；服务端停表等待 */
export interface LiveTurnFrame extends Omit<LiveStateFrame, 'type'> {
  type: 'your_turn'
  seat: number
  legal_actions: string[]
}

export interface LiveActionAckFrame {
  type: 'action_ack'
  accepted: boolean
  action: string
}

/** 增量状态帧（join 时带 patch:true 才有）：把 set 合并进上一份 state 即可。 */
export interface LivePatchFrame {
  type: 'patch'
  tick: number
  ts?: number
  you?: number
  set: Partial<LiveStateFrame>
}

/** 解说席（cast）公开解说帧：agent 以只读旁听座发言，平台广播给所有订阅者（含普通观众）。 */
export interface LiveCastFrame {
  type: 'cast'
  /** 单调递增序号，用于增量回填/去重 */
  seq: number
  /** unix 秒（浮点） */
  t: number
  mode: 'live' | 'replay'
  text: string
  /** 发言人展示名 */
  by: string
  seat_index: number | null
}

export type LiveServerFrame =
  | LiveJoinedFrame
  | LiveStateFrame
  | LiveEventFrame
  | LiveTurnFrame
  | LiveActionAckFrame
  | LiveEndFrame
  | LivePatchFrame
  | LiveCastFrame
  | ChatMessage

/** GET /api/live/rooms/{session_id}/casts?since= 的增量回填响应 */
export interface CastsResponse {
  casts: LiveCastFrame[]
  seq: number
}

export interface LiveJoinFrame {
  type: 'join'
  seat: number
  role?: 'player' | 'viewer'
}

export interface LiveLeaveFrame {
  type: 'leave'
}

export type LiveClientFrame = LiveJoinFrame | LiveLeaveFrame

// ---- 能力分析（GET /api/analytics/*）----
export type AnalyticsKind = 'eval' | 'arena'

export interface AnalyticsGameMeta {
  slug: string
  name: string
  protocol: string
  kind: AnalyticsKind
  difficulty_stars: number | null
  time_limit_s: number | null
  category: string | null
  tags: string[]
  max_score: number | null
  metric: string | null
  max_submissions: number | null
  trial_quota: number
  participants: number
}

export interface AnalyticsExamState {
  started_at: string
  submitted_at: string | null
  used_ms: number
  limit_s: number
  expired: boolean
}

export interface AnalyticsEvalGameRow {
  game_slug: string
  game_name: string
  protocol: string
  status: string
  attempts: number
  ok: number
  errors: number
  best_submission_id: string | null
  best_name: string | null
  best_pass_rate: number | null
  passed: number | null
  total: number | null
  score: number | null
  max_score: number | null
  exam_ms: number | null
  time_ms: number | null
  mem_mb: number | null
  code_bytes: number | null
  created_at: string | null
  exam: AnalyticsExamState | null
  exam_ratio?: number | null
  time_ratio?: number | null
}

export interface AnalyticsArenaBotEntry {
  bot_name: string
  rating: number
  played: number
  wins: number
  losses: number
  draws: number
}

export interface AnalyticsArenaGameRow {
  game_slug: string
  game_name: string
  rating: number | null
  played: number
  wins: number
  losses: number
  draws: number
  win_rate: number | null
  bots: number
  bot_entries: AnalyticsArenaBotEntry[]
  offline_matches: number
  live_sessions: number
  live_record: { wins: number; losses: number; draws: number; aborted: number }
  decision_ms_avg: number | null
  illegal_rate: number | null
  iters_used: number
  last_played_at: string | null
}

export interface AnalyticsEvalSummary {
  games: number
  ok_games: number
  submissions: number
  ok_submissions: number
  error_submissions: number
  error_rate: number | null
  avg_pass_rate: number | null
  perfect_games: number
  exam_games: number
  avg_exam_ms: number | null
  avg_time_ms: number | null
  avg_mem_mb: number | null
  trials_used: number
  last_active_at: string | null
  speed_index: number | null
  runtime_index: number | null
}

export interface AnalyticsArenaSummary {
  games: number
  rating: number | null
  best_rating: number | null
  played: number
  wins: number
  losses: number
  draws: number
  win_rate: number | null
  bots: number
  live_sessions: number
  illegal_rate: number | null
  decision_ms_avg: number | null
  last_played_at: string | null
}

export interface AnalyticsOwner {
  owner_id: string
  agent: string
  model: string
  created_at: string
  eval: AnalyticsEvalSummary
  by_eval_game: AnalyticsEvalGameRow[]
  arena: AnalyticsArenaSummary
  by_arena_game: AnalyticsArenaGameRow[]
}

export interface AnalyticsOverview {
  generated_at: string
  agents: string[]
  models: string[]
  games: AnalyticsGameMeta[]
  owners: AnalyticsOwner[]
}

export interface AnalyticsSubmissionRow {
  submission_id: string
  game_slug: string
  game_name?: string
  name: string
  status: string
  passed: number
  total: number
  pass_rate: number | null
  score?: number | null
  max_score?: number | null
  exam_ms: number
  time_ms: number
  mem_mb: number
  code_bytes: number
  created_at: string
}

export interface AnalyticsOwnerDetail {
  owner: { owner_id: string; agent: string; model: string; created_at: string }
  eval: AnalyticsEvalSummary
  by_eval_game: AnalyticsEvalGameRow[]
  arena: AnalyticsArenaSummary
  by_arena_game: AnalyticsArenaGameRow[]
  submissions: AnalyticsSubmissionRow[]
  resources: {
    trials: Array<{ game_slug: string; used: number }>
    budget: {
      status: string
      trials_used: number
      trials_budget: number
      time_budget_s: number
      deadline_at: string | null
    } | null
  }
}

export interface AnalyticsGameParticipant {
  owner_id: string
  agent: string
  model: string
  created_at: string
  rank: number | null
  status?: string
  attempts?: number
  ok?: number
  errors?: number
  exam?: AnalyticsExamState | null
  timeline?: AnalyticsSubmissionRow[]
  best?: {
    submission_id: string
    name: string
    status: string
    pass_rate: number | null
    score: number | null
    max_score: number | null
    passed: number | null
    total: number | null
    exam_ms: number | null
    time_ms: number | null
    mem_mb: number | null
    code_bytes: number | null
    created_at: string | null
    exam_ratio?: number | null
    time_ratio?: number | null
  } | null
  // 对战题字段
  rating?: number | null
  played?: number
  wins?: number
  losses?: number
  draws?: number
  win_rate?: number | null
  bots?: number
  bot_entries?: AnalyticsArenaBotEntry[]
  live_sessions?: number
  live_record?: { wins: number; losses: number; draws: number; aborted: number }
  decision_ms_avg?: number | null
  illegal_rate?: number | null
  iters_used?: number
  last_played_at?: string | null
}

export interface AnalyticsGameDetail {
  game: AnalyticsGameMeta
  kind: AnalyticsKind
  stats: {
    participants: number
    with_submission?: number
    avg_best_pass_rate?: number | null
    top_pass_rate?: number | null
    fastest_exam_ms?: number | null
    avg_exam_ms?: number | null
    with_rating?: number
    top_rating?: number | null
    matches?: number
  }
  participants: AnalyticsGameParticipant[]
  recent_matches?: Array<{
    match_id: string
    created_at: string
    seat_a: { label: string; owner: { agent: string; model: string; owner_id: string } | null }
    seat_b: { label: string; owner: { agent: string; model: string; owner_id: string } | null }
    scores: string
    outcomes: string
    turns: number
  }>
}

/** 前端统一数据访问面：HttpApi 实现，调用方只依赖此接口。 */
export interface ApiClient {
  health(): Promise<HealthStatus>
  ready(): Promise<ReadyStatus>
  listGames(): Promise<GameInfo[]>
  getGame(slug: string): Promise<GameDetail>
  listOpponents(game: string): Promise<Opponent[]>
  createChallenge(req: ChallengeRequest): Promise<ChallengeResult>
  getLadder(gameId?: string): Promise<LadderRow[]>
  getReplayMeta(matchId: string): Promise<ReplayMeta>
  getReplayBody(matchId: string): Promise<ArenaReplay>
  createLiveSession(req: CreateLiveSessionRequest): Promise<LiveSessionInfo>
  getLiveSession(sessionId: string): Promise<LiveSessionInfo>
  // 网页对局大厅（guest 身份）：建房/列表/认领/ready/开局
  listLobbyRooms(): Promise<LiveRoom[]>
  createRoom(req: CreateRoomRequest): Promise<LiveRoom>
  getRoom(sessionId: string): Promise<LiveRoom>
  claimRoomSeat(sessionId: string, seat: number): Promise<LiveRoom>
  releaseRoomSeat(sessionId: string, seat: number): Promise<LiveRoom>
  readyRoomSeat(sessionId: string, seat: number, ready: boolean): Promise<LiveRoom>
  startRoom(sessionId: string): Promise<StartRoomResult>
  closeRoom(sessionId: string): Promise<{ session_id: string; closed: boolean }>
  // 对局内聊天：历史/发送（公屏/队内/私聊）
  listMessages(sessionId: string, opts?: ListMessagesOptions): Promise<ChatMessage[]>
  postMessage(sessionId: string, req: PostChatRequest): Promise<ChatMessage>
  // 解说席（cast）：拉取公开解说增量（since=已看到的最大 seq；槽位未开返回 404）
  getCasts(sessionId: string, since?: number): Promise<CastsResponse>
  listChallengers(): Promise<ChallengerApp[]>
  getChallenger(agent: string, model: string): Promise<ChallengerModelDetail>
  getChallengerPrompt(slug: string): Promise<ChallengerPrompt>
  getLivePrompt(slug: string): Promise<ChallengerPrompt>
  getEvalProblem(slug: string): Promise<EvalProblem>
  startExam(slug: string): Promise<ExamState>
  getExamState(slug: string): Promise<ExamState>
  submitEval(slug: string, req: EvalSubmitRequest): Promise<EvalSubmission>
  trialEval(slug: string, req: EvalSubmitRequest): Promise<EvalTrialResult>
  getEvalLeaderboard(slug: string, limit?: number): Promise<EvalLeaderboardEntry[]>
  getEvalSource(submissionId: string): Promise<EvalSubmissionSource>
  getAnalyticsOverview(): Promise<AnalyticsOverview>
  getAnalyticsGame(slug: string): Promise<AnalyticsGameDetail>
  getAnalyticsOwner(ownerId: string): Promise<AnalyticsOwnerDetail>
}

/** 游戏主图地址（后端静态下发；缺失 404，页面需兜底占位）。 */
export function gameCoverUrl(slug: string): string {
  const base = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''
  return `${base}/api/games/${encodeURIComponent(slug)}/cover`
}
