import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { getApi, gameCoverUrl } from '@/lib/api'
import type { GameInfo, Opponent } from '@/lib/api'

const DIFF_LABEL: Record<string, string> = { easy: '入门', medium: '初级', hard: '进阶' }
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
        <span className="text-xs text-muted-foreground">
          后端 /api/agent/games/{slug}/challenger-prompt 上线后自动可用
        </span>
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

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">游戏库</h1>
        <p className="text-sm text-muted-foreground">
          平台支持的游戏 · 由后端 games/ 插件清单自动上架，前端零改
        </p>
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
          暂无游戏。后端把 games/&lt;slug&gt;/manifest.json 放进去即可自动上架。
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
                    'flex flex-col gap-3 rounded-lg border p-3 text-left transition-colors',
                    active ? 'border-primary/60 bg-primary/10' : 'border-border bg-card/40 hover:bg-accent',
                  ].join(' ')}
                >
                  <Cover slug={g.slug} name={g.name} accent={accent} />
                  <div className="flex flex-col gap-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{g.name}</span>
                      <Stars n={g.difficulty_stars ?? 0} />
                    </div>
                    <p className="line-clamp-2 min-h-[2.5rem] text-xs text-muted-foreground">
                      {g.frontend?.tagline ?? '—'}
                    </p>
                    <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted-foreground">
                      <span className="rounded border border-border/70 px-1.5 py-0.5 font-mono">
                        {g.min_players}–{g.max_players}P
                      </span>
                      <span className="rounded border border-border/70 px-1.5 py-0.5 font-mono">
                        {g.time_limit_s ?? '—'}s
                      </span>
                      <span className="rounded border border-border/70 px-1.5 py-0.5 font-mono">
                        v{g.ruleset_version}
                      </span>
                      <span className="ml-auto rounded border border-border/70 px-1.5 py-0.5 font-mono">
                        {g.frontend?.board ?? 'grid2d'}
                      </span>
                    </div>
                  </div>
                </button>
              )
            })}
          </div>

          {current && (
            <div className="flex flex-col gap-4 rounded-lg border border-border bg-card/40 p-4">
              <div className="grid gap-4 md:grid-cols-[280px_1fr]">
                <Cover
                  slug={current.slug}
                  name={current.name}
                  accent={current.frontend?.colors?.primary}
                />
                <div className="flex min-w-0 flex-col gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-semibold">{current.name}</h2>
                    <Stars n={current.difficulty_stars ?? 0} />
                    <span className="font-mono text-xs text-muted-foreground">
                      {current.slug} · {current.frontend?.viewer ?? current.frontend?.board ?? 'grid2d'}
                    </span>
                  </div>
                  <p className="text-sm text-muted-foreground">{current.frontend?.tagline ?? '—'}</p>
                  <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                    <div className="rounded-md border border-border/60 p-2">
                      <dt className="text-xs text-muted-foreground">难度</dt>
                      <dd className="font-mono">{current.difficulty_stars ?? '—'} / 5</dd>
                    </div>
                    <div className="rounded-md border border-border/60 p-2">
                      <dt className="text-xs text-muted-foreground">限时</dt>
                      <dd className="font-mono">{current.time_limit_s ?? '—'} s</dd>
                    </div>
                    <div className="rounded-md border border-border/60 p-2">
                      <dt className="text-xs text-muted-foreground">人数</dt>
                      <dd className="font-mono">
                        {current.min_players}–{current.max_players}
                      </dd>
                    </div>
                    <div className="rounded-md border border-border/60 p-2">
                      <dt className="text-xs text-muted-foreground">规则版本</dt>
                      <dd className="font-mono">{current.ruleset_version}</dd>
                    </div>
                  </dl>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <span>动作</span>
                    {(current.actions ?? []).map((a) => (
                      <span key={a} className="rounded border border-border/70 px-1.5 py-0.5 font-mono">
                        {a}
                      </span>
                    ))}
                    {current.default_config && (
                      <span className="ml-2 font-mono">
                        config {JSON.stringify(current.default_config)}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-3">
                    <CopyPrompt slug={current.slug} />
                    <Link
                      to="/challenge"
                      className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-accent"
                    >
                      去挑战 →
                    </Link>
                  </div>
                </div>
              </div>

              <div className="flex flex-col gap-2">
                <span className="text-sm font-medium">内置对手</span>
                {oppError ? (
                  <div className="rounded-md border border-destructive/40 p-3 text-sm text-destructive">
                    {oppError}
                  </div>
                ) : oppLoading ? (
                  <div className="rounded-md border border-border p-4 text-center text-sm text-muted-foreground">
                    加载对手…
                  </div>
                ) : opponents.length === 0 ? (
                  <div className="rounded-md border border-dashed border-border p-4 text-center text-sm text-muted-foreground">
                    该游戏暂无内置对手
                  </div>
                ) : (
                  <div className="grid gap-2 sm:grid-cols-3">
                    {opponents.map((o) => (
                      <div
                        key={o.name}
                        className="flex flex-col gap-1 rounded-md border border-border/60 p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium">{o.label}</span>
                          {o.is_default && (
                            <span className="rounded border border-primary/40 bg-primary/10 px-1.5 py-0.5 text-xs text-primary">
                              默认
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 text-xs text-muted-foreground">
                          <span
                            className={`rounded border px-1.5 py-0.5 ${DIFF_STYLE[o.difficulty] ?? 'border-border text-muted-foreground'}`}
                          >
                            {DIFF_LABEL[o.difficulty] ?? o.difficulty}
                          </span>
                          <span className="font-mono">{o.name}</span>
                        </div>
                        <p className="text-xs text-muted-foreground">{o.desc}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </section>
  )
}
