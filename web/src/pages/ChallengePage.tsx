import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getApi } from '@/lib/api'
import type { ChallengeRating, ChallengeResult, GameInfo, Opponent } from '@/lib/api'
import { friendlyBotName, isEvalProtocol, isExamProtocol, outcomeLabel } from '@/lib/labels'

export function ChallengePage() {
  const [searchParams] = useSearchParams()
  /** 从游戏详情页点「去挑战」会带 ?game=slug，优先用它，否则落到第一个可玩游戏。 */
  const presetGame = searchParams.get('game') ?? ''
  const [games, setGames] = useState<GameInfo[]>([])
  const [evalGames, setEvalGames] = useState<GameInfo[]>([])
  const [slug, setSlug] = useState('')
  const [opponents, setOpponents] = useState<Opponent[]>([])
  const [baseline, setBaseline] = useState('')
  const [opponent, setOpponent] = useState('')
  // 多人局（斗地主三人）：baseline 之外还要 min_players-1 个对手，第一个是 opponent
  const [extras, setExtras] = useState<string[]>([])
  const [affectLadder, setAffectLadder] = useState(false)
  const [loadingOpp, setLoadingOpp] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<ChallengeResult | null>(null)

  useEffect(() => {
    let alive = true
    getApi()
      .listGames()
      .then((gs) => {
        if (!alive) return
        const playable = gs.filter((g) => !isEvalProtocol(g.protocol))
        setGames(playable)
        setEvalGames(gs.filter((g) => isEvalProtocol(g.protocol)))
        setSlug(
          (prev) =>
            prev ||
            playable.find((g) => g.slug === presetGame)?.slug ||
            playable[0]?.slug ||
            '',
        )
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '游戏列表加载失败')
      })
    return () => {
      alive = false
    }
  }, [presetGame])

  useEffect(() => {
    if (!slug) {
      setOpponents([])
      return
    }
    let alive = true
    setLoadingOpp(true)
    setError(null)
    setResult(null)
    getApi()
      .listOpponents(slug)
      .then((ops) => {
        if (!alive) return
        setOpponents(ops)
        const def = ops.find((o) => o.is_default) ?? ops[0]
        setBaseline(def?.name ?? '')
        setOpponent(def?.name ?? '')
        setExtras([])
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '对手列表加载失败')
      })
      .finally(() => {
        if (alive) setLoadingOpp(false)
      })
    return () => {
      alive = false
    }
  }, [slug])

  const seatsNeeded = useMemo(() => {
    const g = games.find((x) => x.slug === slug)
    const n = g?.min_players ?? 2
    return Math.max(2, Math.min(n, g?.max_players ?? n))
  }, [games, slug])

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!baseline || !opponent) {
      setError('请选择我方档位与对手')
      return
    }
    if (seatsNeeded > 2 && extras.some((x) => !x)) {
      setError(`这桌需要 ${seatsNeeded} 人，请把其余座位选全`)
      return
    }
    setSubmitting(true)
    setError(null)
    setResult(null)
    try {
      const res = await getApi().createChallenge({
        baseline,
        opponent,
        affect_ladder: affectLadder,
        game_slug: slug,
        seats: seatsNeeded > 2 ? [opponent, ...extras] : undefined,
      })
      setResult(res)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : '发起挑战失败')
    } finally {
      setSubmitting(false)
    }
  }

  const gameName = games.find((g) => g.slug === slug)?.name ?? '—'
  const ratingPairs = Array.isArray(result?.rating) ? result.rating : null
  const ratingPair = Array.isArray(result?.rating) ? null : (result?.rating as ChallengeRating | undefined) ?? null
  const finalRatings = useMemo(() => {
    if (!ratingPairs) return []
    const map = new Map<string, number>()
    for (const p of ratingPairs) {
      map.set(p.bot_a.name, p.bot_a.rating)
      map.set(p.bot_b.name, p.bot_b.rating)
    }
    return [...map.entries()]
  }, [ratingPairs])

  return (
    <section className="mx-auto flex max-w-3xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">挑战</h1>
        <p className="text-sm text-muted-foreground">
          选择游戏与对手发起一局对局{gameName ? ` · ${gameName}` : ''}
        </p>
      </header>

      {evalGames.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-card/40 px-3 py-2 text-xs text-muted-foreground">
          <span>提交评测型题目不走对局：</span>
          {evalGames.map((g) => (
            <Link
              key={g.slug}
              to={`${isExamProtocol(g.protocol) ? '/exam' : '/eval'}?game=${encodeURIComponent(g.slug)}`}
              className="rounded border border-primary/40 bg-primary/10 px-1.5 py-0.5 text-primary hover:opacity-80"
            >
              {g.name} · {isExamProtocol(g.protocol) ? '去答卷' : '去评测'} →
            </Link>
          ))}
        </div>
      )}

      {games.length === 0 && !error ? (
        <div className="rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          暂无可挑战的游戏。
        </div>
      ) : (
      <form
        onSubmit={onSubmit}
        className="flex flex-col gap-4 rounded-lg border border-border bg-card/40 p-5"
      >
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-muted-foreground">游戏</span>
          <select
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
            className="rounded-md border border-border bg-background px-2 py-1.5 text-foreground"
          >
            {games.map((g) => (
              <option key={g.slug} value={g.slug}>
                {g.name}
              </option>
            ))}
          </select>
        </label>

        <div className="grid gap-4 sm:grid-cols-2">
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-muted-foreground">我方档位（1 号位）</span>
            <select
              value={baseline}
              onChange={(e) => setBaseline(e.target.value)}
              disabled={loadingOpp || opponents.length === 0}
              className="rounded-md border border-border bg-background px-2 py-1.5 text-foreground disabled:opacity-50"
            >
              {opponents.map((o) => (
                <option key={o.name} value={o.name}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-muted-foreground">对手（2 号位）</span>
            <select
              value={opponent}
              onChange={(e) => setOpponent(e.target.value)}
              disabled={loadingOpp || opponents.length === 0}
              className="rounded-md border border-border bg-background px-2 py-1.5 text-foreground disabled:opacity-50"
            >
              {opponents.map((o) => (
                <option key={o.name} value={o.name}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
          {Array.from({ length: Math.max(0, seatsNeeded - 2) }).map((_, i) => (
            <label key={i} className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">对手（{i + 3} 号位）</span>
              <select
                value={extras[i] ?? opponent}
                onChange={(e) => {
                  const next = [...extras]
                  while (next.length <= i) next.push(opponent)
                  next[i] = e.target.value
                  setExtras(next)
                }}
                disabled={loadingOpp || opponents.length === 0}
                className="rounded-md border border-border bg-background px-2 py-1.5 text-foreground disabled:opacity-50"
              >
                {opponents.map((o) => (
                  <option key={o.name} value={o.name}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>

        {seatsNeeded > 2 && (
          <p className="text-xs text-muted-foreground">
            这是一桌 {seatsNeeded} 人局，{seatsNeeded - 2} 个额外座位不选就跟你选的那个对手同档。
          </p>
        )}

        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input
            type="checkbox"
            checked={affectLadder}
            onChange={(e) => setAffectLadder(e.target.checked)}
            className="size-4 accent-[var(--primary)]"
          />
          计入排行榜
        </label>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            disabled={submitting || loadingOpp || opponents.length === 0}
            className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
          >
            {submitting ? '发起中…' : '发起挑战'}
          </button>
          {loadingOpp && <span className="text-xs text-muted-foreground">对手加载中…</span>}
        </div>
      </form>
      )}

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-4 text-sm text-destructive">
          {error}
        </div>
      )}

      {result && (
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-5">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium">对局结果</p>
            <span className="text-xs text-muted-foreground">对局编号 {result.match_id}</span>
          </div>
          <div className="grid grid-cols-2 gap-3 text-center sm:grid-cols-4">
            <Stat label="比分" value={result.scores.join(' : ')} />
            <Stat label="结果" value={result.outcomes.map(outcomeLabel).join(' / ')} />
            <Stat label="回合" value={String(result.turns)} />
            <Stat label="计入榜单" value={result.affect_ladder ? '是' : '否'} />
          </div>
          {ratingPair && (
            <div className="grid gap-2 text-xs text-muted-foreground sm:grid-cols-2">
              <div className="rounded-md border border-border/60 p-2">
                我方 {friendlyBotName(ratingPair.bot_a.name)} · 积分 {ratingPair.bot_a.rating}
              </div>
              <div className="rounded-md border border-border/60 p-2">
                对手 {friendlyBotName(ratingPair.bot_b.name)} · 积分 {ratingPair.bot_b.rating}
              </div>
            </div>
          )}
          {finalRatings.length > 0 && (
            <div className="grid gap-2 text-xs text-muted-foreground sm:grid-cols-3">
              {finalRatings.map(([name, rating]) => (
                <div key={name} className="rounded-md border border-border/60 p-2">
                  {friendlyBotName(name)} · 积分 {rating}
                </div>
              ))}
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs text-muted-foreground">回放已存档</p>
            <Link
              to={`/replay?match_id=${encodeURIComponent(result.match_id)}&game=${encodeURIComponent(slug)}`}
              className="rounded-md border border-border px-2 py-1 text-xs hover:bg-accent"
            >
              查看回放 →
            </Link>
          </div>
        </div>
      )}
    </section>
  )
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border/60 p-2">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-sm font-medium">{value}</div>
    </div>
  )
}
