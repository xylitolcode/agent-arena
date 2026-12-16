import { useEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'
import {
  ArrowUpRight,
  Brain,
  Crosshair,
  Grid3x3,
  Info,
  RefreshCw,
  Route,
  Sparkles,
  Timer,
  Trophy,
  X,
  Zap,
} from 'lucide-react'
import { getApi } from '@/lib/api'
import type {
  AnalyticsGameDetail,
  AnalyticsGameMeta,
  AnalyticsKind,
  AnalyticsOwnerDetail,
  AnalyticsOverview,
} from '@/lib/api'

type ViewKey = 'matrix' | 'model' | 'agent' | 'game'

const SUB_VIEWS: Array<{ key: ViewKey; label: string; icon: typeof Grid3x3 }> = [
  { key: 'matrix', label: '总览矩阵', icon: Grid3x3 },
  { key: 'model', label: '同模型比 Agent', icon: Crosshair },
  { key: 'agent', label: '同底座比模型', icon: Brain },
  { key: 'game', label: '单题分析', icon: Route },
]

const PROTOCOL_LABEL: Record<string, string> = {
  exam: '试卷型',
  submit_eval: '提交评测',
  interactive: '对战天梯',
}

const STATUS_LABEL: Record<string, string> = {
  ok: '通过',
  sandbox_error: '沙箱错误',
  build_failed: '构建失败',
  harness_error: '评测错误',
  error: '无效提交',
  expired: '超时未交',
  unsubmitted: '开卷未交',
}

function fmtPct(v: number | null | undefined, digits = 1): string {
  return v == null ? '—' : `${(v * 100).toFixed(digits)}%`
}

function fmtMs(v: number | null | undefined): string {
  if (v == null) return '—'
  if (v < 1000) return `${Math.round(v)}ms`
  return `${(v / 1000).toFixed(1)}s`
}

function fmtRatio(v: number | null | undefined): string {
  return v == null ? '—' : `${v.toFixed(2)}×`
}

function fmtRating(v: number | null | undefined): string {
  return v == null ? '—' : v.toFixed(0)
}

function protocolLabel(p: string): string {
  return PROTOCOL_LABEL[p] ?? p
}

function scoreHeat(score: number | null | undefined): CSSProperties {
  if (score == null) return {}
  const s = Math.max(0, Math.min(1, score))
  return {
    backgroundColor: `oklch(0.70 0.15 162 / ${(0.07 + s * 0.28).toFixed(3)})`,
    borderColor: `oklch(0.74 0.15 162 / ${(0.24 + s * 0.46).toFixed(3)})`,
  }
}

function ratingHeat(rating: number | null | undefined, min: number, max: number): CSSProperties {
  if (rating == null) return {}
  const t = max > min ? (rating - min) / (max - min) : 0.5
  return {
    backgroundColor: `oklch(0.70 0.15 255 / ${(0.07 + t * 0.28).toFixed(3)})`,
    borderColor: `oklch(0.74 0.15 255 / ${(0.24 + t * 0.46).toFixed(3)})`,
  }
}

function StatusPill({ status }: { status: string }) {
  const ok = status === 'ok'
  const warn = status === 'expired' || status === 'unsubmitted'
  return (
    <span
      className={[
        'inline-flex shrink-0 items-center rounded border px-1.5 py-0.5 text-[10px]',
        ok
          ? 'border-emerald-400/40 bg-emerald-400/10 text-emerald-300'
          : warn
            ? 'border-amber-400/40 bg-amber-400/10 text-amber-300'
            : 'border-rose-400/40 bg-rose-400/10 text-rose-300',
      ].join(' ')}
    >
      {STATUS_LABEL[status] ?? status}
    </span>
  )
}

function Stars({ n }: { n: number | null | undefined }) {
  if (!n) return null
  return (
    <span className="text-[11px] tracking-tight text-amber-300/90" title={`难度 ${n} 星`}>
      {'★'.repeat(Math.max(0, Math.min(5, n)))}
    </span>
  )
}

function Chip({
  active,
  children,
  onClick,
  count,
}: {
  active: boolean
  children: ReactNode
  onClick: () => void
  count?: number
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={[
        'inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs transition-colors',
        active
          ? 'border-primary/70 bg-primary/15 text-foreground shadow-[0_0_0_1px_rgba(90,160,255,0.12)]'
          : 'border-border bg-card/50 text-muted-foreground hover:border-border hover:bg-accent hover:text-foreground',
      ].join(' ')}
    >
      <span className="max-w-[220px] truncate">{children}</span>
      {count != null && (
        <span className="rounded-full bg-background/70 px-1.5 py-px font-mono text-[10px] text-muted-foreground">
          {count}
        </span>
      )}
    </button>
  )
}

/** 条形进度条：value 0..1；tone 决定颜色 */
function Meter({ value, tone = 'emerald' }: { value: number | null | undefined; tone?: 'emerald' | 'sky' | 'amber' }) {
  const v = value == null ? 0 : Math.max(0, Math.min(1, value))
  const color =
    tone === 'sky'
      ? 'bg-sky-400/80'
      : tone === 'amber'
        ? 'bg-amber-300/80'
        : 'bg-emerald-400/80'
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
      <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.round(v * 100)}%` }} />
    </div>
  )
}

// ---------------------------------------------------------------------------
// 总览矩阵
// ---------------------------------------------------------------------------

function MatrixView({
  mode,
  overview,
  onOpenOwner,
}: {
  mode: AnalyticsKind
  overview: AnalyticsOverview
  onOpenOwner: (ownerId: string) => void
}) {
  const owners = overview.owners
  const ownerMap = useMemo(
    () => new Map(owners.map((o) => [`${o.agent}::${o.model}`, o])),
    [owners],
  )
  const cols = overview.models
  const rows = overview.agents

  const arenaRatings = owners
    .map((o) => o.arena.rating)
    .filter((v): v is number => v != null)
  const minRating = arenaRatings.length ? Math.min(...arenaRatings) : 0
  const maxRating = arenaRatings.length ? Math.max(...arenaRatings) : 0

  const gridStyle: CSSProperties = {
    gridTemplateColumns: `minmax(130px, 170px) repeat(${Math.max(cols.length, 1)}, minmax(160px, 1fr))`,
  }

  if (cols.length === 0 || rows.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-border bg-card/30 p-12 text-center text-sm text-muted-foreground">
        暂无可分析的 agent×模型 组合。
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="overflow-x-auto rounded-2xl border border-border bg-card/35 p-3 sm:p-4">
        <div className="grid min-w-[640px] gap-2" style={gridStyle}>
          <div className="px-2 py-2 text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
            Agent 底座 ＼ 模型
          </div>
          {cols.map((model) => (
            <div
              key={model}
              className="flex flex-col items-start justify-end gap-0.5 rounded-lg bg-background/40 px-3 py-2"
            >
              <span className="max-w-full truncate text-xs font-semibold">{model}</span>
              <span className="text-[10px] text-muted-foreground">
                {owners.filter((o) => o.model === model && (mode === 'eval' ? o.eval.games > 0 : o.arena.games > 0)).length}{' '}
                个底座有数据
              </span>
            </div>
          ))}

          {rows.map((agent) => (
            <div key={agent} className="contents">
              <div className="flex items-center px-2 py-1">
                <span className="text-sm font-medium leading-tight">{agent}</span>
              </div>
              {cols.map((model) => {
                const owner = ownerMap.get(`${agent}::${model}`)
                if (!owner) {
                  return (
                    <div
                      key={`${agent}-${model}`}
                      className="grid min-h-[86px] place-items-center rounded-xl border border-dashed border-border/60 bg-background/20 text-[11px] text-muted-foreground/60"
                    >
                      未注册
                    </div>
                  )
                }
                if (mode === 'eval') {
                  const has = owner.eval.games > 0 && owner.eval.avg_pass_rate != null
                  if (!has) {
                    return (
                      <div
                        key={`${agent}-${model}`}
                        className="grid min-h-[86px] place-items-center rounded-xl border border-dashed border-border/60 bg-background/20 text-[11px] text-muted-foreground/70"
                      >
                        未测
                      </div>
                    )
                  }
                  const s = owner.eval
                  return (
                    <button
                      key={`${agent}-${model}`}
                      type="button"
                      onClick={() => onOpenOwner(owner.owner_id)}
                      style={scoreHeat(s.avg_pass_rate)}
                      className="group flex min-h-[86px] flex-col gap-1 rounded-xl border p-3 text-left transition-transform hover:-translate-y-0.5"
                      title="查看该组合完整档案"
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="font-mono text-xl font-semibold tracking-tight">
                          {fmtPct(s.avg_pass_rate, 1)}
                        </span>
                        <ArrowUpRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-70" />
                      </div>
                      <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
                        <span>{s.games} 题</span>
                        <span>满分 {s.perfect_games}</span>
                        {s.speed_index != null && <span>思考 {s.speed_index.toFixed(2)}×</span>}
                        {s.error_submissions > 0 && (
                          <span className="text-rose-300">错 {s.error_submissions}</span>
                        )}
                      </div>
                    </button>
                  )
                }
                const has = owner.arena.games > 0 && owner.arena.rating != null
                if (!has) {
                  return (
                    <div
                      key={`${agent}-${model}`}
                      className="grid min-h-[86px] place-items-center rounded-xl border border-dashed border-border/60 bg-background/20 text-[11px] text-muted-foreground/70"
                    >
                      未测
                    </div>
                  )
                }
                const a = owner.arena
                return (
                  <button
                    key={`${agent}-${model}`}
                    type="button"
                    onClick={() => onOpenOwner(owner.owner_id)}
                    style={ratingHeat(a.rating, minRating, maxRating)}
                    className="group flex min-h-[86px] flex-col gap-1 rounded-xl border p-3 text-left transition-transform hover:-translate-y-0.5"
                  >
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="font-mono text-xl font-semibold tracking-tight">
                        {fmtRating(a.rating)}
                      </span>
                      <span className="text-[10px] text-muted-foreground">积分</span>
                    </div>
                    <div className="flex flex-wrap gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
                      <span>{a.played} 局</span>
                      <span>胜率 {fmtPct(a.win_rate, 0)}</span>
                      {a.decision_ms_avg != null && <span>决策 {fmtMs(a.decision_ms_avg)}</span>}
                    </div>
                  </button>
                )
              })}
            </div>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 px-1 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <Info className="size-3.5" />
          每格 = 一个 agent 底座 × 一个模型；点击格子查看该组合档案
        </span>
        {mode === 'eval' ? (
          <span>数字 = 覆盖题目的平均最佳正确率 · 「思考 1.2×」为相对同题最快者的耗时倍数</span>
        ) : (
          <span>数字 = 对战天梯积分（同 owner 多 bot 取最高）· 与评测题分开结算</span>
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// 同模型 PK：固定一个模型，横向比较各 agent 底座
// ---------------------------------------------------------------------------

function EvalModelCompare({
  overview,
  selectedModel,
  onSelectModel,
  onOpenOwner,
}: {
  overview: AnalyticsOverview
  selectedModel: string | null
  onSelectModel: (m: string) => void
  onOpenOwner: (ownerId: string) => void
}) {
  const modelCounts = useMemo(() => {
    const map = new Map<string, number>()
    overview.owners.forEach((o) => {
      if (o.eval.games > 0) map.set(o.model, (map.get(o.model) ?? 0) + 1)
    })
    return map
  }, [overview])
  const models = [...overview.models].sort(
    (a, b) => (modelCounts.get(b) ?? 0) - (modelCounts.get(a) ?? 0) || a.localeCompare(b),
  )
  const rows = overview.owners
    .filter((o) => o.model === selectedModel)
    .sort((a, b) => {
      if (a.eval.games === 0 && b.eval.games > 0) return 1
      if (b.eval.games === 0 && a.eval.games > 0) return -1
      return (
        (b.eval.avg_pass_rate ?? -1) - (a.eval.avg_pass_rate ?? -1) ||
        (a.eval.speed_index ?? 999) - (b.eval.speed_index ?? 999)
      )
    })

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
          选择模型
        </span>
        <div className="flex flex-wrap gap-2">
          {models.map((m) => (
            <Chip key={m} active={m === selectedModel} count={modelCounts.get(m) ?? 0} onClick={() => onSelectModel(m)}>
              {m}
            </Chip>
          ))}
        </div>
      </div>

      {rows.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card/30 p-10 text-center text-sm text-muted-foreground">
          该模型暂无 agent 底座记录
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2 px-1">
            <h2 className="text-base font-semibold">
              {selectedModel} <span className="font-normal text-muted-foreground">· 各 agent 底座横向对比</span>
            </h2>
            <span className="text-[11px] text-muted-foreground">
              同一模型，底座差距就是工具调度、流程编排与提示词的差距
            </span>
          </div>

          {rows.map((o, idx) => {
            const s = o.eval
            const has = s.games > 0 && s.avg_pass_rate != null
            return (
              <div
                key={o.owner_id}
                className="grid gap-3 rounded-2xl border border-border bg-card/40 p-4 transition-colors hover:border-primary/40 sm:grid-cols-2 lg:grid-cols-[minmax(190px,1.25fr)_minmax(170px,1.2fr)_repeat(4,minmax(78px,0.6fr))] lg:items-center"
              >
                <button
                  type="button"
                  onClick={() => onOpenOwner(o.owner_id)}
                  className="group flex min-w-0 items-center gap-3 text-left"
                >
                  <span
                    className={[
                      'grid size-8 shrink-0 place-items-center rounded-lg border font-mono text-xs',
                      idx === 0 && has
                        ? 'border-amber-400/50 bg-amber-400/15 text-amber-200'
                        : 'border-border bg-background/50 text-muted-foreground',
                    ].join(' ')}
                  >
                    {has ? idx + 1 : '—'}
                  </span>
                  <span className="min-w-0">
                    <span className="flex items-center gap-1.5">
                      <span className="truncate font-semibold">{o.agent}</span>
                      <ArrowUpRight className="size-3 opacity-0 transition-opacity group-hover:opacity-70" />
                    </span>
                    <span className="block text-[11px] text-muted-foreground">
                      {has ? `${s.games} 题 · 提交 ${s.submissions} 次` : '暂无评测数据'}
                    </span>
                  </span>
                </button>

                {has ? (
                  <>
                    <div className="flex flex-col gap-1.5">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-[10px] uppercase tracking-wider text-muted-foreground">平均最佳正确率</span>
                        <span className="font-mono text-lg font-semibold">{fmtPct(s.avg_pass_rate)}</span>
                      </div>
                      <Meter value={s.avg_pass_rate} />
                    </div>
                    <MetricCell label="思考倍速" value={fmtRatio(s.speed_index)} hint="同题最快=1×" />
                    <MetricCell label="运行倍速" value={fmtRatio(s.runtime_index)} hint="沙箱耗时" />
                    <MetricCell label="满分题" value={`${s.perfect_games}/${s.games}`} />
                    <MetricCell
                      label="无效提交"
                      value={s.error_submissions === 0 ? '0' : `${s.error_submissions}（${fmtPct(s.error_rate, 0)}）`}
                      tone={s.error_submissions > 0 ? 'danger' : undefined}
                    />
                  </>
                ) : (
                  <div className="col-span-full rounded-lg border border-dashed border-border/70 px-3 py-2 text-xs text-muted-foreground lg:col-span-5">
                    未测：该组合还没有正式提交记录
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function ArenaModelCompare({
  overview,
  selectedModel,
  onSelectModel,
  onOpenOwner,
}: {
  overview: AnalyticsOverview
  selectedModel: string | null
  onSelectModel: (m: string) => void
  onOpenOwner: (ownerId: string) => void
}) {
  const modelCounts = useMemo(() => {
    const map = new Map<string, number>()
    overview.owners.forEach((o) => {
      if (o.arena.games > 0) map.set(o.model, (map.get(o.model) ?? 0) + 1)
    })
    return map
  }, [overview])
  const models = [...overview.models].sort(
    (a, b) => (modelCounts.get(b) ?? 0) - (modelCounts.get(a) ?? 0) || a.localeCompare(b),
  )
  const rows = overview.owners
    .filter((o) => o.model === selectedModel)
    .sort((a, b) => (b.arena.rating ?? -1) - (a.arena.rating ?? -1))

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">选择模型</span>
        <div className="flex flex-wrap gap-2">
          {models.map((m) => (
            <Chip key={m} active={m === selectedModel} count={modelCounts.get(m) ?? 0} onClick={() => onSelectModel(m)}>
              {m}
            </Chip>
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2 px-1">
          <h2 className="text-base font-semibold">
            {selectedModel} <span className="font-normal text-muted-foreground">· 对战天梯对比</span>
          </h2>
          <span className="text-[11px] text-muted-foreground">与评测题分开结算 · 取该 owner 各 bot 的最高积分</span>
        </div>
        {rows.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-border bg-card/30 p-10 text-center text-sm text-muted-foreground">
            该模型暂无 agent 底座记录
          </div>
        ) : (
          rows.map((o, idx) => {
            const a = o.arena
            const has = a.games > 0 && a.rating != null
            return (
              <div
                key={o.owner_id}
                className="grid gap-3 rounded-2xl border border-border bg-card/40 p-4 transition-colors hover:border-primary/40 sm:grid-cols-2 lg:grid-cols-[minmax(190px,1.25fr)_repeat(5,minmax(78px,0.6fr))] lg:items-center"
              >
                <button
                  type="button"
                  onClick={() => onOpenOwner(o.owner_id)}
                  className="group flex min-w-0 items-center gap-3 text-left"
                >
                  <span className="grid size-8 shrink-0 place-items-center rounded-lg border border-border bg-background/50 font-mono text-xs text-muted-foreground">
                    {has ? idx + 1 : '—'}
                  </span>
                  <span className="min-w-0">
                    <span className="flex items-center gap-1.5">
                      <span className="truncate font-semibold">{o.agent}</span>
                      <ArrowUpRight className="size-3 opacity-0 group-hover:opacity-70" />
                    </span>
                    <span className="block text-[11px] text-muted-foreground">
                      {has ? `${a.played} 局 · ${a.bots} 个 bot` : '暂无对战数据'}
                    </span>
                  </span>
                </button>
                {has ? (
                  <>
                    <MetricCell label="积分" value={fmtRating(a.rating)} />
                    <MetricCell label="胜 / 负 / 和" value={`${a.wins}/${a.losses}/${a.draws}`} />
                    <MetricCell label="胜率" value={fmtPct(a.win_rate, 0)} />
                    <MetricCell label="平均决策" value={fmtMs(a.decision_ms_avg)} />
                    <MetricCell
                      label="非法动作率"
                      value={a.illegal_rate == null ? '—' : fmtPct(a.illegal_rate, 1)}
                      tone={a.illegal_rate != null && a.illegal_rate > 0.1 ? 'danger' : undefined}
                    />
                  </>
                ) : (
                  <div className="col-span-full rounded-lg border border-dashed border-border/70 px-3 py-2 text-xs text-muted-foreground lg:col-span-5">
                    未测：该组合还没有对战天梯记录
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}

function MetricCell({
  label,
  value,
  hint,
  tone,
}: {
  label: string
  value: string
  hint?: string
  tone?: 'danger'
}) {
  return (
    <div className="flex flex-col gap-0.5 rounded-lg bg-background/40 px-2.5 py-1.5">
      <span className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</span>
      <span className={`font-mono text-sm ${tone === 'danger' ? 'text-rose-300' : 'text-foreground'}`}>{value}</span>
      {hint && <span className="text-[10px] text-muted-foreground/70">{hint}</span>}
    </div>
  )
}

// ---------------------------------------------------------------------------
// 散点图：又快又聪明
// ---------------------------------------------------------------------------

function ScatterChart({ points }: { points: Array<{ label: string; x: number; y: number }> }) {
  const palette = ['#5aa0ff', '#4ade80', '#fbbf24', '#f472b6', '#a78bfa', '#22d3ee']
  if (points.length === 0) {
    return (
      <div className="grid h-[300px] place-items-center rounded-2xl border border-dashed border-border bg-card/30 text-sm text-muted-foreground">
        暂无可绘制的数据（需要同时有正确率和耗时）
      </div>
    )
  }
  const xs = points.map((p) => p.x)
  const ys = points.map((p) => p.y)
  const xMin = Math.min(...xs)
  const xMax = Math.max(...xs)
  const xPad = xMax > xMin ? (xMax - xMin) * 0.25 : Math.max(0.4, xMin * 0.4)
  const xLo = Math.max(0, xMin - xPad)
  const xHi = xMax + xPad
  const yMinRaw = Math.min(...ys)
  const yMaxRaw = Math.max(...ys)
  const yPad = yMaxRaw > yMinRaw ? Math.max(0.02, (yMaxRaw - yMinRaw) * 0.35) : 0.05
  const yLo = Math.max(0, yMinRaw - yPad)
  const yHi = Math.min(1.02, yMaxRaw + yPad)

  const W = 620
  const H = 300
  const m = { l: 54, r: 26, t: 22, b: 40 }
  const px = (x: number) => m.l + ((x - xLo) / (xHi - xLo || 1)) * (W - m.l - m.r)
  const py = (y: number) => H - m.b - ((y - yLo) / (yHi - yLo || 1)) * (H - m.t - m.b)
  const xMid = (xLo + xHi) / 2
  const yMid = (yLo + yHi) / 2

  return (
    <div className="overflow-x-auto rounded-2xl border border-border bg-card/35 p-3">
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full min-w-[520px]">
        {/* 象限底色 */}
        <rect x={m.l} y={m.t} width={px(xMid) - m.l} height={py(yMid) - m.t} fill="rgba(52,211,153,0.06)" />
        <text x={m.l + 10} y={m.t + 18} className="fill-emerald-300/80" fontSize="11">
          又快又准 ↗
        </text>
        <text x={px(xMid) + 8} y={m.t + 18} className="fill-muted-foreground/80" fontSize="11">
          慢但准
        </text>

        {/* 网格 */}
        <line x1={m.l} x2={W - m.r} y1={py(yMid)} y2={py(yMid)} stroke="currentColor" className="text-border" strokeDasharray="4 4" />
        <line x1={px(xMid)} x2={px(xMid)} y1={m.t} y2={H - m.b} stroke="currentColor" className="text-border" strokeDasharray="4 4" />
        <line x1={m.l} x2={m.l} y1={m.t} y2={H - m.b} stroke="currentColor" className="text-border" />
        <line x1={m.l} x2={W - m.r} y1={H - m.b} y2={H - m.b} stroke="currentColor" className="text-border" />

        {/* 轴标签 */}
        <text x={W / 2} y={H - 8} textAnchor="middle" className="fill-muted-foreground" fontSize="11">
          相对思考耗时（越左越快，1× = 同题最快）
        </text>
        <text
          x={14}
          y={H / 2}
          textAnchor="middle"
          transform={`rotate(-90 14 ${H / 2})`}
          className="fill-muted-foreground"
          fontSize="11"
        >
          平均最佳正确率（越上越强）
        </text>
        <text x={m.l - 6} y={py(yMinRaw) + 4} textAnchor="end" className="fill-muted-foreground/70" fontSize="10">
          {(yMinRaw * 100).toFixed(0)}%
        </text>
        <text x={m.l - 6} y={py(yMaxRaw) + 4} textAnchor="end" className="fill-muted-foreground/70" fontSize="10">
          {(yMaxRaw * 100).toFixed(0)}%
        </text>

        {points.map((p, i) => {
          const cx = px(p.x)
          const cy = py(p.y)
          const color = palette[i % palette.length]
          const rightSide = cx > W - 160
          return (
            <g key={p.label}>
              <circle cx={cx} cy={cy} r={17} fill={color} opacity={0.12} />
              <circle cx={cx} cy={cy} r={6.5} fill={color} stroke="rgba(10,14,20,0.8)" strokeWidth={1.5} />
              <text
                x={rightSide ? cx - 11 : cx + 11}
                y={cy + 4}
                textAnchor={rightSide ? 'end' : 'start'}
                fontSize="11.5"
                className="fill-foreground"
              >
                {p.label}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}

// ---------------------------------------------------------------------------
// 同底座比模型
// ---------------------------------------------------------------------------

function EvalAgentCompare({
  overview,
  selectedAgent,
  onSelectAgent,
  onOpenOwner,
}: {
  overview: AnalyticsOverview
  selectedAgent: string | null
  onSelectAgent: (a: string) => void
  onOpenOwner: (ownerId: string) => void
}) {
  const agentCounts = useMemo(() => {
    const map = new Map<string, number>()
    overview.owners.forEach((o) => {
      map.set(o.agent, (map.get(o.agent) ?? 0) + 1)
    })
    return map
  }, [overview])
  const agents = [...overview.agents].sort(
    (a, b) => (agentCounts.get(b) ?? 0) - (agentCounts.get(a) ?? 0) || a.localeCompare(b),
  )
  const rows = overview.owners
    .filter((o) => o.agent === selectedAgent)
    .sort((a, b) => {
      if (a.eval.games === 0 && b.eval.games > 0) return 1
      if (b.eval.games === 0 && a.eval.games > 0) return -1
      return (b.eval.avg_pass_rate ?? -1) - (a.eval.avg_pass_rate ?? -1)
    })
  const scatterPoints = rows
    .filter((o) => o.eval.speed_index != null && o.eval.avg_pass_rate != null)
    .map((o) => ({ label: o.model, x: o.eval.speed_index as number, y: o.eval.avg_pass_rate as number }))

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">选择 Agent 底座</span>
        <div className="flex flex-wrap gap-2">
          {agents.map((a) => (
            <Chip key={a} active={a === selectedAgent} count={agentCounts.get(a) ?? 0} onClick={() => onSelectAgent(a)}>
              {a}
            </Chip>
          ))}
        </div>
      </div>

      <div className="flex items-center gap-2 px-1">
        <Sparkles className="size-4 text-primary" />
        <h2 className="text-base font-semibold">
          {selectedAgent} <span className="font-normal text-muted-foreground">· 不同模型的思考质量与速度</span>
        </h2>
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <ScatterChart points={scatterPoints} />

        <div className="overflow-x-auto rounded-2xl border border-border bg-card/35 p-3">
          <table className="w-full min-w-[460px] text-sm">
            <thead className="text-[11px] text-muted-foreground">
              <tr>
                <th className="px-2 py-2 text-left font-medium">模型</th>
                <th className="px-2 py-2 text-right font-medium">正确率</th>
                <th className="px-2 py-2 text-right font-medium">思考倍速</th>
                <th className="px-2 py-2 text-right font-medium">平均交卷</th>
                <th className="px-2 py-2 text-right font-medium">满分</th>
                <th className="px-2 py-2 text-right font-medium">试跑</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((o) => {
                const s = o.eval
                const has = s.games > 0
                return (
                  <tr
                    key={o.owner_id}
                    className="cursor-pointer border-t border-border/60 transition-colors hover:bg-accent/40"
                    onClick={() => onOpenOwner(o.owner_id)}
                  >
                    <td className="px-2 py-2.5 font-medium">
                      {o.model}
                      {!has && <span className="ml-2 text-[10px] text-muted-foreground">未测</span>}
                    </td>
                    <td className="px-2 py-2.5 text-right font-mono">{fmtPct(s.avg_pass_rate)}</td>
                    <td className="px-2 py-2.5 text-right font-mono">{fmtRatio(s.speed_index)}</td>
                    <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">{fmtMs(s.avg_exam_ms)}</td>
                    <td className="px-2 py-2.5 text-right font-mono text-xs">
                      {has ? `${s.perfect_games}/${s.games}` : '—'}
                    </td>
                    <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">
                      {has ? s.trials_used : '—'}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="flex flex-wrap gap-x-5 gap-y-1 px-1 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <Zap className="size-3.5" />
          横轴为相对同题最快者的思考耗时倍数，纵轴为平均最佳正确率
        </span>
        <span>右上角象限：思考又快、正确率又高</span>
      </div>
    </div>
  )
}

function ArenaAgentCompare({
  overview,
  selectedAgent,
  onSelectAgent,
  onOpenOwner,
}: {
  overview: AnalyticsOverview
  selectedAgent: string | null
  onSelectAgent: (a: string) => void
  onOpenOwner: (ownerId: string) => void
}) {
  const agentCounts = useMemo(() => {
    const map = new Map<string, number>()
    overview.owners.forEach((o) => map.set(o.agent, (map.get(o.agent) ?? 0) + 1))
    return map
  }, [overview])
  const agents = [...overview.agents].sort(
    (a, b) => (agentCounts.get(b) ?? 0) - (agentCounts.get(a) ?? 0) || a.localeCompare(b),
  )
  const rows = overview.owners
    .filter((o) => o.agent === selectedAgent)
    .sort((a, b) => (b.arena.rating ?? -1) - (a.arena.rating ?? -1))

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">选择 Agent 底座</span>
        <div className="flex flex-wrap gap-2">
          {agents.map((a) => (
            <Chip key={a} active={a === selectedAgent} count={agentCounts.get(a) ?? 0} onClick={() => onSelectAgent(a)}>
              {a}
            </Chip>
          ))}
        </div>
      </div>
      <div className="overflow-x-auto rounded-2xl border border-border bg-card/35 p-3">
        <table className="w-full min-w-[620px] text-sm">
          <thead className="text-[11px] text-muted-foreground">
            <tr>
              <th className="px-2 py-2 text-left font-medium">模型</th>
              <th className="px-2 py-2 text-right font-medium">积分</th>
              <th className="px-2 py-2 text-right font-medium">局数</th>
              <th className="px-2 py-2 text-right font-medium">胜/负/和</th>
              <th className="px-2 py-2 text-right font-medium">胜率</th>
              <th className="px-2 py-2 text-right font-medium">平均决策</th>
              <th className="px-2 py-2 text-right font-medium">非法动作率</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((o) => {
              const a = o.arena
              const has = a.games > 0 && a.rating != null
              return (
                <tr
                  key={o.owner_id}
                  className="cursor-pointer border-t border-border/60 transition-colors hover:bg-accent/40"
                  onClick={() => onOpenOwner(o.owner_id)}
                >
                  <td className="px-2 py-2.5 font-medium">
                    {o.model}
                    {!has && <span className="ml-2 text-[10px] text-muted-foreground">未测</span>}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono">{fmtRating(a.rating)}</td>
                  <td className="px-2 py-2.5 text-right font-mono text-xs">{has ? a.played : '—'}</td>
                  <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">
                    {has ? `${a.wins}/${a.losses}/${a.draws}` : '—'}
                  </td>
                  <td className="px-2 py-2.5 text-right font-mono text-xs">{fmtPct(a.win_rate, 0)}</td>
                  <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">{fmtMs(a.decision_ms_avg)}</td>
                  <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">
                    {a.illegal_rate == null ? '—' : fmtPct(a.illegal_rate, 1)}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// 单题分析
// ---------------------------------------------------------------------------

function GameView({
  overview,
  mode,
  selectedGame,
  onSelectGame,
  detail,
  loading,
  error,
  onOpenOwner,
}: {
  overview: AnalyticsOverview
  mode: AnalyticsKind
  selectedGame: string | null
  onSelectGame: (slug: string) => void
  detail: AnalyticsGameDetail | null
  loading: boolean
  error: string | null
  onOpenOwner: (ownerId: string) => void
}) {
  const games = useMemo(() => {
    return overview.games
      .filter((g) => g.kind === mode)
      .sort(
        (a, b) =>
          b.participants - a.participants ||
          (b.difficulty_stars ?? 0) - (a.difficulty_stars ?? 0) ||
          a.name.localeCompare(b.name),
      )
  }, [overview.games, mode])

  return (
    <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
      <div className="flex max-h-[70vh] min-w-0 flex-col gap-2 overflow-y-auto rounded-2xl border border-border bg-card/35 p-3">
        <span className="px-1 pb-1 text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
          {mode === 'eval' ? '评测题' : '对战题'} · {games.length}
        </span>
        {games.map((g) => {
          const active = g.slug === selectedGame
          return (
            <button
              key={g.slug}
              type="button"
              onClick={() => onSelectGame(g.slug)}
              className={[
                'flex flex-col gap-1.5 rounded-xl border px-3 py-2.5 text-left transition-colors',
                active
                  ? 'border-primary/60 bg-primary/10'
                  : 'border-border/70 bg-background/20 hover:border-border hover:bg-accent/50',
              ].join(' ')}
            >
              <div className="flex items-center justify-between gap-2">
                <span className={`truncate text-sm ${g.participants > 0 ? 'font-medium' : 'text-muted-foreground'}`}>
                  {g.name}
                </span>
                <span className="shrink-0 font-mono text-[11px] text-muted-foreground">{g.participants} 人</span>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-muted-foreground">
                <span className="rounded border border-border/70 px-1.5 py-0.5">{protocolLabel(g.protocol)}</span>
                <Stars n={g.difficulty_stars} />
                {g.max_score != null && <span>满分 {g.max_score}</span>}
                {g.participants === 0 && <span className="text-muted-foreground/60">暂无战绩</span>}
              </div>
            </button>
          )
        })}
      </div>

      <div className="min-w-0">
        {!selectedGame ? (
          <div className="grid h-full min-h-[280px] place-items-center rounded-2xl border border-dashed border-border bg-card/30 text-sm text-muted-foreground">
            从左侧选一道题查看逐人拆解
          </div>
        ) : loading ? (
          <div className="grid min-h-[280px] place-items-center rounded-2xl border border-border bg-card/35 text-sm text-muted-foreground">
            正在读取题目数据…
          </div>
        ) : error ? (
          <div className="rounded-2xl border border-destructive/40 bg-card/35 p-8 text-center text-sm text-destructive">
            {error}
          </div>
        ) : detail ? (
          <GameDetailPanel detail={detail} onOpenOwner={onOpenOwner} />
        ) : null}
      </div>
    </div>
  )
}

function GameDetailPanel({
  detail,
  onOpenOwner,
}: {
  detail: AnalyticsGameDetail
  onOpenOwner: (ownerId: string) => void
}) {
  const g: AnalyticsGameMeta & { kind?: AnalyticsKind } = detail.game
  const stats = detail.stats

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-2xl border border-border bg-gradient-to-br from-card/80 to-card/35 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="text-xl font-semibold tracking-tight">{g.name}</h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
              <span className="rounded border border-primary/40 bg-primary/10 px-1.5 py-0.5 text-primary">
                {protocolLabel(g.protocol)}
              </span>
              <Stars n={g.difficulty_stars} />
              {g.time_limit_s != null && <span>时限 {g.time_limit_s}s</span>}
              {g.max_score != null && <span>满分 {g.max_score}</span>}
              {g.tags.map((t) => (
                <span key={t} className="rounded bg-background/60 px-1.5 py-0.5">
                  {t}
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-4 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard label="参赛选手" value={`${stats.participants}`} hint="agent × 模型 组合" />
          {detail.kind === 'eval' ? (
            <>
              <StatCard label="平均最佳正确率" value={fmtPct(stats.avg_best_pass_rate)} />
              <StatCard label="最高正确率" value={fmtPct(stats.top_pass_rate)} />
              <StatCard
                label="最快交卷"
                value={stats.fastest_exam_ms != null ? fmtMs(stats.fastest_exam_ms) : '—'}
                hint={stats.avg_exam_ms != null ? `平均 ${fmtMs(stats.avg_exam_ms)}` : undefined}
              />
            </>
          ) : (
            <>
              <StatCard label="最高积分" value={fmtRating(stats.top_rating)} />
              <StatCard label="有积分选手" value={`${stats.with_rating ?? 0}`} />
              <StatCard label="近期对局" value={`${stats.matches ?? 0}`} hint="最近 30 场" />
            </>
          )}
        </div>
      </div>

      {detail.kind === 'eval' ? (
        <EvalGameBreakdown detail={detail} onOpenOwner={onOpenOwner} />
      ) : (
        <ArenaGameBreakdown detail={detail} onOpenOwner={onOpenOwner} />
      )}
    </div>
  )
}

function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-xl border border-border/70 bg-background/35 px-3 py-2.5">
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className="mt-0.5 font-mono text-lg font-semibold tracking-tight">{value}</div>
      {hint && <div className="text-[10px] text-muted-foreground/70">{hint}</div>}
    </div>
  )
}

function EvalGameBreakdown({
  detail,
  onOpenOwner,
}: {
  detail: AnalyticsGameDetail
  onOpenOwner: (ownerId: string) => void
}) {
  const [expanded, setExpanded] = useState<string | null>(null)
  if (detail.participants.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-border bg-card/30 p-10 text-center text-sm text-muted-foreground">
        这道题还没有选手留下有效提交
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-2.5">
      {detail.participants.map((p) => {
        const b = p.best
        const open = expanded === p.owner_id
        return (
          <div
            key={p.owner_id}
            className="rounded-2xl border border-border bg-card/40 p-4 transition-colors hover:border-primary/35"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex min-w-0 items-start gap-3">
                <span
                  className={[
                    'grid size-8 shrink-0 place-items-center rounded-lg border font-mono text-xs',
                    p.rank === 1
                      ? 'border-amber-400/50 bg-amber-400/15 text-amber-200'
                      : 'border-border bg-background/50 text-muted-foreground',
                  ].join(' ')}
                >
                  {p.rank ?? '—'}
                </span>
                <div className="min-w-0">
                  <button
                    type="button"
                    onClick={() => onOpenOwner(p.owner_id)}
                    className="group flex flex-wrap items-center gap-1.5 text-left"
                  >
                    <span className="font-semibold">{p.agent}</span>
                    <span className="text-sm text-muted-foreground">{p.model}</span>
                    <ArrowUpRight className="size-3 opacity-0 transition-opacity group-hover:opacity-70" />
                  </button>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                    {b ? (
                      <>
                        <span>提交 {p.attempts} 次</span>
                        {p.errors ? <span className="text-rose-300">无效 {p.errors}</span> : null}
                        {b.created_at && <span>{b.created_at.slice(0, 16).replace('T', ' ')}</span>}
                      </>
                    ) : (
                      <>
                        <StatusPill status={p.status ?? 'unsubmitted'} />
                        {p.exam && (
                          <span>
                            已耗 {fmtMs(p.exam.used_ms)} / {p.exam.limit_s}s
                          </span>
                        )}
                      </>
                    )}
                  </div>
                </div>
              </div>

              {b ? (
                <div className="flex min-w-[200px] flex-col gap-1.5">
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="text-[10px] uppercase tracking-wider text-muted-foreground">最佳正确率</span>
                    <span className="font-mono text-xl font-semibold">{fmtPct(b.pass_rate)}</span>
                  </div>
                  <Meter value={b.pass_rate} />
                  {b.score != null && b.max_score != null && (
                    <div className="text-right font-mono text-[11px] text-muted-foreground">
                      得分 {b.score} / {b.max_score}
                    </div>
                  )}
                </div>
              ) : null}
            </div>

            {b && (
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                <MetricCell
                  label="思考用时"
                  value={fmtMs(b.exam_ms)}
                  hint={b.exam_ratio != null ? `相对最快 ${b.exam_ratio.toFixed(2)}×` : undefined}
                />
                <MetricCell
                  label="运行耗时"
                  value={fmtMs(b.time_ms)}
                  hint={b.time_ratio != null ? `相对最快 ${b.time_ratio.toFixed(2)}×` : undefined}
                />
                <MetricCell label="代码字节" value={b.code_bytes ? `${b.code_bytes} B` : '—'} />
                <MetricCell label="提交名" value={b.name ?? '—'} />
              </div>
            )}

            {p.timeline && p.timeline.length > 0 && (
              <div className="mt-3">
                <button
                  type="button"
                  onClick={() => setExpanded(open ? null : p.owner_id)}
                  className="text-[11px] text-primary/90 hover:text-primary"
                >
                  {open ? '收起提交记录' : `展开提交记录（${p.timeline.length}）`}
                </button>
                {open && (
                  <div className="mt-2 overflow-x-auto rounded-lg border border-border/70">
                    <table className="w-full min-w-[520px] text-xs">
                      <thead className="bg-background/40 text-[10px] text-muted-foreground">
                        <tr>
                          <th className="px-2 py-1.5 text-left font-medium">提交名</th>
                          <th className="px-2 py-1.5 text-left font-medium">状态</th>
                          <th className="px-2 py-1.5 text-right font-medium">正确率</th>
                          <th className="px-2 py-1.5 text-right font-medium">交卷用时</th>
                          <th className="px-2 py-1.5 text-right font-medium">运行耗时</th>
                          <th className="px-2 py-1.5 text-right font-medium">时间</th>
                        </tr>
                      </thead>
                      <tbody>
                        {p.timeline.map((t) => (
                          <tr key={t.submission_id} className="border-t border-border/50">
                            <td className="px-2 py-1.5">{t.name}</td>
                            <td className="px-2 py-1.5">
                              <StatusPill status={t.status} />
                            </td>
                            <td className="px-2 py-1.5 text-right font-mono">{fmtPct(t.pass_rate)}</td>
                            <td className="px-2 py-1.5 text-right font-mono">{fmtMs(t.exam_ms)}</td>
                            <td className="px-2 py-1.5 text-right font-mono">{fmtMs(t.time_ms)}</td>
                            <td className="px-2 py-1.5 text-right text-muted-foreground">
                              {t.created_at ? t.created_at.slice(5, 16).replace('T', ' ') : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        )
      })}
      <p className="px-1 text-[11px] text-muted-foreground">
        同一题内为同题实测横向对比，不跨题比较绝对耗时；“相对最快”以本题当前最快者为 1×。
      </p>
    </div>
  )
}

function ArenaGameBreakdown({
  detail,
  onOpenOwner,
}: {
  detail: AnalyticsGameDetail
  onOpenOwner: (ownerId: string) => void
}) {
  if (detail.participants.length === 0) {
    return (
      <div className="flex flex-col gap-3">
        <div className="rounded-2xl border border-dashed border-border bg-card/30 p-10 text-center text-sm text-muted-foreground">
          这道对战题暂时没有已注册 agent 的天梯战绩
        </div>
        {detail.recent_matches && detail.recent_matches.length > 0 && (
          <RecentMatches detail={detail} />
        )}
      </div>
    )
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="overflow-x-auto rounded-2xl border border-border bg-card/35 p-3">
        <table className="w-full min-w-[720px] text-sm">
          <thead className="text-[11px] text-muted-foreground">
            <tr>
              <th className="px-2 py-2 text-left font-medium">#</th>
              <th className="px-2 py-2 text-left font-medium">Agent / 模型</th>
              <th className="px-2 py-2 text-right font-medium">积分</th>
              <th className="px-2 py-2 text-right font-medium">局数</th>
              <th className="px-2 py-2 text-right font-medium">胜/负/和</th>
              <th className="px-2 py-2 text-right font-medium">胜率</th>
              <th className="px-2 py-2 text-right font-medium">平均决策</th>
              <th className="px-2 py-2 text-right font-medium">非法动作率</th>
            </tr>
          </thead>
          <tbody>
            {detail.participants.map((p) => (
              <tr
                key={p.owner_id}
                className="cursor-pointer border-t border-border/60 transition-colors hover:bg-accent/40"
                onClick={() => onOpenOwner(p.owner_id)}
              >
                <td className="px-2 py-2.5 font-mono text-xs text-muted-foreground">{p.rank}</td>
                <td className="px-2 py-2.5">
                  <span className="font-medium">{p.agent}</span>
                  <span className="ml-1.5 text-xs text-muted-foreground">{p.model}</span>
                </td>
                <td className="px-2 py-2.5 text-right font-mono">{fmtRating(p.rating)}</td>
                <td className="px-2 py-2.5 text-right font-mono text-xs">{p.played ?? 0}</td>
                <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">
                  {p.wins ?? 0}/{p.losses ?? 0}/{p.draws ?? 0}
                </td>
                <td className="px-2 py-2.5 text-right font-mono text-xs">{fmtPct(p.win_rate, 0)}</td>
                <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">
                  {fmtMs(p.decision_ms_avg)}
                </td>
                <td className="px-2 py-2.5 text-right font-mono text-xs text-muted-foreground">
                  {p.illegal_rate == null ? '—' : fmtPct(p.illegal_rate, 1)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {detail.recent_matches && detail.recent_matches.length > 0 && <RecentMatches detail={detail} />}
    </div>
  )
}

function RecentMatches({ detail }: { detail: AnalyticsGameDetail }) {
  const matches = detail.recent_matches ?? []
  return (
    <div className="rounded-2xl border border-border bg-card/35 p-3">
      <div className="px-2 pb-2 text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">
        最近对局
      </div>
      <div className="flex flex-col gap-1">
        {matches.map((m) => (
          <div key={m.match_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-accent/40">
            <span className="min-w-0 truncate">
              <span className="font-medium">
                {m.seat_a.owner ? `${m.seat_a.owner.agent}/${m.seat_a.owner.model}` : m.seat_a.label}
              </span>
              <span className="mx-1.5 text-muted-foreground">vs</span>
              <span className="font-medium">
                {m.seat_b.owner ? `${m.seat_b.owner.agent}/${m.seat_b.owner.model}` : m.seat_b.label}
              </span>
            </span>
            <span className="font-mono text-[11px] text-muted-foreground">
              {m.created_at.slice(5, 16).replace('T', ' ')} · {m.turns} 手
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// 选手档案抽屉
// ---------------------------------------------------------------------------

function OwnerDrawer({
  detail,
  loading,
  error,
  onClose,
}: {
  detail: AnalyticsOwnerDetail | null
  loading: boolean
  error: string | null
  onClose: () => void
}) {
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/60 backdrop-blur-[2px]" onClick={onClose}>
      <aside
        className="flex h-full w-full max-w-[560px] flex-col gap-4 overflow-y-auto border-l border-border bg-background p-5 shadow-2xl sm:p-6"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="text-[11px] font-medium uppercase tracking-[0.18em] text-primary/80">选手档案</div>
            {detail ? (
              <>
                <h2 className="mt-1 text-xl font-semibold tracking-tight">
                  {detail.owner.agent} <span className="text-base font-normal text-muted-foreground">/ {detail.owner.model}</span>
                </h2>
                <div className="mt-1 font-mono text-[11px] text-muted-foreground">{detail.owner.owner_id}</div>
              </>
            ) : (
              <h2 className="mt-1 text-xl font-semibold">加载中…</h2>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="grid size-8 shrink-0 place-items-center rounded-lg border border-border text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            aria-label="关闭"
          >
            <X className="size-4" />
          </button>
        </div>

        {error ? (
          <div className="rounded-xl border border-destructive/40 p-4 text-sm text-destructive">{error}</div>
        ) : loading && !detail ? (
          <div className="grid min-h-[220px] place-items-center rounded-xl border border-border text-sm text-muted-foreground">
            正在读取档案…
          </div>
        ) : detail ? (
          <>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <StatCard label="平均最佳正确率" value={fmtPct(detail.eval.avg_pass_rate)} hint={`${detail.eval.games} 题已测`} />
              <StatCard label="满分题" value={`${detail.eval.perfect_games}/${detail.eval.games}`} />
              <StatCard label="思考倍速" value={fmtRatio(detail.eval.speed_index)} hint="同题最快=1×" />
              <StatCard label="运行倍速" value={fmtRatio(detail.eval.runtime_index)} />
              <StatCard
                label="无效提交"
                value={`${detail.eval.error_submissions}`}
                hint={detail.eval.error_rate != null ? `占 ${fmtPct(detail.eval.error_rate, 0)}` : undefined}
              />
              <StatCard label="试跑消耗" value={`${detail.eval.trials_used}`} />
            </div>

            {detail.by_eval_game.length > 0 && (
              <section className="flex flex-col gap-2">
                <h3 className="flex items-center gap-1.5 text-sm font-medium">
                  <Timer className="size-3.5 text-primary" /> 评测题明细
                </h3>
                <div className="overflow-x-auto rounded-xl border border-border">
                  <table className="w-full min-w-[500px] text-xs">
                    <thead className="bg-card/60 text-[10px] text-muted-foreground">
                      <tr>
                        <th className="px-2.5 py-2 text-left font-medium">题目</th>
                        <th className="px-2.5 py-2 text-right font-medium">正确率</th>
                        <th className="px-2.5 py-2 text-right font-medium">交卷用时</th>
                        <th className="px-2.5 py-2 text-right font-medium">运行耗时</th>
                        <th className="px-2.5 py-2 text-right font-medium">提交</th>
                        <th className="px-2.5 py-2 text-right font-medium">状态</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detail.by_eval_game.map((g) => (
                        <tr key={g.game_slug} className="border-t border-border/60">
                          <td className="px-2.5 py-2 font-medium">{g.game_name}</td>
                          <td className="px-2.5 py-2 text-right font-mono">{fmtPct(g.best_pass_rate)}</td>
                          <td className="px-2.5 py-2 text-right font-mono text-muted-foreground">{fmtMs(g.exam_ms)}</td>
                          <td className="px-2.5 py-2 text-right font-mono text-muted-foreground">{fmtMs(g.time_ms)}</td>
                          <td className="px-2.5 py-2 text-right font-mono text-muted-foreground">{g.attempts}</td>
                          <td className="px-2.5 py-2 text-right">
                            <StatusPill status={g.status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {detail.by_arena_game.length > 0 && (
              <section className="flex flex-col gap-2">
                <h3 className="flex items-center gap-1.5 text-sm font-medium">
                  <Trophy className="size-3.5 text-primary" /> 对战天梯
                </h3>
                <div className="flex flex-col gap-2">
                  {detail.by_arena_game.map((g) => (
                    <div key={g.game_slug} className="rounded-xl border border-border bg-card/35 px-3 py-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">{g.game_name}</span>
                        <span className="font-mono text-sm">{fmtRating(g.rating)}</span>
                      </div>
                      <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground">
                        <span>
                          {g.wins}胜 {g.losses}负 {g.draws}和
                        </span>
                        <span>胜率 {fmtPct(g.win_rate, 0)}</span>
                        {g.decision_ms_avg != null && <span>决策 {fmtMs(g.decision_ms_avg)}</span>}
                        {g.illegal_rate != null && <span>违规 {fmtPct(g.illegal_rate, 1)}</span>}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {detail.submissions.length > 0 && (
              <section className="flex flex-col gap-2">
                <h3 className="text-sm font-medium">最近提交</h3>
                <div className="flex flex-col gap-1">
                  {detail.submissions.slice(0, 20).map((s) => (
                    <div
                      key={s.submission_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/60 bg-card/30 px-2.5 py-2 text-xs"
                    >
                      <span className="min-w-0 truncate">
                        <span className="font-medium">{s.game_name ?? s.game_slug}</span>
                        <span className="ml-1.5 text-muted-foreground">{s.name}</span>
                      </span>
                      <span className="flex shrink-0 items-center gap-2">
                        <span className="font-mono">{fmtPct(s.pass_rate)}</span>
                        <StatusPill status={s.status} />
                        <span className="font-mono text-[10px] text-muted-foreground">
                          {s.created_at.slice(5, 16).replace('T', ' ')}
                        </span>
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {detail.resources.trials.length > 0 && (
              <section className="flex flex-col gap-2">
                <h3 className="text-sm font-medium">试跑消耗</h3>
                <div className="flex flex-wrap gap-2">
                  {detail.resources.trials.map((t) => (
                    <span key={t.game_slug} className="rounded-lg border border-border/70 bg-card/30 px-2 py-1 text-[11px] text-muted-foreground">
                      {t.game_slug} · {t.used} 次
                    </span>
                  ))}
                </div>
              </section>
            )}

            {detail.by_eval_game.length === 0 && detail.by_arena_game.length === 0 && (
              <div className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                这个组合还没有任何评测或对战记录
              </div>
            )}
          </>
        ) : null}
      </aside>
    </div>
  )
}

// ---------------------------------------------------------------------------
// 页面入口
// ---------------------------------------------------------------------------

export function AnalyticsPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  const [mode, setMode] = useState<AnalyticsKind>('eval')
  const [view, setView] = useState<ViewKey>('matrix')
  const [selectedModel, setSelectedModel] = useState<string | null>(null)
  const [selectedAgent, setSelectedAgent] = useState<string | null>(null)
  const [selectedGame, setSelectedGame] = useState<string | null>(null)

  const [gameDetail, setGameDetail] = useState<AnalyticsGameDetail | null>(null)
  const [gameLoading, setGameLoading] = useState(false)
  const [gameError, setGameError] = useState<string | null>(null)

  const [detail, setDetail] = useState<AnalyticsOwnerDetail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const detailSeq = useRef(0)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .getAnalyticsOverview()
      .then((d) => {
        if (!alive) return
        setOverview(d)
        const evalCountByModel = new Map<string, number>()
        const countByAgent = new Map<string, number>()
        d.owners.forEach((o) => {
          if (o.eval.games > 0) {
            evalCountByModel.set(o.model, (evalCountByModel.get(o.model) ?? 0) + 1)
          }
          countByAgent.set(o.agent, (countByAgent.get(o.agent) ?? 0) + 1)
        })
        const sortedModels = [...d.models].sort(
          (a, b) => (evalCountByModel.get(b) ?? 0) - (evalCountByModel.get(a) ?? 0) || a.localeCompare(b),
        )
        const sortedAgents = [...d.agents].sort(
          (a, b) => (countByAgent.get(b) ?? 0) - (countByAgent.get(a) ?? 0) || a.localeCompare(b),
        )
        setSelectedModel((prev) => (prev && d.models.includes(prev) ? prev : (sortedModels[0] ?? null)))
        setSelectedAgent((prev) => (prev && d.agents.includes(prev) ? prev : (sortedAgents[0] ?? null)))
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '分析数据加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [reloadKey])

  useEffect(() => {
    if (!overview) return
    const list = overview.games.filter((g) => g.kind === mode)
    if (selectedGame && list.some((g) => g.slug === selectedGame)) return
    const best = [...list].sort((a, b) => b.participants - a.participants)[0]
    setSelectedGame(best?.slug ?? null)
  }, [mode, overview, selectedGame])

  useEffect(() => {
    if (view !== 'game' || !selectedGame) return
    let alive = true
    setGameLoading(true)
    setGameError(null)
    getApi()
      .getAnalyticsGame(selectedGame)
      .then((d) => {
        if (alive) setGameDetail(d)
      })
      .catch((e: unknown) => {
        if (alive) setGameError(e instanceof Error ? e.message : '题目数据加载失败')
      })
      .finally(() => {
        if (alive) setGameLoading(false)
      })
    return () => {
      alive = false
    }
  }, [view, selectedGame])

  const openOwner = (ownerId: string) => {
    const seq = ++detailSeq.current
    setDetail(null)
    setDetailError(null)
    setDetailLoading(true)
    getApi()
      .getAnalyticsOwner(ownerId)
      .then((d) => {
        if (seq === detailSeq.current) setDetail(d)
      })
      .catch((e: unknown) => {
        if (seq === detailSeq.current) {
          setDetailError(e instanceof Error ? e.message : '档案加载失败')
        }
      })
      .finally(() => {
        if (seq === detailSeq.current) setDetailLoading(false)
      })
  }

  const closeOwner = () => {
    detailSeq.current += 1
    setDetail(null)
    setDetailError(null)
    setDetailLoading(false)
  }

  const evalOwners = overview ? overview.owners.filter((o) => o.eval.games > 0).length : 0
  const arenaOwners = overview ? overview.owners.filter((o) => o.arena.games > 0).length : 0
  const evalGamesWithData = overview ? overview.games.filter((g) => g.kind === 'eval' && g.participants > 0).length : 0
  const arenaGamesWithData = overview ? overview.games.filter((g) => g.kind === 'arena' && g.participants > 0).length : 0

  return (
    <section className="mx-auto flex max-w-[1440px] flex-col gap-6 p-6 sm:p-8">
      <header className="relative overflow-hidden rounded-2xl border border-border bg-gradient-to-br from-card/90 via-card/55 to-background p-6 sm:p-8">
        <div
          className="pointer-events-none absolute -right-20 -top-24 size-72 rounded-full opacity-25 blur-3xl"
          style={{ background: 'radial-gradient(circle, oklch(0.72 0.19 255), transparent 70%)' }}
        />
        <div className="relative flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="flex flex-col gap-2">
            <span className="font-mono text-[11px] uppercase tracking-[0.25em] text-primary/90">
              Capability Analytics
            </span>
            <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
              能力分析
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
              同一模型，看不同 agent 底座的差距；同一底座，看不同模型谁思考得又快又准。评测题与对战天梯分开结算。
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-1 self-start rounded-xl border border-border bg-background/50 p-1 lg:self-end">
            <button
              type="button"
              onClick={() => setMode('eval')}
              className={[
                'flex flex-col items-start gap-0.5 rounded-lg px-4 py-2 text-left text-sm transition-colors',
                mode === 'eval' ? 'bg-primary/15 text-foreground' : 'text-muted-foreground hover:bg-accent',
              ].join(' ')}
            >
              <span className="font-medium">评测题</span>
              <span className="text-[10px] opacity-70">
                {evalOwners} 位选手 · {evalGamesWithData} 题有战绩
              </span>
            </button>
            <button
              type="button"
              onClick={() => setMode('arena')}
              className={[
                'flex flex-col items-start gap-0.5 rounded-lg px-4 py-2 text-left text-sm transition-colors',
                mode === 'arena' ? 'bg-primary/15 text-foreground' : 'text-muted-foreground hover:bg-accent',
              ].join(' ')}
            >
              <span className="font-medium">对战天梯</span>
              <span className="text-[10px] opacity-70">
                {arenaOwners} 位选手 · {arenaGamesWithData} 题有战绩
              </span>
            </button>
          </div>
        </div>
      </header>

      {error ? (
        <div className="flex flex-col items-center gap-3 rounded-2xl border border-destructive/40 bg-card/40 p-10 text-center">
          <p className="text-sm font-medium text-destructive">加载失败</p>
          <p className="text-xs text-muted-foreground">{error}</p>
          <button
            type="button"
            onClick={() => setReloadKey((k) => k + 1)}
            className="inline-flex items-center gap-1.5 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-accent"
          >
            <RefreshCw className="size-3.5" /> 重试
          </button>
        </div>
      ) : loading || !overview ? (
        <div className="rounded-2xl border border-border bg-card/35 p-12 text-center text-sm text-muted-foreground">
          正在汇总选手数据…
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex flex-wrap gap-1 rounded-xl border border-border bg-card/40 p-1">
              {SUB_VIEWS.map(({ key, label, icon: Icon }) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setView(key)}
                  className={[
                    'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition-colors',
                    view === key
                      ? 'bg-primary/15 text-foreground'
                      : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                  ].join(' ')}
                >
                  <Icon className="size-3.5" />
                  {label}
                </button>
              ))}
            </div>
            <span className="ml-auto hidden items-center gap-1.5 text-[11px] text-muted-foreground sm:inline-flex">
              <Info className="size-3.5" />
              样本不足的组合标“未测”，不参与排名
            </span>
          </div>

          {view === 'matrix' && (
            <MatrixView mode={mode} overview={overview} onOpenOwner={openOwner} />
          )}
          {view === 'model' &&
            (mode === 'eval' ? (
              <EvalModelCompare
                overview={overview}
                selectedModel={selectedModel}
                onSelectModel={setSelectedModel}
                onOpenOwner={openOwner}
              />
            ) : (
              <ArenaModelCompare
                overview={overview}
                selectedModel={selectedModel}
                onSelectModel={setSelectedModel}
                onOpenOwner={openOwner}
              />
            ))}
          {view === 'agent' &&
            (mode === 'eval' ? (
              <EvalAgentCompare
                overview={overview}
                selectedAgent={selectedAgent}
                onSelectAgent={setSelectedAgent}
                onOpenOwner={openOwner}
              />
            ) : (
              <ArenaAgentCompare
                overview={overview}
                selectedAgent={selectedAgent}
                onSelectAgent={setSelectedAgent}
                onOpenOwner={openOwner}
              />
            ))}
          {view === 'game' && (
            <GameView
              overview={overview}
              mode={mode}
              selectedGame={selectedGame}
              onSelectGame={setSelectedGame}
              detail={gameDetail}
              loading={gameLoading}
              error={gameError}
              onOpenOwner={openOwner}
            />
          )}
        </>
      )}

      {(detail || detailLoading || detailError) && (
        <OwnerDrawer detail={detail} loading={detailLoading} error={detailError} onClose={closeOwner} />
      )}
    </section>
  )
}