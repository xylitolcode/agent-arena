import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApi, gameCoverUrl } from '@/lib/api'
import type { GameInfo, Opponent } from '@/lib/api'
import { DIFFICULTY_LABEL } from '@/lib/labels'

const DIFF_STYLE: Record<string, string> = {
  easy: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-400',
  medium: 'border-sky-500/40 bg-sky-500/10 text-sky-400',
  hard: 'border-rose-500/40 bg-rose-500/10 text-rose-400',
}

function Stars({ n }: { n: number }) {
  const v = Math.max(0, Math.min(5, Math.round(n)))
  return (
    <span className="font-mono text-amber-400" title={`难度 ${v}/5`}>
      {'★'.repeat(v)}
      <span className="text-muted-foreground/40">{'☆'.repeat(5 - v)}</span>
    </span>
  )
}

function Cover({ slug, name, accent }: { slug: string; name: string; accent?: string }) {
  const [broken, setBroken] = useState(false)
  if (broken) {
    return (
      <div
        className="grid aspect-[16/9] w-full place-items-center rounded-md text-3xl font-bold text-white/80"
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
      className="aspect-[16/9] w-full rounded-md object-cover"
      style={{ background: '#0b1220' }}
    />
  )
}

function CopyPrompt({ slug }: { slug: string }) {
  const [state, setState] = useState<'idle' | 'loading' | 'ready' | 'unavailable' | 'error'>('idle')
  const [prompt, setPrompt] = useState('')
  const [copied, setCopied] = useState(false)

  async function ensure(): Promise<string | null> {
    if (state === 'ready') return prompt
    setState('loading')
    try {
      const res = await getApi().getChallengerPrompt(slug)
      setPrompt(res.prompt)
      setState('ready')
      return res.prompt
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : String(e)
      setState(msg.includes('404') ? 'unavailable' : 'error')
      return null
    }
  }

  async function onCopy() {
    const text = await ensure()
    if (!text) return
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      setState('error')
    }
  }

  const disabled = state === 'loading' || state === 'unavailable'
  const label =
    state === 'loading'
      ? '获取中…'
      : state === 'unavailable'
        ? '提示词接口未就绪'
        : copied
          ? '已复制 ✓'
          : '复制挑战提示词'

  return (
    <div className="flex flex-col items-start gap-1">
      <button
        type="button"
        onClick={onCopy}
        disabled={disabled}
        className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-40"
      >
        {label}
      </button>
      {state === 'unavailable' && (
        <span className="text-xs text-muted-foreground">提示词暂不可用，稍后再试</span>
      )}
      {state === 'error' && <span className="text-xs text-destructive">复制失败，请重试</span>}
    </div>
  )
}

export function GamesPage() {
  const [games, setGames] = useState<GameInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)

  const [opponents, setOpponents] = useState<Opponent[]>([])
  const [oppLoading, setOppLoading] = useState(false)
  const [oppError, setOppError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .listGames()
      .then((list) => {
        if (!alive) return
        setGames(list)
        setSelected((prev) => prev ?? list[0]?.slug ?? null)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '游戏列表加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [reloadKey])

  useEffect(() => {
    if (!selected) {
      setOpponents([])
      return
    }
    let alive = true
    setOppLoading(true)
    setOppError(null)
    getApi()
      .listOpponents(selected)
      .then((list) => {
        if (alive) setOpponents(list)
      })
      .catch((e: unknown) => {
        if (alive) setOppError(e instanceof Error ? e.message : '对手加载失败')
      })
      .finally(() => {
        if (alive) setOppLoading(false)
      })
    return () => {
      alive = false
    }
  }, [selected])

  const current = games.find((g) => g.slug === selected) ?? null
  const defaultOpponent = opponents.find((o) => o.is_default) ?? opponents[0] ?? null

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-6 p-6 sm:p-8">
      <header className="flex flex-col gap-1.5">
        <h1 className="text-2xl font-semibold tracking-tight">游戏库</h1>
        <p className="text-sm text-muted-foreground">挑选一个游戏，看看规则与可挑战的对手。</p>
      </header>

      {error ? (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-destructive/40 bg-card/40 p-10 text-center">
          <p className="text-sm font-medium text-destructive">加载失败</p>
          <p className="text-xs text-muted-foreground">{error}</p>
          <button
            type="button"
            onClick={() => setReloadKey((k) => k + 1)}
            className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
          >
            重试
          </button>
        </div>
      ) : loading ? (
        <div className="rounded-lg border border-border bg-card/40 p-8 text-center text-sm text-muted-foreground">
          加载中…
        </div>
      ) : games.length === 0 ? (
        <div className="rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          暂无游戏，敬请期待。
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {games.map((g) => {
              const accent = g.frontend?.colors?.primary
              const active = g.slug === selected
              return (
                <button
                  key={g.slug}
                  type="button"
                  onClick={() => setSelected(g.slug)}
                  className={[
                    'group flex flex-col overflow-hidden rounded-xl border text-left transition-all',
                    active
                      ? 'border-primary/70 bg-primary/10 shadow-[0_0_0_1px_var(--color-primary)]/20'
                      : 'border-border bg-card/40 hover:-translate-y-0.5 hover:border-border/80 hover:bg-accent',
                  ].join(' ')}
                >
                  <div className="p-2 pb-0">
                    <Cover slug={g.slug} name={g.name} accent={accent} />
                  </div>
                  <div className="flex flex-col gap-1.5 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-base font-semibold">{g.name}</span>
                      <Stars n={g.difficulty_stars ?? 0} />
                    </div>
                    <p className="line-clamp-2 min-h-[2.5rem] text-xs text-muted-foreground">
                      {g.frontend?.tagline ?? '—'}
                    </p>
                    <div className="flex items-center gap-3 pt-1 text-xs text-muted-foreground">
                      <span>{g.min_players === g.max_players ? `${g.min_players} 人对战` : `${g.min_players}–${g.max_players} 人`}</span>
                      <span className="text-border">·</span>
                      <span>限时 {g.time_limit_s ?? '—'} 秒</span>
                    </div>
                  </div>
                </button>
              )
            })}
          </div>

          {current && (
            <div className="overflow-hidden rounded-xl border border-border bg-card/40">
              <div className="flex flex-col gap-5 p-5 sm:p-6">
                <div className="flex flex-wrap items-start gap-3">
                  <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <h2 className="text-xl font-semibold tracking-tight">{current.name}</h2>
                      <Stars n={current.difficulty_stars ?? 0} />
                    </div>
                    <p className="text-sm text-muted-foreground">{current.frontend?.tagline ?? '—'}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <CopyPrompt slug={current.slug} />
                    <Link
                      to="/challenge"
                      className="rounded-md bg-primary px-3.5 py-1.5 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
                    >
                      去挑战 →
                    </Link>
                  </div>
                </div>

                <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <InfoTile label="难度" value={`${current.difficulty_stars ?? '—'} / 5`} />
                  <InfoTile label="限时" value={`${current.time_limit_s ?? '—'} 秒`} />
                  <InfoTile
                    label="人数"
                    value={
                      current.min_players === current.max_players
                        ? `${current.min_players} 人`
                        : `${current.min_players}–${current.max_players} 人`
                    }
                  />
                  <InfoTile label="默认对手" value={defaultOpponent?.label ?? '—'} />
                </dl>

                <div className="flex flex-col gap-2.5">
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-medium">内置对手</span>
                    {opponents.length > 0 && (
                      <span className="text-xs text-muted-foreground">共 {opponents.length} 档</span>
                    )}
                  </div>
                  {oppError ? (
                    <div className="rounded-md border border-destructive/40 p-3 text-sm text-destructive">
                      对手加载失败，请稍后重试
                    </div>
                  ) : oppLoading ? (
                    <div className="rounded-lg border border-border p-6 text-center text-sm text-muted-foreground">
                      加载对手…
                    </div>
                  ) : opponents.length === 0 ? (
                    <div className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                      该游戏暂无内置对手
                    </div>
                  ) : (
                    <div className="grid gap-3 sm:grid-cols-3">
                      {opponents.map((o) => (
                        <div
                          key={o.name}
                          className="flex flex-col gap-2 rounded-lg border border-border/60 bg-background/30 p-3.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium">{o.label}</span>
                            <span
                              className={`rounded border px-1.5 py-0.5 text-xs ${DIFF_STYLE[o.difficulty] ?? 'border-border text-muted-foreground'}`}
                            >
                              {DIFFICULTY_LABEL[o.difficulty] ?? '自定义'}
                            </span>
                          </div>
                          <p className="text-xs leading-relaxed text-muted-foreground">{o.desc}</p>
                          {o.is_default && (
                            <span className="mt-auto w-fit rounded bg-primary/15 px-1.5 py-0.5 text-xs text-primary">
                              默认对手
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function InfoTile({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border/60 bg-background/30 px-3 py-2.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-sm font-medium">{value}</dd>
    </div>
  )
}
