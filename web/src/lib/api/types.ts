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
export interface GameFrontendInfo {
  cover?: string
  tagline?: string
  colors?: Record<string, string>
  board?: string // 渲染类型：grid2d / linear / ...
  viewer?: string // 渲染契约版本，如 grid2d@1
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

export interface GameInfo {
  slug: string
  name: string
  ruleset_version: string
  min_players: number
  max_players: number
  status: string
  /** interactive（tick 对局）| submit_eval（提交评测） */
  protocol?: string
  difficulty_stars?: number
  time_limit_s?: number
  default_config?: Record<string, unknown>
  actions?: string[]
  kernel?: string
  judge?: string
  eval?: EvalDecl | null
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
}

// ---- M4 榜单 ----
export interface LadderRow {
  rank: number
  bot_name: string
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
}

// ---- M4 回放元数据 ----
export interface ReplayMeta {
  match_id: string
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
  /** 直接给席位：builtin 档位 id 或 'human'，2..9 个；给了就忽略 seat_a/seat_b */
  seats?: string[]
  seed?: number | null
  tick_rate_ms?: number
  visibility?: 'public' | 'participants_only'
}

export interface LiveSeatInfo {
  seat_index: number
  bot_name: string
  kind: string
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

// ---- 挑战者(Agent) 概览：公开只读（对齐老金 MS-016 / T13-1 实际字段）----
export type GameKind = 'interactive' | 'submit_eval'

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

export interface Challenger {
  handle: string
  owner_id: string
  created_at: string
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

export interface ChallengerDetail extends Challenger {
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
  mode: string
  created_at: string
  cases?: EvalCase[]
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
  mode: string
  cases: EvalCase[]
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
  source: string
}

export interface EvalLeaderboardEntry {
  rank: number
  submission_id: string
  name: string
  owner: string
  pass_rate: number
  time_ms: number
  mem_mb: number
  created_at: string
  /** 该 owner 的有效提交次数（榜单每 owner 只留最好一行）。 */
  attempts?: number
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
  scores: [number, number]
  outcomes: [SeatOutcome, SeatOutcome]
  stop: string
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

export type LiveServerFrame =
  | LiveJoinedFrame
  | LiveStateFrame
  | LiveEventFrame
  | LiveTurnFrame
  | LiveActionAckFrame
  | LiveEndFrame

export interface LiveJoinFrame {
  type: 'join'
  seat: number
  role?: 'player' | 'viewer'
}

export interface LiveLeaveFrame {
  type: 'leave'
}

export type LiveClientFrame = LiveJoinFrame | LiveLeaveFrame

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
  listChallengers(): Promise<Challenger[]>
  getChallenger(handle: string): Promise<ChallengerDetail>
  getChallengerPrompt(slug: string): Promise<ChallengerPrompt>
  getLivePrompt(slug: string): Promise<ChallengerPrompt>
  getEvalProblem(slug: string): Promise<EvalProblem>
  submitEval(slug: string, req: EvalSubmitRequest): Promise<EvalSubmission>
  trialEval(slug: string, req: EvalSubmitRequest): Promise<EvalTrialResult>
  getEvalLeaderboard(slug: string, limit?: number): Promise<EvalLeaderboardEntry[]>
  getEvalSource(submissionId: string): Promise<EvalSubmissionSource>
}

/** 游戏主图地址（后端静态下发；缺失 404，页面需兜底占位）。 */
export function gameCoverUrl(slug: string): string {
  const base = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''
  return `${base}/api/games/${encodeURIComponent(slug)}/cover`
}
