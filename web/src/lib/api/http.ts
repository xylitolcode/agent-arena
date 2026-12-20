import type {
  AnalyticsGameDetail,
  AnalyticsOverview,
  AnalyticsOwnerDetail,
  ApiClient,
  ChatMessage,
  ChallengerApp,
  ChallengerModelDetail,
  ChallengerPrompt,
  ChallengeRequest,
  ChallengeResult,
  CastsResponse,
  CreateLiveSessionRequest,
  CreateRoomRequest,
  EvalLeaderboardEntry,
  EvalProblem,
  EvalSubmission,
  EvalSubmissionSource,
  EvalSubmitRequest,
  EvalTrialResult,
  ExamState,
  GameDetail,
  GameInfo,
  HealthStatus,
  LadderRow,
  ListMessagesOptions,
  LiveRoom,
  LiveSessionInfo,
  Opponent,
  PostChatRequest,
  ReadyStatus,
  ReplayMeta,
  StartRoomResult,
} from './types'
import type { ArenaReplay } from '@/types'
import { getGuestId } from '@/lib/guest'

// 默认走同源（dev 用 Vite proxy 或直接配 VITE_API_BASE=http://127.0.0.1:8000）
const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? ''

/** 后端错误统一转成中文可读文案，避免把英文堆栈/字段直接抛到界面。 */
function friendlyError(status: number, detail: string): string {
  const known: Record<number, string> = {
    400: '请求参数有误',
    401: '请先完成身份验证',
    403: '没有访问权限',
    404: '未找到对应内容',
    409: '操作冲突，请刷新后重试',
    422: '提交的数据格式不正确',
    429: '操作太频繁，请稍后再试',
    500: '服务暂时不可用，请稍后重试',
    502: '服务暂时不可用，请稍后重试',
    503: '服务暂时不可用，请稍后重试',
  }
  const base = known[status] ?? '请求失败，请稍后重试'
  // 后端 detail 若已是中文（如「未知游戏」）则优先展示
  const zh = /[\u4e00-\u9fa5]/.test(detail) ? detail.trim() : ''
  return zh ? `${base}：${zh}` : base
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      // 网页大厅用 guest 身份；非大厅接口多余带个 header 也无影响
      'X-Guest-Id': getGuestId(),
      ...(init?.headers ?? {}),
    },
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    let detail = text
    try {
      const parsed = JSON.parse(text) as { detail?: unknown }
      if (typeof parsed.detail === 'string') detail = parsed.detail
    } catch {
      /* 非 JSON 响应，原样按文本处理 */
    }
    throw new Error(friendlyError(res.status, detail))
  }
  return (await res.json()) as T
}

export class HttpApi implements ApiClient {
  health(): Promise<HealthStatus> {
    return request<HealthStatus>('/health')
  }

  ready(): Promise<ReadyStatus> {
    return request<ReadyStatus>('/ready')
  }

  async listGames(): Promise<GameInfo[]> {
    const res = await request<{ games: GameInfo[] }>('/api/games')
    return res.games
  }

  getGame(slug: string): Promise<GameDetail> {
    return request<GameDetail>(`/api/games/${encodeURIComponent(slug)}`)
  }

  async listOpponents(game: string): Promise<Opponent[]> {
    const res = await request<{ opponents: Opponent[] }>(
      `/api/opponents?game=${encodeURIComponent(game)}`,
    )
    return res.opponents
  }

  createChallenge(req: ChallengeRequest): Promise<ChallengeResult> {
    return request<ChallengeResult>('/api/challenge', {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  async getLadder(gameSlug?: string): Promise<LadderRow[]> {
    // 后端参数是 game_slug（per-game ELO）；不带就是全站合并视图
    const q = gameSlug ? `?game_slug=${encodeURIComponent(gameSlug)}` : ''
    const res = await request<{ entries: LadderRow[] }>(`/api/ladder${q}`)
    return res.entries
  }

  getReplayMeta(matchId: string): Promise<ReplayMeta> {
    return request<ReplayMeta>(`/api/replays/${matchId}`)
  }

  getReplayBody(matchId: string): Promise<ArenaReplay> {
    return request<ArenaReplay>(`/api/replays/${matchId}/content`)
  }

  createLiveSession(req: CreateLiveSessionRequest): Promise<LiveSessionInfo> {
    return request<LiveSessionInfo>('/api/live/sessions', {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  getLiveSession(sessionId: string): Promise<LiveSessionInfo> {
    return request<LiveSessionInfo>(`/api/live/sessions/${sessionId}`)
  }

  async listLobbyRooms(): Promise<LiveRoom[]> {
    const res = await request<{ count: number; rooms: LiveRoom[] }>('/api/live/rooms?scope=lobby')
    return res.rooms
  }

  createRoom(req: CreateRoomRequest): Promise<LiveRoom> {
    return request<LiveRoom>('/api/live/rooms', {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  getRoom(sessionId: string): Promise<LiveRoom> {
    return request<LiveRoom>(`/api/live/rooms/${encodeURIComponent(sessionId)}`)
  }

  claimRoomSeat(sessionId: string, seat: number): Promise<LiveRoom> {
    return request<LiveRoom>(`/api/live/rooms/${encodeURIComponent(sessionId)}/seats/${seat}/claim`, {
      method: 'POST',
      body: JSON.stringify({}),
    })
  }

  releaseRoomSeat(sessionId: string, seat: number): Promise<LiveRoom> {
    return request<LiveRoom>(`/api/live/rooms/${encodeURIComponent(sessionId)}/seats/${seat}`, {
      method: 'DELETE',
    })
  }

  readyRoomSeat(sessionId: string, seat: number, ready: boolean): Promise<LiveRoom> {
    return request<LiveRoom>(`/api/live/rooms/${encodeURIComponent(sessionId)}/seats/${seat}/ready`, {
      method: 'POST',
      body: JSON.stringify({ ready }),
    })
  }

  startRoom(sessionId: string): Promise<StartRoomResult> {
    return request<StartRoomResult>(`/api/live/rooms/${encodeURIComponent(sessionId)}/start`, {
      method: 'POST',
      body: JSON.stringify({}),
    })
  }

  closeRoom(sessionId: string): Promise<{ session_id: string; closed: boolean }> {
    return request<{ session_id: string; closed: boolean }>(
      `/api/live/rooms/${encodeURIComponent(sessionId)}`,
      { method: 'DELETE' },
    )
  }

  async listMessages(sessionId: string, opts: ListMessagesOptions = {}): Promise<ChatMessage[]> {
    const q = new URLSearchParams()
    q.set('scope', opts.scope ?? 'all')
    if (opts.since) q.set('since', String(opts.since))
    q.set('limit', String(opts.limit ?? 100))
    if (opts.withOwner) q.set('with_owner', opts.withOwner)
    const res = await request<{ count: number; messages: ChatMessage[] }>(
      `/api/live/rooms/${encodeURIComponent(sessionId)}/messages?${q.toString()}`,
    )
    return res.messages
  }

  postMessage(sessionId: string, req: PostChatRequest): Promise<ChatMessage> {
    return request<ChatMessage>(`/api/live/rooms/${encodeURIComponent(sessionId)}/messages`, {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  getCasts(sessionId: string, since = 0): Promise<CastsResponse> {
    return request<CastsResponse>(
      `/api/live/rooms/${encodeURIComponent(sessionId)}/casts?since=${since}`,
    )
  }

  async listChallengers(): Promise<ChallengerApp[]> {
    // 兼容 {items:[]} / {challengers:[]} / 裸数组
    const res = await request<ChallengerApp[] | { items?: ChallengerApp[]; challengers?: ChallengerApp[] }>(
      '/api/challengers',
    )
    if (Array.isArray(res)) return res
    return res.items ?? res.challengers ?? []
  }

  getChallenger(agent: string, model: string): Promise<ChallengerModelDetail> {
    return request<ChallengerModelDetail>(
      `/api/challengers/${encodeURIComponent(agent)}/${encodeURIComponent(model)}`,
    )
  }

  getChallengerPrompt(slug: string): Promise<ChallengerPrompt> {
    return request<ChallengerPrompt>(`/api/agent/games/${encodeURIComponent(slug)}/challenger-prompt`)
  }

  /** 在线对战接入提示词；只有 agent_live=true 的游戏有，其余 404。 */
  getLivePrompt(slug: string): Promise<ChallengerPrompt> {
    return request<ChallengerPrompt>(`/api/agent/games/${encodeURIComponent(slug)}/live-prompt`)
  }

  getEvalProblem(slug: string): Promise<EvalProblem> {
    return request<EvalProblem>(`/api/eval/games/${encodeURIComponent(slug)}/problem`)
  }

  /** 试卷型开卷：落开始时刻并回倒计时；答卷用时从这里起算。 */
  startExam(slug: string): Promise<ExamState> {
    return request<ExamState>(`/api/eval/games/${encodeURIComponent(slug)}/exam/start`, {
      method: 'POST',
      body: '{}',
    })
  }

  /** 查这次考试的状态（没开卷 started=false）。 */
  getExamState(slug: string): Promise<ExamState> {
    return request<ExamState>(`/api/eval/games/${encodeURIComponent(slug)}/exam/state`)
  }

  submitEval(slug: string, req: EvalSubmitRequest): Promise<EvalSubmission> {
    return request<EvalSubmission>(`/api/eval/games/${encodeURIComponent(slug)}/submissions`, {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  trialEval(slug: string, req: EvalSubmitRequest): Promise<EvalTrialResult> {
    return request<EvalTrialResult>(`/api/eval/games/${encodeURIComponent(slug)}/trials`, {
      method: 'POST',
      body: JSON.stringify(req),
    })
  }

  async getEvalLeaderboard(slug: string, limit = 100): Promise<EvalLeaderboardEntry[]> {
    const res = await request<{ entries: EvalLeaderboardEntry[] }>(
      `/api/eval/games/${encodeURIComponent(slug)}/leaderboard?limit=${limit}`,
    )
    return res.entries
  }

  getEvalSource(submissionId: string): Promise<EvalSubmissionSource> {
    return request<EvalSubmissionSource>(
      `/api/eval/submissions/${encodeURIComponent(submissionId)}/source`,
    )
  }

  getAnalyticsOverview(): Promise<AnalyticsOverview> {
    return request<AnalyticsOverview>('/api/analytics/overview')
  }

  getAnalyticsGame(slug: string): Promise<AnalyticsGameDetail> {
    return request<AnalyticsGameDetail>(`/api/analytics/games/${encodeURIComponent(slug)}`)
  }

  getAnalyticsOwner(ownerId: string): Promise<AnalyticsOwnerDetail> {
    return request<AnalyticsOwnerDetail>(`/api/analytics/owners/${encodeURIComponent(ownerId)}`)
  }
}
