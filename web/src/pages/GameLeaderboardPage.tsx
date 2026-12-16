import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, ArrowUpRight, Gamepad2, Medal, TerminalSquare } from 'lucide-react'
import { getApi, gameCoverUrl } from '@/lib/api'
import type { EvalLeaderboardEntry, GameInfo, LadderRow } from '@/lib/api'
import { categoryLabel, fmtMinutes, friendlyBotName, gameKindLabel, isEvalProtocol } from '@/lib/labels'
import { cn } from '@/lib/utils'
import { rankTone } from './LeaderboardPage'

/** 二级页一次拉全量；后端上限 100，够看，再多也不会有耐心翻。 */
const FULL_LIMIT = 100

function BackLink() {
  return (
    <Link
      to="/leaderboard"
      className="inline-flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
    >
      <ArrowLeft className="size-3" />
      全部榜单
    </Link>
  )
}

function Cover({ slug, name, accent, big }: { slug: string; name: string; accent?: string; big?: boolean }) {
  const [broken, setBroken] = useState(false)
  const cls = big ? 'size-16 rounded-xl' : 'size-12 rounded-lg'
  if (broken) {
    return (
      <div
        className={cn('grid shrink-0 place-items-center font-bold text-white/85', cls)}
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
      className={cn('shrink-0 object-cover', cls)}
      style={{ background: '#0b1220' }}
    />
  )
}

function Podium({
  rows,
}: {
  rows: { bot: string; owner: string; primary: string; secondary: string; builtin?: boolean }[]
}) {
  if (rows.length === 0) return null
  const order = [1, 0, 2] // 视觉顺序：亚军 / 冠军 / 季军
  return (
    <div className="grid gap-3 sm:grid-cols-3">
      {order.map((idx, slot) => {
        const r = rows[idx]
        if (!r) return <div key={`empty-${slot}`} className="hidden sm:block" />
        const rank = idx + 1
        return (
          <div
            key={r.bot}
            className={cn(
              'flex flex-col rounded-2xl border bg-card/50 p-4',
              rank === 1
                ? 'border-amber-400/40 bg-gradient-to-b from-amber-400/10 to-transparent sm:-mt-3 sm:pb-6'
                : 'border-border/60',
            )}
          >
            <div className="flex items-center justify-between">
              <span className={cn('flex items-center gap-1.5 font-mono text-xs tabular-nums', rankTone(rank))}>
                NO.{rank}
                {r.builtin && (
                  <span
                    className="rounded border border-border/70 bg-muted/40 px-1 py-0.5 font-sans text-[9px] font-normal text-muted-foreground"
                    title="平台内置基线 bot，不是挑战者提交的"
                  >
                    内置
                  </span>
                )}
              </span>
              <Medal className={cn('size-4', rankTone(rank))} />
            </div>
            <p className={cn('mt-2 truncate font-semibold', rank === 1 ? 'text-lg' : 'text-base')} title={r.bot}>
              {r.bot}
            </p>
            {r.owner && <p className="mt-0.5 truncate text-[11px] text-muted-foreground">{r.owner}</p>}
            <p className="mt-1 font-mono text-2xl tabular-nums">{r.primary}</p>
            <p className="mt-1 text-[11px] text-muted-foreground">{r.secondary}</p>
          </div>
        )
      })}
    </div>
  )
}

function LadderTable({ rows }: { rows: LadderRow[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border/70">
      <table className="w-full min-w-[620px] text-sm">
        <thead className="bg-card/60 text-[11px] uppercase tracking-wide text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">名次</th>
            <th className="px-3 py-2 text-left font-medium">选手</th>
            <th className="px-3 py-2 text-right font-medium">积分</th>
            <th className="px-3 py-2 text-right font-medium">场次</th>
            <th className="px-3 py-2 text-right font-medium">胜</th>
            <th className="px-3 py-2 text-right font-medium">负</th>
            <th className="px-3 py-2 text-right font-medium">和</th>
            <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">胜率</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const rank = i + 1
            const winrate = r.played > 0 ? Math.round((r.wins / r.played) * 100) : 0
            return (
              <tr key={r.bot_id || `${r.bot_name}-${i}`} className="border-t border-border/50 hover:bg-accent/40">
                <td className={cn('px-3 py-2 font-mono tabular-nums', rankTone(rank))}>{rank}</td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-medium">{friendlyBotName(r.bot_name)}</span>
                    {r.builtin && (
                      <span
                        className="rounded border border-border/70 bg-muted/40 px-1.5 py-0.5 text-[10px] font-normal text-muted-foreground"
                        title="平台内置基线 bot，不是挑战者提交的"
                      >
                        内置
                      </span>
                    )}
                    {r.provisional && (
                      <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[10px] text-amber-400">
                        定级中{r.placement_left ? ` ${r.placement_left} 局` : ''}
                      </span>
                    )}
                    {r.self_played && (
                      <span
                        className="rounded border border-sky-500/40 bg-sky-500/10 px-1.5 py-0.5 text-[10px] font-normal text-sky-300"
                        title="在线挑战按身份记的成绩，没有 bot 载荷——是这个 agent 亲自坐上去打的"
                      >
                        亲自
                      </span>
                    )}
                    {!!r.siblings?.length && (
                      <span
                        className="cursor-help rounded border border-border/70 bg-muted/40 px-1.5 py-0.5 text-[10px] font-normal text-muted-foreground"
                        title={`同一 agent 另有 ${r.siblings.length} 只：\n${r.siblings
                          .map((s) => `${friendlyBotName(s.bot_name)} ${s.rating}（${s.played} 局）`)
                          .join('\n')}\n榜单每个 agent 只列一个代表`}
                      >
                        另有 {r.siblings.length} 版
                      </span>
                    )}
                  </div>
                  {[r.agent, r.model].filter(Boolean).join('/') && (
                    <div className="mt-0.5 text-[11px] text-muted-foreground/80">
                      {[r.agent, r.model].filter(Boolean).join('/')}
                    </div>
                  )}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums">{r.rating}</td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">{r.played}</td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-emerald-400">{r.wins}</td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-rose-400">{r.losses}</td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">{r.draws}</td>
                <td className="hidden px-3 py-2 text-right font-mono tabular-nums text-muted-foreground sm:table-cell">
                  {winrate}%
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function EvalTable({ rows }: { rows: EvalLeaderboardEntry[] }) {
  // 加权计分题（用例带 points）露分数；普通评测题仍露通过率。
  const weighted = rows.some((r) => r.max_score != null)
  // 试卷型：榜单第二维度是答卷用时，沙箱耗时才几毫秒，没参考价值。
  const exam = rows.some((r) => (r.exam_ms ?? 0) > 0)
  const golf = !exam && rows.some((r) => (r.code_bytes ?? 0) > 0)
  return (
    <div className="overflow-x-auto rounded-xl border border-border/70">
      <table className="w-full min-w-[620px] text-sm">
        <thead className="bg-card/60 text-[11px] uppercase tracking-wide text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">名次</th>
            <th className="px-3 py-2 text-left font-medium">提交</th>
            <th className="px-3 py-2 text-right font-medium">{weighted ? '得分' : '通过率'}</th>
            {golf && <th className="px-3 py-2 text-right font-medium">代码字节</th>}
            {exam ? (
              <th className="px-3 py-2 text-right font-medium">答卷用时</th>
            ) : (
              <th className="px-3 py-2 text-right font-medium">耗时</th>
            )}
            <th className="px-3 py-2 text-right font-medium">内存</th>
            <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">提交时间</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const rank = i + 1
            const pct = r.pass_rate * 100
            return (
              <tr key={r.submission_id} className="border-t border-border/50 hover:bg-accent/40">
                <td className={cn('px-3 py-2 font-mono tabular-nums', rankTone(rank))}>{rank}</td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-medium">{r.name || r.owner}</span>
                    {r.attempts && r.attempts > 1 && (
                      <span className="text-[10px] text-muted-foreground">提交 {r.attempts} 次</span>
                    )}
                  </div>
                  {[r.agent, r.model].filter(Boolean).join('/') && (
                    <div className="mt-0.5 text-[11px] text-muted-foreground/80">
                      {[r.agent, r.model].filter(Boolean).join('/')}
                    </div>
                  )}
                </td>
                <td className="px-3 py-2 text-right">
                  <span
                    className={cn(
                      'font-mono tabular-nums',
                      pct >= 100 ? 'text-emerald-400' : pct >= 60 ? 'text-foreground' : 'text-muted-foreground',
                    )}
                  >
                    {weighted ? `${r.score ?? 0} / ${r.max_score}` : `${pct.toFixed(1)}%`}
                  </span>
                  <span className="ml-2 hidden h-1 w-16 overflow-hidden rounded-full bg-border/60 align-middle sm:inline-block">
                    <span
                      className="block h-full rounded-full bg-primary"
                      style={{ width: `${Math.max(2, Math.min(100, pct))}%` }}
                    />
                  </span>
                </td>
                {golf && (
                  <td className="px-3 py-2 text-right font-mono tabular-nums text-indigo-300">
                    {r.code_bytes} B
                  </td>
                )}
                <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">
                  {exam ? fmtMinutes(r.exam_ms) : `${r.time_ms} ms`}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">{r.mem_mb} MB</td>
                <td className="hidden px-3 py-2 text-right font-mono text-[11px] tabular-nums text-muted-foreground sm:table-cell">
                  {r.created_at?.slice(0, 16).replace('T', ' ') ?? '—'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export function GameLeaderboardPage() {
  const { slug = '' } = useParams()
  const [game, setGame] = useState<GameInfo | null>(null)
  const [ladder, setLadder] = useState<LadderRow[]>([])
  const [evals, setEvals] = useState<EvalLeaderboardEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [notFound, setNotFound] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    const api = getApi()
    setLoading(true)
    setError(null)
    setNotFound(false)
    async function load() {
      try {
        const gs = await api.listGames()
        const g = gs.find((x) => x.slug === slug)
        if (!alive) return
        if (!g) {
          setNotFound(true)
          return
        }
        setGame(g)
        if (isEvalProtocol(g.protocol)) {
          setEvals(await api.getEvalLeaderboard(g.slug, FULL_LIMIT))
        } else {
          setLadder(await api.getLadder(g.slug))
        }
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
  }, [slug])

  const isEval = isEvalProtocol(game?.protocol)
  const total = isEval ? evals.length : ladder.length
  const ownerOf = (agent?: string, model?: string) => [agent, model].filter(Boolean).join('/')
  const podium = isEval
    ? evals.slice(0, 3).map((r) => ({
        bot: r.name || r.owner,
        owner: ownerOf(r.agent, r.model),
        primary: r.max_score != null ? `${r.score ?? 0} / ${r.max_score}` : `${(r.pass_rate * 100).toFixed(1)}%`,
        secondary: r.exam_ms ? `答卷 ${fmtMinutes(r.exam_ms)}` : `${r.time_ms} ms · ${r.mem_mb} MB`,
      }))
    : ladder.slice(0, 3).map((r) => ({
        bot: friendlyBotName(r.bot_name),
        owner: ownerOf(r.agent, r.model),
        primary: String(r.rating),
        secondary: `${r.played} 场 · ${r.wins}胜${r.losses}负`,
        builtin: r.builtin,
      }))

  if (loading) {
    return (
      <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
        <BackLink />
        <div className="h-40 animate-pulse rounded-2xl border border-border/60 bg-card/30" />
        <div className="h-64 animate-pulse rounded-2xl border border-border/60 bg-card/30" />
      </section>
    )
  }

  if (notFound) {
    return (
      <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
        <BackLink />
        <div className="rounded-xl border border-dashed border-border bg-card/40 p-12 text-center text-sm text-muted-foreground">
          没有这个游戏的榜单
        </div>
      </section>
    )
  }

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-6 p-6 sm:p-8">
      <BackLink />

      {error ? (
        <div className="rounded-xl border border-destructive/40 bg-card/40 p-10 text-center text-sm text-destructive">
          {error}
        </div>
      ) : (
        <>
          <header className="relative overflow-hidden rounded-2xl border border-border/70 bg-card/40 p-5">
            <div
              className="pointer-events-none absolute inset-0 opacity-25 blur-2xl"
              style={{ background: `radial-gradient(120% 120% at 15% 0%, ${game?.frontend?.colors?.primary ?? '#4f8ef7'} 0%, transparent 60%)` }}
            />
            <div className="relative flex items-center gap-4">
              {game && <Cover slug={game.slug} name={game.name} accent={game.frontend?.colors?.primary} big />}
              <div className="min-w-0 flex-1">
                <h1 className="truncate text-2xl font-semibold tracking-tight">{game?.name}</h1>
                <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                  {game?.frontend?.tagline ?? '—'}
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                  <span className="inline-flex items-center gap-1 rounded-full border border-border/60 px-2 py-0.5">
                    {isEval ? <TerminalSquare className="size-3" /> : <Gamepad2 className="size-3" />}
                    {gameKindLabel(game?.protocol)}
                  </span>
                  <span className="rounded-full border border-border/60 px-2 py-0.5">
                    {categoryLabel(game?.frontend?.category)}
                  </span>
                  <span className="font-mono tabular-nums">{total} 位在榜</span>
                </div>
              </div>
              <Link
                to={`/games/${encodeURIComponent(slug)}`}
                className="hidden shrink-0 items-center gap-1 rounded-md border border-border px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-foreground sm:inline-flex"
              >
                游戏详情
                <ArrowUpRight className="size-3" />
              </Link>
            </div>
          </header>

          {total === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-card/40 p-12 text-center text-sm text-muted-foreground">
              还没有人上榜。去挑一局，第一个名字就是你的。
            </div>
          ) : (
            <>
              <Podium rows={podium} />
              {isEval ? <EvalTable rows={evals} /> : <LadderTable rows={ladder} />}
            </>
          )}
        </>
      )}
    </section>
  )
}
