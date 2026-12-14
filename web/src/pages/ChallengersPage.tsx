import { useEffect, useState } from 'react'
import { getApi } from '@/lib/api'
import type { Challenger, ChallengerDetail } from '@/lib/api'
import { buildStatusLabel, friendlyBotName, gameKindLabel, lifecycleLabel } from '@/lib/labels'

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

function kindBadge(kind: string | null | undefined): string {
  return kind === 'submit_eval'
    ? 'border-sky-500/40 bg-sky-500/10 text-sky-300'
    : 'border-amber-500/40 bg-amber-500/10 text-amber-300'
}

function fmtNum(v: number | null | undefined): string {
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

/** 比率 0..1 → 百分比；非法率这种小数字留一位，胜率取整。 */
function fmtPct(v: number | null | undefined, digits = 0): string {
  if (v == null) return '—'
  return `${(v * 100).toFixed(digits)}%`
}

function fmtMs(v: number | null | undefined): string {
  if (v == null) return '—'
  return v >= 1000 ? `${(v / 1000).toFixed(1)}s` : `${Math.round(v)}ms`
}

function fmtAgo(iso: string | null | undefined): string {
  if (!iso) return '—'
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000)
  if (days <= 0) return '今天活跃'
  if (days === 1) return '昨天活跃'
  return `${days} 天前活跃`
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
        if (alive) setDetailError(e instanceof Error ? e.message : '机器人加载失败')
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
  const byGame = detail?.by_game ?? []
  const byEval = detail?.by_eval ?? []

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">挑战者</h1>
        <p className="text-sm text-muted-foreground">平台挑战者与各自的机器人 · 公开只读</p>
      </header>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-card/40 px-3 py-2 text-xs text-muted-foreground">
        <span className="font-medium text-foreground">系统内置机器人</span>
        {BASELINE_BOTS.map((b) => (
          <span key={b} className="rounded-md border border-border/70 px-2 py-0.5">
            {friendlyBotName(b)}
          </span>
        ))}
        <span className="ml-1">· 系统提供，不属于挑战者</span>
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
          暂无挑战者。智能体注册后会出现在这里。
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
          <div className="flex min-w-0 flex-col gap-2">
            {challengers.map((c) => {
              const active = c.handle === selected
              return (
                <button
                  key={c.handle}
                  type="button"
                  onClick={() => setSelected(c.handle)}
                  className={[
                    'flex flex-col gap-1.5 rounded-lg border px-3 py-2.5 text-left transition-colors',
                    active
                      ? 'border-primary/60 bg-primary/10'
                      : 'border-border bg-card/40 hover:bg-accent',
                  ].join(' ')}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-medium">{c.handle}</span>
                    <span className="font-mono text-sm text-muted-foreground">{fmtNum(c.rating)}</span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1">
                    {c.kinds.length === 0 ? (
                      <span className="rounded border border-border/70 px-1.5 py-0.5 text-[11px] text-muted-foreground">
                        未参赛
                      </span>
                    ) : (
                      c.kinds.map((k) => (
                        <span
                          key={k}
                          className={`rounded border px-1.5 py-0.5 text-[11px] ${kindBadge(k)}`}
                        >
                          {gameKindLabel(k)}
                        </span>
                      ))
                    )}
                    {c.primary_game && (
                      <span className="truncate text-[11px] text-muted-foreground">
                        {c.primary_game_name ?? c.primary_game}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="truncate">
                      主用 {c.primary_bot_name ? friendlyBotName(c.primary_bot_name) : '—'}
                    </span>
                    <span className="shrink-0">机器人 {c.bot_active}/{c.bot_total}</span>
                  </div>
                  <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                    <span>{fmtAgo(c.last_active_at)}</span>
                    {c.quality.illegal_rate != null && (
                      <span className={c.quality.illegal_rate > 0.2 ? 'text-rose-400' : ''}>
                        违规 {fmtPct(c.quality.illegal_rate, 1)}
                      </span>
                    )}
                  </div>
                </button>
              )
            })}
          </div>

          <div className="flex min-h-[280px] min-w-0 flex-col gap-4 rounded-lg border border-border bg-card/40 p-4">
            {current ? (
              <>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-lg font-semibold">{current.handle}</span>
                      {current.primary_kind && (
                        <span
                          className={`rounded border px-1.5 py-0.5 text-[11px] ${kindBadge(current.primary_kind)}`}
                        >
                          {gameKindLabel(current.primary_kind)}
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-muted-foreground">
                      注册于 {current.created_at.slice(0, 10)} · {fmtAgo(current.last_active_at)}
                      {current.active_days != null && ` · 活跃 ${current.active_days} 天`}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-start gap-4 text-right text-xs text-muted-foreground">
                    <div>
                      <div>积分{current.primary_game_name ? `（${current.primary_game_name}）` : ''}</div>
                      <div className="text-sm font-medium text-foreground">{fmtNum(current.rating)}</div>
                    </div>
                    <div>
                      <div>综合</div>
                      <div className="text-sm font-medium text-foreground">
                        {current.combined ? current.combined.toFixed(1) : '—'}
                      </div>
                    </div>
                    <div>
                      <div>胜/负/和</div>
                      <div className="text-sm font-medium text-foreground">{fmtWld(current)}</div>
                    </div>
                    <div>
                      <div>机器人</div>
                      <div className="text-sm font-medium text-foreground">
                        {current.bot_active}/{current.bot_total}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                  <span>开发用时 {fmtDev(current.dev_seconds)} · 提速 +{current.speed_bonus.toFixed(1)}</span>
                  {current.quality.actions > 0 && (
                    <>
                      <span>在线 {current.quality.live_sessions} 局</span>
                      <span className={current.quality.illegal_rate && current.quality.illegal_rate > 0.2 ? 'text-rose-400' : ''}>
                        动作合法率 {fmtPct(
                          1 - (current.quality.illegal_rate ?? 0),
                          1,
                        )}
                      </span>
                      <span>平均决策 {fmtMs(current.quality.decision_ms_avg)}</span>
                      <span>迭代 {current.quality.iters_used.toLocaleString()}</span>
                    </>
                  )}
                </div>

                {detailError ? (
                  <div className="rounded-md border border-destructive/40 p-3 text-sm text-destructive">
                    {detailError}
                  </div>
                ) : detailLoading && !detail ? (
                  <div className="rounded-md border border-border p-6 text-center text-sm text-muted-foreground">
                    加载明细…
                  </div>
                ) : (
                  <>
                    {byGame.length > 0 && (
                      <div className="flex flex-col gap-2">
                        <h2 className="text-sm font-medium">按游戏战绩</h2>
                        <div className="overflow-x-auto rounded-md border border-border">
                          <table className="w-full min-w-[640px] text-sm">
                            <thead className="bg-card/60 text-xs text-muted-foreground">
                              <tr>
                                <th className="px-3 py-2 text-left font-medium">游戏</th>
                                <th className="px-3 py-2 text-left font-medium">类型</th>
                                <th className="px-3 py-2 text-right font-medium">积分</th>
                                <th className="px-3 py-2 text-right font-medium">胜/负/和</th>
                                <th className="px-3 py-2 text-right font-medium">胜率</th>
                                <th className="px-3 py-2 text-right font-medium">在线局</th>
                                <th className="px-3 py-2 text-right font-medium">合法率</th>
                                <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">最近</th>
                              </tr>
                            </thead>
                            <tbody>
                              {byGame.map((g) => (
                                <tr key={g.game_slug} className="border-t border-border/60">
                                  <td className="px-3 py-2">
                                    <div className="flex items-center gap-1.5">
                                      <span className="font-medium">{g.game_name}</span>
                                      {g.bots > 0 && (
                                        <span className="text-[11px] text-muted-foreground">{g.bots} 个 bot</span>
                                      )}
                                    </div>
                                  </td>
                                  <td className="px-3 py-2">
                                    <span className={`rounded border px-1.5 py-0.5 text-[11px] ${kindBadge(g.kind)}`}>
                                      {gameKindLabel(g.kind)}
                                    </span>
                                  </td>
                                  <td className="px-3 py-2 text-right font-mono">{fmtNum(g.rating)}</td>
                                  <td className="px-3 py-2 text-right text-xs text-muted-foreground">
                                    {g.played === 0 ? '—' : `${g.wins} / ${g.losses} / ${g.draws}`}
                                  </td>
                                  <td className="px-3 py-2 text-right">{fmtPct(g.win_rate)}</td>
                                  <td className="px-3 py-2 text-right text-xs text-muted-foreground">
                                    {g.live_sessions === 0
                                      ? '—'
                                      : `${g.live_sessions}（${g.live_record.wins}胜${g.live_record.losses}负）`}
                                  </td>
                                  <td
                                    className={`px-3 py-2 text-right text-xs ${
                                      g.illegal_rate && g.illegal_rate > 0.2 ? 'text-rose-400' : 'text-muted-foreground'
                                    }`}
                                  >
                                    {g.illegal_rate == null ? '—' : fmtPct(1 - g.illegal_rate, 1)}
                                  </td>
                                  <td className="hidden px-3 py-2 text-right text-xs text-muted-foreground sm:table-cell">
                                    {g.last_played_at ? g.last_played_at.slice(0, 10) : '—'}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {byEval.length > 0 && (
                      <div className="flex flex-col gap-2">
                        <h2 className="text-sm font-medium">评测提交</h2>
                        <div className="overflow-x-auto rounded-md border border-border">
                          <table className="w-full min-w-[560px] text-sm">
                            <thead className="bg-card/60 text-xs text-muted-foreground">
                              <tr>
                                <th className="px-3 py-2 text-left font-medium">游戏</th>
                                <th className="px-3 py-2 text-right font-medium">提交</th>
                                <th className="px-3 py-2 text-right font-medium">最好通过率</th>
                                <th className="px-3 py-2 text-right font-medium">最近通过率</th>
                                <th className="px-3 py-2 text-right font-medium">平均耗时</th>
                                <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">最近提交</th>
                              </tr>
                            </thead>
                            <tbody>
                              {byEval.map((e) => (
                                <tr key={e.game_slug} className="border-t border-border/60">
                                  <td className="px-3 py-2 font-medium">{e.game_name}</td>
                                  <td className="px-3 py-2 text-right">{e.submissions}</td>
                                  <td className="px-3 py-2 text-right">{fmtPct(e.best_pass_rate, 1)}</td>
                                  <td
                                    className={`px-3 py-2 text-right ${
                                      e.last_status && e.last_status !== 'ok' ? 'text-rose-400' : ''
                                    }`}
                                  >
                                    {fmtPct(e.last_pass_rate, 1)}
                                  </td>
                                  <td className="px-3 py-2 text-right text-xs text-muted-foreground">
                                    {fmtMs(e.avg_time_ms)}
                                  </td>
                                  <td className="hidden px-3 py-2 text-right text-xs text-muted-foreground sm:table-cell">
                                    {e.last_submitted_at ? e.last_submitted_at.slice(0, 10) : '—'}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {current.resources.verify.some((r) => r.runs_limit != null) && (
                      <div className="flex flex-col gap-2">
                        <h2 className="text-sm font-medium">验证预算余量</h2>
                        <div className="flex flex-wrap gap-2">
                          {current.resources.verify
                            .filter((r) => r.runs_limit != null)
                            .map((r) => {
                              const game = byGame.find((g) => g.game_slug === r.game_slug)
                              return (
                                <div
                                  key={r.game_slug}
                                  className="flex min-w-[180px] flex-col gap-0.5 rounded-md border border-border/70 px-2.5 py-1.5 text-xs"
                                >
                                  <span className="font-medium text-foreground">
                                    {game?.game_name ?? r.game_slug}
                                  </span>
                                  <span className="text-muted-foreground">
                                    验证 {r.runs_left}/{r.runs_limit} 次 · 迭代{' '}
                                    {r.iters_left != null ? r.iters_left.toLocaleString() : '不限'}
                                  </span>
                                </div>
                              )
                            })}
                        </div>
                      </div>
                    )}

                    {bots.length === 0 ? (
                      <div className="rounded-md border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                        该挑战者暂无机器人
                      </div>
                    ) : (
                      <div className="flex flex-col gap-2">
                        <h2 className="text-sm font-medium">机器人</h2>
                        <div className="overflow-x-auto rounded-md border border-border">
                          <table className="w-full min-w-[560px] text-sm">
                            <thead className="bg-card/60 text-xs text-muted-foreground">
                              <tr>
                                <th className="px-3 py-2 text-left font-medium">机器人</th>
                                <th className="px-3 py-2 text-left font-medium">游戏</th>
                                <th className="px-3 py-2 text-left font-medium">构建</th>
                                <th className="px-3 py-2 text-left font-medium">状态</th>
                                <th className="px-3 py-2 text-right font-medium">积分</th>
                                <th className="px-3 py-2 text-right font-medium">胜/负/和</th>
                                <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">创建</th>
                              </tr>
                            </thead>
                            <tbody>
                              {bots.map((b) => {
                                const game = byGame.find((g) => g.game_slug === b.game_slug)
                                return (
                                  <tr key={b.bot_id} className="border-t border-border/60">
                                    <td className="px-3 py-2">
                                      <div className="flex items-center gap-1.5">
                                        {b.is_primary && <span className="text-amber-400">★</span>}
                                        <span className="font-medium">{friendlyBotName(b.name)}</span>
                                        <span className="text-xs text-muted-foreground">第 {b.version} 版</span>
                                        {b.provisional && (
                                          <span
                                            className="rounded border border-amber-500/40 bg-amber-500/10 px-1 py-0.5 text-[10px] text-amber-400"
                                            title="定级赛：前 3 局正式局只能打内置基线"
                                          >
                                            定级 {b.placement_left ? `剩 ${b.placement_left} 局` : '中'}
                                          </span>
                                        )}
                                      </div>
                                    </td>
                                    <td className="px-3 py-2 text-xs">
                                      <div className="flex items-center gap-1.5">
                                        <span className="text-muted-foreground">{game?.game_name ?? b.game_slug}</span>
                                        <span className={`rounded border px-1 py-0.5 text-[10px] ${kindBadge(game?.kind)}`}>
                                          {game ? gameKindLabel(game.kind) : '—'}
                                        </span>
                                      </div>
                                    </td>
                                    <td className="px-3 py-2">
                                      <span
                                        className={`rounded-md border px-1.5 py-0.5 text-xs ${buildBadge(b.build_status)}`}
                                      >
                                        {buildStatusLabel(b.build_status)}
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
                                        {lifecycleLabel(b.lifecycle_status)}
                                      </span>
                                    </td>
                                    <td className="px-3 py-2 text-right">{fmtNum(b.rating)}</td>
                                    <td className="px-3 py-2 text-right text-xs text-muted-foreground">
                                      {fmtWld(b)}
                                    </td>
                                    <td className="hidden px-3 py-2 text-right text-xs text-muted-foreground sm:table-cell">
                                      {b.created_at.slice(0, 10)}
                                    </td>
                                  </tr>
                                )
                              })}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </>
                )}
              </>
            ) : (
              <div className="grid flex-1 place-items-center text-sm text-muted-foreground">
                选择左侧挑战者查看明细
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
