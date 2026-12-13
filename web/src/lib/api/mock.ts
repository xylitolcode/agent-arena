import type { SeatOutcome } from '@/types'
import type {
  ApiClient,
  ChallengeRating,
  ChallengeRequest,
  ChallengeResult,
  GameInfo,
  HealthStatus,
  LadderRow,
  Opponent,
  ReadyStatus,
  ReplayMeta,
} from './types'
import { MOCK_GAMES_DATA, MOCK_LADDER, MOCK_OPPONENTS, MOCK_REPLAY_META } from '@/mocks/data'

export class MockApi implements ApiClient {
  readonly mode = 'mock' as const

  async health(): Promise<HealthStatus> {
    return { status: 'ok' }
  }

  async ready(): Promise<ReadyStatus> {
    return { status: 'ok', checks: { postgres: 'ok', redis: 'ok' } }
  }

  async listGames(): Promise<GameInfo[]> {
    return MOCK_GAMES_DATA
  }

  async listOpponents(game: string): Promise<Opponent[]> {
    return MOCK_OPPONENTS[game] ?? []
  }

  async getLadder(gameId?: string): Promise<LadderRow[]> {
    const g = gameId ?? 'grid-forage'
    return MOCK_LADDER.filter((e) => e.game === g)
      .slice()
      .sort((a, b) => b.rating - a.rating)
      .map((e, i) => ({
        rank: i + 1,
        bot_name: e.botName ?? e.botVersionId,
        rating: e.rating,
        wins: e.wins,
        losses: e.losses,
        draws: e.draws,
        played: e.matchesPlayed,
      }))
  }

  async createChallenge(req: ChallengeRequest): Promise<ChallengeResult> {
    const wins = Math.random() > 0.5
    const scores: [number, number] = wins ? [14, 2] : [2, 14]
    const outcomes: [SeatOutcome, SeatOutcome] = wins ? ['win', 'loss'] : ['loss', 'win']
    const rating: ChallengeRating | null = req.affect_ladder
      ? {
          bot_a: { name: req.baseline, rating: 1608, wins: wins ? 1 : 0, losses: wins ? 0 : 1, draws: 0, played: 1 },
          bot_b: { name: req.opponent ?? 'tier0_random', rating: 1592, wins: wins ? 0 : 1, losses: wins ? 1 : 0, draws: 0, played: 1 },
        }
      : null
    return {
      match_id: `m_${Date.now()}`,
      seed: Math.floor(Math.random() * 1_000_000),
      affect_ladder: Boolean(req.affect_ladder),
      scores,
      outcomes,
      replay_key: `matches/m_${Date.now()}.json`,
      turns: 31,
      rating,
    }
  }

  async getReplayMeta(matchId: string): Promise<ReplayMeta> {
    const r = MOCK_REPLAY_META[matchId]
    if (!r) throw new Error('replay not found')
    return r
  }
}
