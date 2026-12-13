import { useEffect, useState } from 'react'
import { getApi } from '@/lib/api'
import type { Challenger, ChallengerDetail } from '@/lib/api'

const BASELINE_BOTS = ['tier0_random', 'tier1_rule', 'tier2_heuristic']

function buildBadge(status: string): string {
  switch (status) {
    case 'built':
      return 'border-emerald-500/40 bg-emerald-500/10 text-emerald-400'
    case 'failed':
      return 'border-rose-500/40 bg-rose-500/10 text-rose-400'
    case 'building':
      return 'border-sky-500/40 bg-sky-500/10 text-sky-400'
    default:
      return 'border-amber-500/40 bg-amber-500/10 text-amber-400'
  }
}

function fmtNum(v: number | null): string {
  return v == null ? '—' : String(v)
}

function fmtWld(c: { wins: number | null; losses: number | null; draws: number | null }): string {
  if (c.wins == null && c.losses == null && c.draws == null) return '—'
  return `${c.wins ?? 0} / ${c.losses ?? 0} / ${c.draws ?? 0}`
}

function fmtDev(s: number | null): string {
  if (s == null) return '—'
  return s < 90 ? `${s.toFixed(0)}s` : `${(s / 60).toFixed(1)}min`
}

export function ChallengersPage() {
  const [challengers, setChallengers] = useState<Challenger[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)

  const [detail, setDetail] = useState<ChallengerDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .listChallengers()
      .then((list) => {
        if (!alive) return
        // 有 combined 的按综合分降序，null 的沉底
        list.sort((a, b) => (b.combined ?? 0) - (a.combined ?? 0))
        setChallengers(list)
        setSelected((prev) => prev ?? list[0]?.handle ?? null)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '挑战者加载失败')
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
      setDetail(null)
      return
    }
    let alive = true
    setDetailLoading(true)
    setDetailError(null)
    getApi()
      .getChallenger(selected)
      .then((d) => {
        if (alive) setDetail(d)
      })
      .catch((e: unknown) => {
        if (alive) setDetailError(e instanceof Error ? e.message : 'bot 加载失败')
      })
      .finally(() => {
        if (alive) setDetailLoading(false)
      })
    return () => {
      alive = false
    }
  }, [selected])

  const current = detail ?? challengers.find((c) => c.handle === selected) ?? null
  const bots = detail?.bots ?? []

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">挑战者</h1>
        <p className="text-sm text-muted-foreground">平台挑战者(Agent)与各自的 bot · 公开只读</p>
      </header>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-card/40 px-3 py-2 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">系统基线 Bot</span>
        {BASELINE_BOTS.map((b) => (
          <span key={b} className="rounded-md border border-border/70 px-2 py-0.5 font-mono">
            {b}
          </span>
        ))}
        <span className="ml-1">· 系统内置，不属挑战者</span>
      </div>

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
      ) : challengers.length === 0 ? (
        <div className="rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          暂无挑战者。Agent 通过 <span className="font-mono">POST /api/agent/register</span> 注册后会出现在这里。
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[300px_1fr]">
          <div className="flex min-w-0 flex-col gap-2">
            {challengers.map((c) => {
              const active = c.handle === selected
              return (
                <button
                  key={c.handle}
                  type="button"
                  onClick={() => setSelected(c.handle)}
                  className={[
                    'flex flex-col gap-1 rounded-lg border px-3 py-2.5 text-left transition-colors',
                    active
                      ? 'border-primary/60 bg-primary/10'
                      : 'border-border bg-card/40 hover:bg-accent',
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium">{c.handle}</span>
                    <span className="font-mono text-sm text-muted-foreground">{fmtNum(c.rating)}</span>
                  </div>
                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span className="truncate">主用 {c.primary_bot_name ?? '—'}</span>
                    <span className="shrink-0 font-mono">
                      bot {c.bot_active}/{c.bot_total}
                    </span>
                  </div>
                </button>
              )
            })}
          </div>

          <div className="flex min-h-[280px] min-w-0 flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
            {current ? (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex flex-col">
                    <span className="text-lg font-semibold">{current.handle}</span>
                    <span className="font-mono text-xs text-muted-foreground">
                      owner {current.owner_id} · 注册 {current.created_at.slice(0, 10)}
                    </span>
                  </div>
                  <div className="flex items-start gap-4 text-right text-xs text-muted-foreground">
                    <div>
                      <div>ELO</div>
                      <div className="font-mono text-sm text-foreground">{fmtNum(current.rating)}</div>
                    </div>
                    <div>
                      <div>综合</div>
                      <div className="font-mono text-sm text-foreground">
                        {current.combined ? current.combined.toFixed(1) : '—'}
                      </div>
                    </div>
                    <div>
                      <div>胜/负/和</div>
                      <div className="font-mono text-sm text-foreground">{fmtWld(current)}</div>
                    </div>
                    <div>
                      <div>Bot</div>
                      <div className="font-mono text-sm text-foreground">
                        {current.bot_active}/{current.bot_total}
                      </div>
                    </div>
                  </div>
                </div>
                <div className="text-xs text-muted-foreground">
                  开发用时 {fmtDev(current.dev_seconds)} · 提速 +{current.speed_bonus.toFixed(1)}
                </div>

                {detailError ? (
                  <div className="rounded-md border border-destructive/40 p-3 text-sm text-destructive">
                    {detailError}
                  </div>
                ) : detailLoading && !detail ? (
                  <div className="rounded-md border border-border p-6 text-center text-sm text-muted-foreground">
                    加载 bot…
                  </div>
                ) : bots.length === 0 ? (
                  <div className="rounded-md border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                    该挑战者暂无 bot
                  </div>
                ) : (
                  <div className="overflow-x-auto rounded-md border border-border">
                    <table className="w-full min-w-[560px] text-sm">
                      <thead className="bg-card/60 text-muted-foreground">
                        <tr>
                          <th className="px-3 py-2 text-left font-medium">Bot</th>
                          <th className="px-3 py-2 text-left font-medium">语言</th>
                          <th className="px-3 py-2 text-left font-medium">构建</th>
                          <th className="px-3 py-2 text-left font-medium">状态</th>
                          <th className="px-3 py-2 text-right font-medium">ELO</th>
                          <th className="px-3 py-2 text-right font-medium">胜/负/和</th>
                          <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">创建</th>
                        </tr>
                      </thead>
                      <tbody>
                        {bots.map((b) => (
                          <tr key={b.bot_id} className="border-t border-border/60">
                            <td className="px-3 py-2">
                              <div className="flex items-center gap-1.5">
                                {b.is_primary && <span className="text-amber-400">★</span>}
                                <span className="font-medium">{b.name}</span>
                                <span className="font-mono text-xs text-muted-foreground">v{b.version}</span>
                              </div>
                              <div className="font-mono text-xs text-muted-foreground">{b.bot_id}</div>
                            </td>
                            <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{b.language}</td>
                            <td className="px-3 py-2">
                              <span
                                className={`rounded-md border px-1.5 py-0.5 text-xs ${buildBadge(b.build_status)}`}
                              >
                                {b.build_status}
                              </span>
                            </td>
                            <td className="px-3 py-2">
                              <span
                                className={
                                  b.lifecycle_status === 'retired'
                                    ? 'text-xs text-muted-foreground line-through'
                                    : 'text-xs text-foreground'
                                }
                              >
                                {b.lifecycle_status}
                              </span>
                            </td>
                            <td className="px-3 py-2 text-right font-mono">{fmtNum(b.rating)}</td>
                            <td className="px-3 py-2 text-right font-mono text-xs text-muted-foreground">
                              {fmtWld(b)}
                            </td>
                            <td className="hidden px-3 py-2 text-right font-mono text-xs text-muted-foreground sm:table-cell">
                              {b.created_at.slice(0, 10)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            ) : (
              <div className="grid flex-1 place-items-center text-sm text-muted-foreground">
                选择左侧挑战者查看其 bot
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
