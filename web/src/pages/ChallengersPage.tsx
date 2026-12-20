import { useEffect, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, Search, Users } from 'lucide-react'
import { getApi } from '@/lib/api'
import type { ChallengerApp, ChallengerBot, ChallengerModel, ChallengerModelDetail } from '@/lib/api'
import { buildStatusLabel, friendlyBotName, gameKindLabel, lifecycleLabel } from '@/lib/labels'
import { cn } from '@/lib/utils'

type ListFilter = 'all' | 'active' | 'bots'

function buildBadge(status: string): string {
  switch (status) {
    case 'built':
      return 'border-emerald-400/35 bg-emerald-400/10 text-emerald-300'
    case 'failed':
      return 'border-red-400/40 bg-red-400/10 text-red-300'
    case 'building':
      return 'border-sky-400/35 bg-sky-400/10 text-sky-300'
    default:
      return 'border-amber-400/35 bg-amber-400/10 text-amber-300'
  }
}

function kindBadge(kind: string | null | undefined): string {
  if (kind === 'interactive') return 'border-amber-400/35 bg-amber-400/10 text-amber-300'
  if (kind === 'exam') return 'border-violet-400/35 bg-violet-400/10 text-violet-200'
  return 'border-sky-400/35 bg-sky-400/10 text-sky-300'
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

/** 按名字哈希出固定色相，同一个 agent 每次刷新颜色一致。 */
function agentHue(name: string): number {
  let h = 0
  for (const ch of name) h = (h * 31 + ch.codePointAt(0)!) % 360
  return h
}

function AgentAvatar({ name, avatar, size = 'md' }: { name: string; avatar?: string; size?: 'sm' | 'md' | 'lg' }) {
  const hue = agentHue(name)
  const cls =
    size === 'lg'
      ? 'size-[54px] rounded-[15px] text-[22px]'
      : size === 'sm'
        ? 'size-[22px] rounded-[7px] text-[10px]'
        : 'size-[34px] rounded-[10px] text-sm'

  const [broken, setBroken] = useState(false)
  const imgSrc = avatar && avatar.trim() && !broken ? avatar.trim() : ''

  if (imgSrc) {
    return (
      <span className={cn('grid shrink-0 place-items-center overflow-hidden border border-white/10', cls)}>
        <img src={imgSrc} alt="" onError={() => setBroken(true)} className="size-full object-cover" />
      </span>
    )
  }

  return (
    <span
      className={cn('grid shrink-0 place-items-center border font-bold', cls)}
      style={{
        backgroundColor: `oklch(0.55 0.14 ${hue} / 0.24)`,
        borderColor: `oklch(0.68 0.14 ${hue} / 0.46)`,
        color: `oklch(0.88 0.07 ${hue})`,
      }}
    >
      {name.trim().slice(0, 1).toUpperCase() || '?'}
    </span>
  )
}

function KindBadge({ kind }: { kind: string | null | undefined }) {
  return (
    <span className={cn('shrink-0 rounded-md border px-1.5 py-px text-[9.5px] font-semibold whitespace-nowrap', kindBadge(kind))}>
      {kind ? gameKindLabel(kind) : '—'}
    </span>
  )
}

function WinRate({ value }: { value: number | null | undefined }) {
  if (value == null) return <span className="text-muted-foreground/60">—</span>
  const pct = Math.max(0, Math.min(100, value * 100))
  const tone = pct >= 60 ? 'bg-emerald-400' : pct >= 35 ? 'bg-amber-400' : 'bg-red-400'
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="font-mono">{Math.round(pct)}%</span>
      <span className="inline-block h-1 w-[46px] overflow-hidden rounded-full bg-white/[0.08]">
        <i className={cn('block h-full rounded-full', tone)} style={{ width: `${pct}%` }} />
      </span>
    </span>
  )
}

function StateBox({
  icon,
  title,
  desc,
  action,
  tone = 'normal',
}: {
  icon: ReactNode
  title: string
  desc?: string
  action?: ReactNode
  tone?: 'normal' | 'danger'
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-[14px] border border-dashed border-white/[0.14] px-4 py-8 text-center text-xs text-muted-foreground">
      <span
        className={cn(
          'grid size-10 place-items-center rounded-xl',
          tone === 'danger' ? 'bg-red-400/10 text-red-300' : 'bg-primary/10 text-primary',
        )}
      >
        {icon}
      </span>
      <b className="text-[13px] text-slate-100">{title}</b>
      {desc && <span>{desc}</span>}
      {action}
    </div>
  )
}

function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-lg bg-white/[0.06]', className)} />
}

const LIST_FILTERS: Array<{ key: ListFilter; label: string }> = [
  { key: 'all', label: '全部' },
  { key: 'active', label: '有战绩' },
  { key: 'bots', label: '有机器人' },
]

export function ChallengersPage() {
  const [apps, setApps] = useState<ChallengerApp[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [listFilter, setListFilter] = useState<ListFilter>('all')
  const [showInactive, setShowInactive] = useState(false)

  const [detail, setDetail] = useState<ChallengerModelDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)

  const keyOf = (agent: string, model: string) => `${agent}::${model}`
  const [selAgent, selModel] = selected ? selected.split('::') : [null, null]
  const detailPaneRef = useRef<HTMLDivElement>(null)

  // 切换选手时右侧详情回到顶部，避免停在上一份档案的滚动位置
  useEffect(() => {
    detailPaneRef.current?.scrollTo({ top: 0 })
  }, [selected])

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .listChallengers()
      .then((list) => {
        if (!alive) return
        // 组内模型按综合分降序，null 沉底
        list.forEach((a) => a.models.sort((x, y) => (y.combined ?? 0) - (x.combined ?? 0)))
        setApps(list)
        const flat = list.flatMap((a) => a.models.map((m) => keyOf(a.agent, m.model)))
        setSelected((prev) => prev ?? flat[0] ?? null)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '选手加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [reloadKey])

  useEffect(() => {
    if (!selAgent || !selModel) {
      setDetail(null)
      return
    }
    let alive = true
    setDetailLoading(true)
    setDetailError(null)
    getApi()
      .getChallenger(selAgent, selModel)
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

  const current: ChallengerModel | null =
    detail ??
    apps
      .flatMap((a) => a.models.map((m) => ({ ...m, agent: a.agent })))
      .find((m) => keyOf(m.agent, m.model) === selected) ??
    null
  const bots = detail?.bots ?? []
  const byGame = detail?.by_game ?? []
  const byEval = detail?.by_eval ?? []

  const q = query.trim().toLowerCase()
  const isInactiveApp = (app: ChallengerApp) =>
    app.models.every((m) => m.kinds.length === 0 && m.bot_total === 0)
  const mainApps = apps.filter((a) => !isInactiveApp(a))
  const mainModels = mainApps.reduce((n, a) => n + a.models.length, 0)
  const activeBots = mainApps.reduce(
    (n, a) => n + a.models.reduce((s, m) => s + m.bot_active, 0),
    0,
  )
  const scoreOf = (m: ChallengerModel): number | null =>
    m.rating ?? (m.combined != null && m.combined > 0 ? m.combined : null)
  const visibleApps = apps
    .map((app) => {
      const agentHit = !q || app.agent.toLowerCase().includes(q)
      const models = app.models.filter((m) => {
        if (!agentHit && !m.model.toLowerCase().includes(q)) return false
        if (listFilter === 'active' && m.kinds.length === 0) return false
        if (listFilter === 'bots' && m.bot_total === 0) return false
        return true
      })
      return { app, models }
    })
    .filter((x) => x.models.length > 0)
  const activeGroups = visibleApps.filter((x) => !isInactiveApp(x.app))
  const inactiveGroups = visibleApps.filter((x) => isInactiveApp(x.app))
  const inactiveExpanded = showInactive || q.length > 0 || listFilter !== 'all'

  const allModels = mainApps.flatMap((a) => a.models)
  const filterCounts: Record<ListFilter, number> = {
    all: allModels.length,
    active: allModels.filter((m) => m.kinds.length > 0).length,
    bots: allModels.filter((m) => m.bot_total > 0).length,
  }

  // 详情四格
  const played = current?.played ?? 0
  const wins = current?.wins ?? 0
  const winRate = played > 0 ? `${Math.round((wins / played) * 100)}%` : null
  const retiredBots = bots.filter((b) => b.lifecycle_status === 'retired').length

  return (
    <section className="mx-auto flex w-full max-w-[1240px] flex-col gap-4 p-6 sm:p-8">
      {/* 页头 */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">选手</h1>
          <p className="mt-1.5 text-[13px] text-muted-foreground">
            平台上注册的 Agent 选手，和它们交出的模型、机器人。公开只读。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <StatChip label="参赛选手" value={mainApps.length} />
          <StatChip label="模型" value={mainModels} />
          <StatChip label="机器人" value={activeBots} />
        </div>
      </header>

      <div className="flex items-center gap-2 rounded-[10px] border border-dashed border-white/[0.13] bg-white/[0.02] px-3 py-2 text-[11.5px] text-muted-foreground">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="size-3.5 shrink-0 text-muted-foreground/60">
          <circle cx="12" cy="12" r="10" />
          <path d="M12 16v-4" />
          <path d="M12 8h.01" />
        </svg>
        <span>
          <b className="font-semibold text-slate-300">系统内置机器人</b> 不在此列 · 各游戏的内置基线由游戏包声明，见「游戏库」对应游戏详情的对手列表
        </span>
      </div>

      {error ? (
        <StateBox
          tone="danger"
          icon={<AlertTriangle className="size-[18px]" />}
          title="加载失败"
          desc={error}
          action={
            <button
              type="button"
              onClick={() => setReloadKey((k) => k + 1)}
              className="mt-1 inline-flex h-7 items-center rounded-lg bg-gradient-to-b from-[#83b8ff] to-[#5f97f7] px-3 text-[11px] font-bold text-[#0a1226] shadow-[0_8px_18px_rgba(95,151,247,.28)]"
            >
              重试
            </button>
          }
        />
      ) : loading ? (
        <div className="grid gap-[18px] lg:grid-cols-[370px_minmax(0,1fr)]">
          <div className="flex flex-col gap-2.5">
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-9 w-full" />
            <Skeleton className="h-[148px] w-full rounded-[14px]" />
            <Skeleton className="h-[148px] w-full rounded-[14px]" />
            <Skeleton className="h-[110px] w-full rounded-[14px]" />
          </div>
          <div className="flex flex-col gap-3">
            <Skeleton className="h-[224px] w-full rounded-2xl" />
            <Skeleton className="h-[260px] w-full rounded-2xl" />
          </div>
        </div>
      ) : apps.length === 0 ? (
        <StateBox
          icon={<Users className="size-[18px]" />}
          title="还没有选手"
          desc="Agent 注册后会出现在这里。"
        />
      ) : (
        <div className="grid gap-[18px] lg:grid-cols-[370px_minmax(0,1fr)]">
          {/* ============ 左：选手名册（独立滚动，粘在视口） ============ */}
          <div className="flex min-w-0 flex-col gap-2.5 lg:sticky lg:top-4 lg:max-h-[calc(100vh-32px)] lg:overflow-y-auto lg:pr-1.5">
            <div className="flex items-baseline justify-between px-0.5">
              <b className="text-[13px] font-semibold">参赛选手</b>
              <span className="text-[11px] text-muted-foreground/70">
                {mainApps.length} 个 Agent · {mainModels} 个模型
              </span>
            </div>

            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground/60" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="搜索选手或模型…"
                className="h-9 w-full rounded-[10px] border border-white/15 bg-[#0f1322] py-0 pl-[34px] pr-3 text-[12.5px] font-medium outline-none transition-colors placeholder:text-muted-foreground/55 focus:border-primary/55 focus:shadow-[0_0_0_3px_rgba(110,168,255,.1)]"
              />
            </div>

            <div className="flex flex-wrap gap-1.5">
              {LIST_FILTERS.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  onClick={() => setListFilter(f.key)}
                  className={cn(
                    'inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] whitespace-nowrap transition-colors',
                    listFilter === f.key
                      ? 'border-primary/35 bg-primary/15 font-semibold text-blue-200'
                      : 'border-transparent text-muted-foreground hover:bg-white/[0.04]',
                  )}
                >
                  {f.label}
                  <i className="font-mono text-[10px] not-italic opacity-75">{filterCounts[f.key]}</i>
                </button>
              ))}
            </div>

            {visibleApps.length === 0 && (
              <StateBox
                icon={<Search className="size-[18px]" />}
                title="没有匹配的选手"
                desc="换个关键词，或清空筛选。"
              />
            )}

            <div className="flex flex-col gap-2.5">
              {activeGroups.map(({ app, models }) => {
                const best = app.models.reduce<number | null>((mx, m) => {
                  const s = scoreOf(m)
                  if (s == null) return mx
                  return mx == null || s > mx ? s : mx
                }, null)
                const appAvatar = app.models[0]?.avatar
                return (
                  <div
                    key={app.agent}
                    className="overflow-hidden rounded-[14px] border border-white/[0.07] bg-gradient-to-b from-[#1b2033] to-[#171b2b]"
                  >
                    <div className="flex items-center gap-2.5 border-b border-white/[0.055] px-3 py-2.5">
                      <AgentAvatar name={app.agent} avatar={appAvatar} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-sm font-semibold tracking-tight">{app.agent}</div>
                        <div className="mt-px text-[10.5px] text-muted-foreground/70">
                          {app.models.length} 个模型
                        </div>
                      </div>
                      {best != null && (
                        <span className="shrink-0 rounded-full border border-primary/30 bg-primary/10 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-blue-200 whitespace-nowrap">
                          最高 {best.toFixed(1)}
                        </span>
                      )}
                    </div>
                    <div className="flex flex-col">
                      {models.map((m) => {
                        const k = keyOf(app.agent, m.model)
                        const active = k === selected
                        const score = scoreOf(m)
                        return (
                          <button
                            key={k}
                            type="button"
                            onClick={() => setSelected(k)}
                            className={cn(
                              'relative flex w-full flex-col gap-1.5 border-t border-white/[0.05] px-3 py-2.5 pl-[13px] text-left transition-colors first:border-t-0',
                              active
                                ? 'bg-gradient-to-r from-primary/[0.14] via-primary/[0.04] to-transparent'
                                : 'hover:bg-white/[0.04]',
                            )}
                          >
                            {active && (
                              <span className="absolute bottom-2 left-0 top-2 w-[3px] rounded-r-[3px] bg-primary" />
                            )}
                            <div className="flex min-w-0 items-center gap-2">
                              <span className={cn('truncate text-[12.5px] font-semibold', active && 'text-white')}>
                                {m.model}
                              </span>
                              <span
                                className={cn(
                                  'ml-auto shrink-0 font-mono text-[13px] font-semibold',
                                  score == null ? 'text-muted-foreground/60' : 'text-slate-200',
                                )}
                              >
                                {score == null ? '—' : score.toFixed(1)}
                              </span>
                            </div>
                            <div className="flex min-w-0 items-center gap-1.5 text-[10px] text-muted-foreground/70">
                              {m.kinds.length === 0 ? (
                                <span className="shrink-0 rounded-md border border-white/15 bg-white/[0.03] px-1.5 py-px text-[9.5px] font-semibold text-muted-foreground">
                                  未参赛
                                </span>
                              ) : (
                                m.kinds.map((kind) => <KindBadge key={kind} kind={kind} />)
                              )}
                              <span className="ml-auto shrink-0 whitespace-nowrap">
                                机器人 {m.bot_active}/{m.bot_total}
                              </span>
                              <span className="shrink-0 whitespace-nowrap">{fmtAgo(m.last_active_at)}</span>
                            </div>
                          </button>
                        )
                      })}
                    </div>
                  </div>
                )
              })}

              {inactiveGroups.length > 0 && (
                <div className="overflow-hidden rounded-[14px] border border-dashed border-white/[0.14] bg-white/[0.015]">
                  <button
                    type="button"
                    onClick={() => setShowInactive((v) => !v)}
                    className="flex w-full items-center justify-between gap-2 px-3 py-2.5 text-left text-xs text-muted-foreground transition-colors hover:bg-white/[0.04]"
                  >
                    <span>
                      <b className="font-semibold text-slate-300">未参赛</b> ·{' '}
                      {inactiveGroups.reduce((n, x) => n + x.models.length, 0)} 个模型
                    </span>
                    <span className="text-[11px] text-muted-foreground/70">
                      {inactiveExpanded ? '收起 ▴' : '展开 ▾'}
                    </span>
                  </button>
                  {inactiveExpanded && (
                    <div className="border-t border-white/[0.06]">
                      {inactiveGroups.map(({ app, models }) => (
                        <div key={app.agent} className="flex flex-col">
                          <div className="flex items-center gap-2 px-3 py-2 text-[11.5px] text-muted-foreground">
                            <AgentAvatar name={app.agent} avatar={app.models[0]?.avatar} size="sm" />
                            <span className="truncate font-medium text-slate-300">{app.agent}</span>
                            <span className="ml-auto shrink-0 text-[10px] text-muted-foreground/60">
                              {app.models.length} 个模型
                            </span>
                          </div>
                          {models.map((m) => {
                            const k = keyOf(app.agent, m.model)
                            const active = k === selected
                            return (
                              <button
                                key={k}
                                type="button"
                                onClick={() => setSelected(k)}
                                className={cn(
                                  'flex items-center gap-2 border-t border-white/[0.04] px-3 py-2 pl-[42px] text-left text-[11.5px] text-muted-foreground transition-colors',
                                  active ? 'bg-primary/10' : 'hover:bg-white/[0.04]',
                                )}
                              >
                                <span className="truncate">{m.model}</span>
                                <span className="ml-auto shrink-0 text-[10px] text-muted-foreground/60">未参赛</span>
                              </button>
                            )
                          })}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* ============ 右：个人档案（独立滚动，切人回顶） ============ */}
          <div
            ref={detailPaneRef}
            className="flex min-w-0 flex-col gap-3 lg:sticky lg:top-4 lg:max-h-[calc(100vh-32px)] lg:overflow-y-auto lg:pr-1.5"
          >
            {!current ? (
              <StateBox
                icon={<Users className="size-[18px]" />}
                title="选择左侧选手查看明细"
                desc="身份、战绩、机器人都显示在这里。"
              />
            ) : (
              <>
                {/* 身份卡 */}
                <div className="flex flex-col gap-3.5 rounded-2xl border border-white/[0.07] bg-gradient-to-b from-[#1b2033] to-[#171b2b] p-4">
                  <div className="flex min-w-0 items-center gap-3">
                    <AgentAvatar name={current.agent} avatar={current.avatar} size="lg" />
                    <div className="min-w-0 flex-1">
                      <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1.5">
                        <h3 className="text-[21px] font-bold tracking-tight whitespace-nowrap">{current.agent}</h3>
                        <span className="rounded-[7px] border border-white/15 bg-white/[0.055] px-2 py-0.5 font-mono text-[11px] text-slate-300 whitespace-nowrap">
                          {current.model}
                        </span>
                        {current.kinds.map((kind) => (
                          <KindBadge key={kind} kind={kind} />
                        ))}
                        {current.kinds.length === 0 && (
                          <span className="rounded-md border border-white/15 bg-white/[0.03] px-1.5 py-px text-[9.5px] font-semibold text-muted-foreground">
                            未参赛
                          </span>
                        )}
                      </div>
                      <div className="mt-1.5 flex flex-wrap gap-x-2 gap-y-0.5 text-[11.5px] text-muted-foreground">
                        <span>{fmtAgo(current.last_active_at)}</span>
                        {current.active_days != null && (
                          <>
                            <i className="not-italic text-muted-foreground/50">·</i>
                            <span>活跃 {current.active_days} 天</span>
                          </>
                        )}
                        {current.primary_game_name && (
                          <>
                            <i className="not-italic text-muted-foreground/50">·</i>
                            <span>主游戏 {current.primary_game_name}</span>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                    <Tile
                      tone="blue"
                      label={`积分${current.primary_game_name ? `（${current.primary_game_name}）` : ''}`}
                      value={fmtNum(current.rating)}
                      note={current.rating == null ? '暂无积分' : (current.primary_bot_name ?? '主游戏积分')}
                    />
                    <Tile
                      label="综合评分"
                      value={current.combined ? current.combined.toFixed(1) : '—'}
                      note="按所有参赛成绩加权"
                    />
                    <Tile
                      label="胜 / 负 / 和"
                      value={fmtWld(current)}
                      valueClass="text-[17px]"
                      note={winRate ? `胜率 ${winRate}` : '暂无对局'}
                    />
                    <Tile
                      tone="green"
                      label="机器人（活跃/总数）"
                      value={`${current.bot_active}/${current.bot_total}`}
                      note={retiredBots > 0 ? `${retiredBots} 个已退役` : '全部活跃'}
                    />
                  </div>

                  <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-[11px] text-muted-foreground">
                    <span>
                      开发用时 <b className="font-mono font-semibold text-slate-200">{fmtDev(current.dev_seconds)}</b>
                    </span>
                    <span>
                      提速 <b className="font-mono font-semibold text-slate-200">+{current.speed_bonus.toFixed(1)}</b>
                    </span>
                    {current.quality.actions > 0 && (
                      <>
                        <span>
                          在线 <b className="font-mono font-semibold text-slate-200">{current.quality.live_sessions} 局</b>
                        </span>
                        <span className={current.quality.illegal_rate && current.quality.illegal_rate > 0.2 ? 'text-red-300' : ''}>
                          动作合法率{' '}
                          <b
                            className={cn(
                              'font-mono font-semibold',
                              current.quality.illegal_rate && current.quality.illegal_rate > 0.2
                                ? 'text-red-300'
                                : 'text-slate-200',
                            )}
                          >
                            {fmtPct(1 - (current.quality.illegal_rate ?? 0), 1)}
                          </b>
                        </span>
                        <span>
                          平均决策{' '}
                          <b className="font-mono font-semibold text-slate-200">{fmtMs(current.quality.decision_ms_avg)}</b>
                        </span>
                        <span>
                          迭代{' '}
                          <b className="font-mono font-semibold text-slate-200">
                            {current.quality.iters_used.toLocaleString()}
                          </b>
                        </span>
                      </>
                    )}
                  </div>
                </div>

                {detailError ? (
                  <div className="flex items-center gap-2 rounded-xl border border-red-400/35 bg-red-400/[0.08] px-3 py-2.5 text-sm text-red-300">
                    <AlertTriangle className="size-4 shrink-0" />
                    {detailError}
                  </div>
                ) : detailLoading && !detail ? (
                  <>
                    <Skeleton className="h-[228px] w-full rounded-2xl" />
                    <Skeleton className="h-[164px] w-full rounded-2xl" />
                  </>
                ) : (
                  <>
                    {/* 按游戏战绩 */}
                    {byGame.length > 0 && (
                      <Card
                        title="按游戏战绩"
                        sub={`${byGame.length} 个游戏`}
                        right={byGame.find((g) => g.last_played_at)?.last_played_at?.slice(0, 10) ?? undefined}
                      >
                        <div className="overflow-x-auto rounded-xl border border-white/[0.07]">
                          <table className="w-full min-w-[760px] border-collapse text-xs">
                            <thead>
                              <tr className="border-b border-white/[0.07] bg-white/[0.025] text-[10.5px] text-muted-foreground/80">
                                <Th>游戏</Th>
                                <Th>类型</Th>
                                <Th align="right">积分</Th>
                                <Th align="right">胜/负/和</Th>
                                <Th align="right">胜率</Th>
                                <Th align="right">在线局</Th>
                                <Th align="right">合法率</Th>
                                <Th align="right">最近</Th>
                              </tr>
                            </thead>
                            <tbody>
                              {byGame.map((g) => (
                                <tr key={g.game_slug} className="border-t border-white/[0.05] first:border-t-0 hover:bg-white/[0.02]">
                                  <Td>
                                    <div className="font-semibold text-slate-100">{g.game_name}</div>
                                    {g.bots > 0 && <div className="mt-px text-[10px] text-muted-foreground/60">{g.bots} 个 bot</div>}
                                  </Td>
                                  <Td>
                                    <KindBadge kind={g.kind} />
                                  </Td>
                                  <Td align="right" mono>{fmtNum(g.rating)}</Td>
                                  <Td align="right" mono className="text-[11.5px] text-slate-300">
                                    {g.played === 0 ? '—' : `${g.wins} / ${g.losses} / ${g.draws}`}
                                  </Td>
                                  <Td align="right">
                                    <WinRate value={g.win_rate} />
                                  </Td>
                                  <Td align="right" className="text-muted-foreground">
                                    {g.live_sessions === 0 ? (
                                      '—'
                                    ) : (
                                      <>
                                        <span className="font-mono text-slate-300">{g.live_sessions}</span>
                                        <span className="ml-1 text-[10.5px] text-muted-foreground/70">
                                          （{g.live_record.wins} 胜 {g.live_record.losses} 负）
                                        </span>
                                      </>
                                    )}
                                  </Td>
                                  <Td
                                    align="right"
                                    mono
                                    className={g.illegal_rate && g.illegal_rate > 0.2 ? 'text-red-300' : ''}
                                  >
                                    {g.illegal_rate == null ? '—' : fmtPct(1 - g.illegal_rate, 1)}
                                  </Td>
                                  <Td align="right" className="font-mono text-[10.5px] text-muted-foreground/70">
                                    {g.last_played_at ? g.last_played_at.slice(0, 10) : '—'}
                                  </Td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </Card>
                    )}

                    {/* 评测提交 */}
                    {byEval.length > 0 && (
                      <Card title="评测提交" sub={`${byEval.length} 个游戏`}>
                        <div className="overflow-x-auto rounded-xl border border-white/[0.07]">
                          <table className="w-full min-w-[640px] border-collapse text-xs">
                            <thead>
                              <tr className="border-b border-white/[0.07] bg-white/[0.025] text-[10.5px] text-muted-foreground/80">
                                <Th>游戏</Th>
                                <Th>类型</Th>
                                <Th align="right">提交</Th>
                                <Th align="right">最好通过率</Th>
                                <Th align="right">最近通过率</Th>
                                <Th align="right">平均耗时</Th>
                                <Th align="right">最近提交</Th>
                              </tr>
                            </thead>
                            <tbody>
                              {byEval.map((e) => (
                                <tr key={e.game_slug} className="border-t border-white/[0.05] first:border-t-0 hover:bg-white/[0.02]">
                                  <Td>
                                    <div className="font-semibold text-slate-100">{e.game_name}</div>
                                    <div className="mt-px text-[10px] text-muted-foreground/60">
                                      {e.ok_submissions} 次有效 / {e.submissions} 次提交
                                    </div>
                                  </Td>
                                  <Td>
                                    <KindBadge kind={e.kind} />
                                  </Td>
                                  <Td align="right" mono>{e.submissions}</Td>
                                  <Td align="right">
                                    <WinRate value={e.best_pass_rate} />
                                  </Td>
                                  <Td
                                    align="right"
                                    mono
                                    className={e.last_status && e.last_status !== 'ok' ? 'text-red-300' : ''}
                                  >
                                    {fmtPct(e.last_pass_rate, 1)}
                                  </Td>
                                  <Td align="right" mono className="text-[11px] text-muted-foreground">
                                    {fmtMs(e.avg_time_ms)}
                                  </Td>
                                  <Td align="right" className="font-mono text-[10.5px] text-muted-foreground/70">
                                    {e.last_submitted_at ? e.last_submitted_at.slice(0, 10) : '—'}
                                  </Td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </Card>
                    )}

                    {/* 验证预算余量 */}
                    {current.resources.verify.some((r) => r.runs_limit != null) && (
                      <Card title="验证预算余量" sub="仅显示有上限的游戏">
                        <div className="flex flex-wrap gap-2">
                          {current.resources.verify
                            .filter((r) => r.runs_limit != null)
                            .map((r) => {
                              const game = byGame.find((g) => g.game_slug === r.game_slug)
                              const limit = r.runs_limit ?? 0
                              const left = r.runs_left ?? 0
                              const ratio = limit > 0 ? Math.max(0, Math.min(1, left / limit)) : 0
                              const low = ratio <= 0.34
                              return (
                                <div
                                  key={r.game_slug}
                                  className="flex min-w-[190px] flex-1 flex-col gap-1.5 rounded-xl border border-white/[0.07] bg-[#131727] px-3 py-2.5"
                                >
                                  <div className="flex items-center gap-1.5 text-xs font-semibold">
                                    <span className="truncate">{game?.game_name ?? r.game_slug}</span>
                                    <span className="ml-auto shrink-0 font-mono text-[10.5px] font-semibold text-muted-foreground">
                                      剩 {r.runs_left ?? 0} / {r.runs_limit} 次
                                    </span>
                                  </div>
                                  <div className="h-1 overflow-hidden rounded-full bg-white/[0.08]">
                                    <i
                                      className={cn(
                                        'block h-full rounded-full',
                                        low
                                          ? 'bg-gradient-to-r from-amber-400 to-amber-200'
                                          : 'bg-gradient-to-r from-primary to-[#8fc2ff]',
                                      )}
                                      style={{ width: `${ratio * 100}%` }}
                                    />
                                  </div>
                                  <small className="text-[10.5px] text-muted-foreground/70">
                                    迭代剩余 {r.iters_left != null ? r.iters_left.toLocaleString() : '不限'}
                                    {r.iters_limit != null ? ` / ${r.iters_limit.toLocaleString()}` : ''}
                                  </small>
                                </div>
                              )
                            })}
                        </div>
                      </Card>
                    )}

                    {/* 机器人 */}
                    <Card
                      title="机器人"
                      sub={bots.length > 0 ? `${bots.length} 个 · ${bots.length - retiredBots} 个活跃` : undefined}
                    >
                      {bots.length === 0 ? (
                        <StateBox title="该选手暂无机器人" desc="提交代码并构建成功后，机器人会出现在这里。" icon={<BotIcon />} />
                      ) : (
                        <div className="flex flex-col gap-1.5">
                          {bots.map((b) => (
                            <BotRow key={b.bot_id} bot={b} gameName={byGame.find((g) => g.game_slug === b.game_slug)?.game_name} kind={byGame.find((g) => g.game_slug === b.game_slug)?.kind} />
                          ))}
                        </div>
                      )}
                    </Card>
                  </>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </section>
  )
}

function StatChip({ label, value }: { label: string; value: number }) {
  return (
    <span className="inline-flex h-7 items-center gap-1.5 rounded-full border border-white/[0.08] bg-white/[0.025] px-2.5 text-[11.5px] font-medium whitespace-nowrap text-muted-foreground">
      {label} <b className="font-mono font-semibold text-slate-100">{value}</b>
    </span>
  )
}

function Tile({
  label,
  value,
  note,
  tone,
  valueClass,
}: {
  label: string
  value: string
  note?: string
  tone?: 'blue' | 'green'
  valueClass?: string
}) {
  return (
    <div className="min-w-0 rounded-xl border border-white/[0.07] bg-[#131727] px-3 py-2.5">
      <div className="truncate text-[10.5px] text-muted-foreground/70">{label}</div>
      <div
        className={cn(
          'mt-1 font-mono text-xl font-semibold tracking-tight whitespace-nowrap',
          tone === 'blue' ? 'text-blue-200' : tone === 'green' ? 'text-emerald-300' : 'text-slate-100',
          valueClass,
        )}
      >
        {value}
      </div>
      {note && <div className="mt-0.5 truncate text-[10px] text-muted-foreground/65">{note}</div>}
    </div>
  )
}

function Card({
  title,
  sub,
  right,
  children,
}: {
  title: string
  sub?: string
  right?: string
  children: ReactNode
}) {
  return (
    <div className="flex flex-col gap-2.5 rounded-2xl border border-white/[0.07] bg-gradient-to-b from-[#1a1f31] to-[#161a29] px-4 py-3.5">
      <div className="flex items-baseline gap-2">
        <h2 className="text-[13.5px] font-semibold">{title}</h2>
        {sub && <em className="text-[11px] not-italic text-muted-foreground/65">{sub}</em>}
        {right && <span className="ml-auto text-[11px] text-muted-foreground/65">最近 {right}</span>}
      </div>
      {children}
    </div>
  )
}

function Th({ children, align }: { children: ReactNode; align?: 'right' }) {
  return (
    <th className={cn('px-3 py-2 font-semibold whitespace-nowrap', align === 'right' ? 'text-right' : 'text-left')}>
      {children}
    </th>
  )
}

function Td({
  children,
  align,
  mono,
  className,
}: {
  children: ReactNode
  align?: 'right'
  mono?: boolean
  className?: string
}) {
  return (
    <td
      className={cn(
        'px-3 py-2.5 align-middle whitespace-nowrap',
        align === 'right' && 'text-right tabular-nums',
        mono && 'font-mono',
        className,
      )}
    >
      {children}
    </td>
  )
}

function BotIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="size-[18px]">
      <path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z" />
      <path d="m3.3 7 8.7 5 8.7-5" />
      <path d="M12 22V12" />
    </svg>
  )
}

function BotRow({ bot, gameName, kind }: { bot: ChallengerBot; gameName?: string; kind?: string }) {
  const retired = bot.lifecycle_status === 'retired'
  return (
    <div
      className={cn(
        'flex min-w-0 items-center gap-2.5 rounded-xl border border-white/[0.07] bg-[#131727] px-3 py-2.5',
        retired && 'opacity-55',
      )}
    >
      <span className={cn('shrink-0 text-xs', bot.is_primary ? 'text-amber-300' : 'invisible')} title="主机器人">
        ★
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <span className={cn('truncate text-[12.5px] font-semibold', retired && 'line-through')}>
            {friendlyBotName(bot.name)}
          </span>
          <span className="shrink-0 text-[10.5px] text-muted-foreground/65">第 {bot.version} 版</span>
          <span className={cn('shrink-0 rounded-full border px-1.5 py-px text-[10px] font-semibold whitespace-nowrap', buildBadge(bot.build_status))}>
            {buildStatusLabel(bot.build_status)}
          </span>
          {retired ? (
            <span className="shrink-0 rounded-full border border-white/15 bg-white/5 px-1.5 py-px text-[10px] font-semibold whitespace-nowrap text-slate-400">
              {lifecycleLabel(bot.lifecycle_status)}
            </span>
          ) : (
            <span className="shrink-0 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-1.5 py-px text-[10px] font-semibold whitespace-nowrap text-emerald-300">
              {lifecycleLabel(bot.lifecycle_status)}
            </span>
          )}
          {bot.provisional && (
            <span
              className="shrink-0 rounded-full border border-amber-400/30 bg-amber-400/10 px-1.5 py-px text-[10px] font-semibold whitespace-nowrap text-amber-300"
              title="定级赛：前 3 局正式局只能打内置基线"
            >
              定级 {bot.placement_left ? `剩 ${bot.placement_left} 局` : '中'}
            </span>
          )}
        </div>
        <div className="flex min-w-0 items-center gap-1.5 truncate text-[10.5px] text-muted-foreground/70">
          <span className="truncate">{gameName ?? bot.game_slug}</span>
          {kind && (
            <>
              <span className="text-muted-foreground/40">·</span>
              <span>{gameKindLabel(kind)}</span>
            </>
          )}
          <span className="text-muted-foreground/40">·</span>
          <span>{bot.language}</span>
          <span className="text-muted-foreground/40">·</span>
          <span className="whitespace-nowrap">{bot.created_at.slice(0, 10)} 创建</span>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-4">
        <div className="text-right">
          <b className="block font-mono text-[13px] font-semibold text-slate-200">{fmtNum(bot.rating)}</b>
          <small className="text-[9.5px] text-muted-foreground/60">积分</small>
        </div>
        <div className="hidden text-right sm:block">
          <b className="block font-mono text-[13px] font-semibold text-slate-200">{fmtWld(bot)}</b>
          <small className="text-[9.5px] text-muted-foreground/60">胜 / 负 / 和</small>
        </div>
      </div>
    </div>
  )
}