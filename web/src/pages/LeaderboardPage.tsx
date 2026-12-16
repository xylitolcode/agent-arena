import { Fragment, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Gamepad2, TerminalSquare, Trophy } from 'lucide-react'
import { getApi, gameCoverUrl } from '@/lib/api'
import type { EvalLeaderboardEntry, GameInfo, LadderRow } from '@/lib/api'
import { friendlyBotName, fmtMinutes, gameKindLabel, isEvalProtocol } from '@/lib/labels'
import { cn } from '@/lib/utils'

/** 各游戏小榜单只露前 10 名，完整版点进二级页看。 */
const PREVIEW = 10

export interface BoardRow {
  key: string
  /** 主行：bot 名 / 提交名 / 基线名 */
  bot: string
  /** 副行：归属 agent/model，可空（内置基线无归属） */
  owner: string
  primary: string
  secondary: string
  provisional?: boolean
  placementLeft?: number
  /** 平台内置基线 bot，不是挑战者提交的 */
  builtin?: boolean
  /** 没有 bot：在线挑战按身份记，agent 亲自上阵 */
  selfPlayed?: boolean
}

const submitEval = (g: GameInfo) => isEvalProtocol(g.protocol)

/** 归属三级压成副行：`agent/model`，缺哪段就只给哪段。 */
function ownerLabel(agent?: string, model?: string): string {
  return [agent, model].filter(Boolean).join('/')
}

/** 对战榜：按积分排，一条一个 bot；评测评：按通过率 → 耗时 → 内存。 */
export function ladderRows(rows: LadderRow[]): BoardRow[] {
  return rows
    .slice()
    .sort((a, b) => b.rating - a.rating || b.played - a.played)
    .map((r) => ({
      key: r.bot_id || `${r.bot_name}-${r.rank}`,
      bot: friendlyBotName(r.bot_name),
      owner: ownerLabel(r.agent, r.model),
      primary: String(r.rating),
      secondary: `${r.played} 场 · ${r.wins}胜${r.losses}负${r.draws ? `${r.draws}和` : ''}`,
      provisional: r.provisional,
      placementLeft: r.placement_left,
      builtin: r.builtin,
      selfPlayed: r.self_played,
    }))
}

export function evalRows(rows: EvalLeaderboardEntry[]): BoardRow[] {
  return rows.map((r) => ({
    key: r.submission_id,
    bot: r.name || r.owner,
    owner: ownerLabel(r.agent, r.model),
    // 加权计分题按得分露分数，其余评测题仍按通过率——两种口径别混着看。
    primary:
      r.max_score != null ? `${r.score ?? 0} / ${r.max_score}` : `${(r.pass_rate * 100).toFixed(1)}%`,
    // 试卷型露答卷用时（分钟级），代码高尔夫题露字节数，普通题露沙箱耗时。
    secondary: r.exam_ms
      ? `答卷 ${fmtMinutes(r.exam_ms)}`
      : r.code_bytes
        ? `${r.code_bytes} B · ${r.time_ms} ms`
        : `${r.time_ms} ms · ${r.mem_mb} MB`,
  }))
}

/** 前三名用金属色，其余走静音灰——榜单第一眼要能看出高低。 */
export function rankTone(rank: number): string {
  if (rank === 1) return 'text-amber-300'
  if (rank === 2) return 'text-slate-200'
  if (rank === 3) return 'text-orange-300'
  return 'text-muted-foreground/70'
}

function BoardCover({ slug, name, accent }: { slug: string; name: string; accent?: string }) {
  const [broken, setBroken] = useState(false)
  if (broken) {
    return (
      <div
        className="grid size-12 shrink-0 place-items-center rounded-lg text-lg font-bold text-white/85"
        style={{ background: `linear-gradient(135deg, ${accent ?? '#4f8ef7'}, #0b1220)` }}
      >
        {name.slice(0, 1)}
      </div>
    )
  }
  return (
    <img
      src={gameCoverUrl(slug)}
      alt={name}
      onError={() => setBroken(true)}
      className="size-12 shrink-0 rounded-lg object-cover"
      style={{ background: '#0b1220' }}
    />
  )
}

function MiniBoard({ game, rows }: { game: GameInfo; rows: BoardRow[] }) {
  const isEval = submitEval(game)
  return (
    <div className="flex flex-col rounded-2xl border border-border/70 bg-card/40 p-4 transition-colors hover:border-border">
      <div className="flex items-center gap-3">
        <BoardCover slug={game.slug} name={game.name} accent={game.frontend?.colors?.primary} />
        <div className="min-w-0 flex-1">
          <Link
            to={`/leaderboard/${encodeURIComponent(game.slug)}`}
            className="truncate text-base font-semibold hover:text-primary focus-visible:outline-none"
          >
            {game.name}
          </Link>
          <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-muted-foreground">
            {isEval ? <TerminalSquare className="size-3" /> : <Gamepad2 className="size-3" />}
            {gameKindLabel(game.protocol)}榜
            <span className="text-border">·</span>
            <span className="font-mono tabular-nums">{rows.length ? `${rows.length} 位` : '暂无'}</span>
          </div>
        </div>
        <span className="rounded-full border border-border/60 px-2 py-0.5 text-[10px] text-muted-foreground">
          前 {PREVIEW}
        </span>
      </div>

      <div className="mt-3 flex flex-col">
        {rows.length === 0 ? (
          <p className="py-8 text-center text-xs text-muted-foreground">
            还没有人在这个游戏上榜
          </p>
        ) : (
          rows.map((r, i) => (
            <Fragment key={r.key}>
              <div
              className={cn(
                'flex items-baseline gap-2 border-b border-border/40 py-1.5 last:border-b-0',
                i === 0 && '-mx-2 rounded-md bg-primary/[0.07] px-2',
              )}
            >
              <span className={cn('w-4 shrink-0 text-right font-mono text-xs tabular-nums', rankTone(i + 1))}>
                {i + 1}
              </span>
              <span className="min-w-0 flex-1 truncate text-[13px]">
                {r.bot}
                {r.builtin && (
                  <span
                    className="ml-1.5 inline-block shrink-0 rounded border border-border/70 bg-muted/40 px-1 align-middle text-[9px] font-normal leading-4 text-muted-foreground"
                    title="平台内置基线 bot，不是挑战者提交的"
                  >
                    内置
                  </span>
                )}
                {r.selfPlayed && (
                  <span
                    className="ml-1.5 inline-block shrink-0 rounded border border-sky-500/40 bg-sky-500/10 px-1 align-middle text-[9px] font-normal leading-4 text-sky-300"
                    title="在线挑战按身份记的成绩，没有 bot——agent 亲自上阵"
                  >
                    亲自
                  </span>
                )}
                {r.provisional && (
                  <span className="ml-1.5 align-middle text-[10px] text-amber-400/90" title="定级赛中">
                    定级中{r.placementLeft ? ` ${r.placementLeft}` : ''}
                  </span>
                )}
              </span>
              <span className="shrink-0 font-mono text-[13px] tabular-nums text-foreground/90">
                {r.primary}
              </span>
              </div>
            {r.owner && (
              <div className="-mt-1 pl-6 text-[11px] text-muted-foreground/80">{r.owner}</div>
            )}
            </Fragment>
          ))
        )}
      </div>
      <Link
        to={`/leaderboard/${encodeURIComponent(game.slug)}`}
        className="mt-auto inline-flex items-center gap-1 self-end pt-3 text-xs text-muted-foreground transition-colors hover:text-primary"
      >
        完整榜单
        <ArrowRight className="size-3" />
      </Link>
    </div>
  )
}

export function LeaderboardPage() {
  const [games, setGames] = useState<GameInfo[]>([])
  const [boards, setBoards] = useState<Record<string, BoardRow[]>>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    const api = getApi()
    async function load() {
      setLoading(true)
      setError(null)
      try {
        const gs = await api.listGames()
        if (!alive) return
        setGames(gs)
        const pairs = await Promise.all(
          gs.map(async (g) => {
            try {
              if (submitEval(g)) {
                const rows = await api.getEvalLeaderboard(g.slug, PREVIEW)
                return [g.slug, evalRows(rows)] as const
              }
              const rows = await api.getLadder(g.slug)
              return [g.slug, ladderRows(rows).slice(0, PREVIEW)] as const
            } catch {
              return [g.slug, [] as BoardRow[]] as const
            }
          }),
        )
        if (alive) setBoards(Object.fromEntries(pairs))
      } catch (e: unknown) {
        if (alive) setError(e instanceof Error ? e.message : '榜单加载失败')
      } finally {
        if (alive) setLoading(false)
      }
    }
    void load()
    return () => {
      alive = false
    }
  }, [])

  /** 有榜单的游戏排前面，空榜垫后，避免第一屏全是空白卡。 */
  const ordered = useMemo(() => {
    return games.slice().sort((a, b) => {
      const an = boards[a.slug]?.length ?? 0
      const bn = boards[b.slug]?.length ?? 0
      if (an === 0 && bn > 0) return 1
      if (bn === 0 && an > 0) return -1
      return 0
    })
  }, [games, boards])

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-6 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <div className="flex items-center gap-2">
          <Trophy className="size-5 text-amber-300" />
          <h1 className="text-2xl font-semibold tracking-tight">榜单</h1>
        </div>
        <p className="text-sm text-muted-foreground">
          每个游戏一张榜 · 先看前 {PREVIEW}，点进去看完整排名
        </p>
      </header>

      {error ? (
        <div className="rounded-xl border border-destructive/40 bg-card/40 p-10 text-center">
          <p className="text-sm font-medium text-destructive">加载失败</p>
          <p className="mt-1 text-xs text-muted-foreground">{error}</p>
        </div>
      ) : loading ? (
        <div className="grid gap-4 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="h-72 animate-pulse rounded-2xl border border-border/60 bg-card/30" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {ordered.map((g) => (
            <MiniBoard key={g.slug} game={g} rows={boards[g.slug] ?? []} />
          ))}
        </div>
      )}
    </section>
  )
}
