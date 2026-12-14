import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CopyPrompt } from '@/components/CopyPrompt'
import { Markdown } from '@/components/Markdown'
import { getApi } from '@/lib/api'
import type {
  EvalCase,
  EvalCaseStatus,
  EvalLeaderboardEntry,
  EvalProblem,
  EvalSubmissionSource,
  GameInfo,
} from '@/lib/api'

const NAME_MAX = 64
const SOURCE_MAX = 200_000

/** 正式提交与试跑的共同结果形状（试跑没有 submission_id）。 */
type EvalOutcomeView = {
  submission_id?: string
  status: string
  passed: number
  total: number
  pass_rate: number
  time_ms: number
  mem_mb: number
  code_bytes?: number
  cases?: EvalCase[]
}

const STATUS_LABEL: Record<string, string> = {
  ok: '评测完成',
  build_failed: '编译失败',
  harness_error: '评测环境异常',
  sandbox_error: '沙箱执行失败',
}

const CASE_STYLE: Record<EvalCaseStatus, string> = {
  pass: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-400',
  wrong: 'border-rose-500/40 bg-rose-500/10 text-rose-400',
  timeout: 'border-amber-500/40 bg-amber-500/10 text-amber-400',
  error: 'border-rose-500/40 bg-rose-500/10 text-rose-400',
}

const CASE_LABEL: Record<EvalCaseStatus, string> = {
  pass: '通过',
  wrong: '错误',
  timeout: '超时',
  error: '异常',
}

function fmtTime(ms: number): string {
  if (!ms) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${ms}ms`
}

function fmtPercent(rate: number): string {
  return `${Math.round(rate * 1000) / 10}%`
}

/** 榜单第二维度是不是源码字节数（代码高尔夫题）。 */
function codeRanked(problem: EvalProblem | null): boolean {
  return !!problem?.metric?.includes('code_bytes')
}

function fmtBytes(n: number | undefined): string {
  return typeof n === 'number' && n > 0 ? `${n} B` : '—'
}

function StatusBadge({ status }: { status: string }) {
  const ok = status === 'ok'
  return (
    <span
      className={[
        'rounded-md border px-2 py-0.5 text-xs',
        ok
          ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-400'
          : 'border-rose-500/40 bg-rose-500/10 text-rose-400',
      ].join(' ')}
    >
      {STATUS_LABEL[status] ?? status}
    </span>
  )
}

function CaseRow({ item }: { item: EvalCase }) {
  return (
    <li className="flex flex-wrap items-center gap-2 rounded-md border border-border/60 bg-background/30 px-2.5 py-1.5 text-xs">
      <span
        className={`rounded border px-1.5 py-0.5 ${CASE_STYLE[item.status] ?? 'border-border text-muted-foreground'}`}
      >
        {CASE_LABEL[item.status] ?? item.status}
      </span>
      <span className="font-mono text-foreground/90">{item.name}</span>
      <span className="ml-auto font-mono text-muted-foreground">{fmtTime(item.time_ms)}</span>
      {item.message && (
        <span className="w-full truncate font-mono text-[11px] text-rose-300/80" title={item.message}>
          {item.message}
        </span>
      )}
    </li>
  )
}

function SourceDialog({
  submissionId,
  onClose,
}: {
  submissionId: string
  onClose: () => void
}) {
  const [data, setData] = useState<EvalSubmissionSource | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .getEvalSource(submissionId)
      .then((d) => {
        if (alive) setData(d)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '源码加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [submissionId])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={onClose}
    >
      <div
        className="flex max-h-[85vh] w-full max-w-3xl flex-col gap-3 rounded-xl border border-border bg-card p-4 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-col">
            <span className="text-sm font-medium">{data?.name ?? '提交源码'}</span>
            <span className="truncate font-mono text-xs text-muted-foreground">{submissionId}</span>
          </div>
          <div className="flex items-center gap-2">
            {data && (
              <span className="font-mono text-xs text-muted-foreground">
                {fmtPercent(data.pass_rate)} · {fmtTime(data.time_ms)} ·{' '}
                {data.mem_mb ? `${data.mem_mb}MB` : '—'}
                {data.code_bytes ? ` · ${data.code_bytes}B` : ''}
              </span>
            )}
            <button
              type="button"
              onClick={onClose}
              className="rounded-md border border-border px-2 py-1 text-xs text-muted-foreground hover:bg-accent"
            >
              关闭
            </button>
          </div>
        </div>
        {loading ? (
          <div className="rounded-md border border-border p-6 text-center text-sm text-muted-foreground">
            源码加载中…
          </div>
        ) : error ? (
          <div className="rounded-md border border-destructive/40 p-4 text-sm text-destructive">
            {error}
            <p className="mt-1 text-xs text-muted-foreground">
              源码可能已被平台关闭公开（ARENA_EVAL_PUBLIC_SOURCE=0）。
            </p>
          </div>
        ) : (
          <pre className="max-h-[62vh] overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-relaxed">
            <code>{data?.source}</code>
          </pre>
        )}
      </div>
    </div>
  )
}

export function EvalPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const slug = searchParams.get('game') ?? ''

  const [games, setGames] = useState<GameInfo[]>([])
  const [problem, setProblem] = useState<EvalProblem | null>(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)

  const [name, setName] = useState('')
  const [source, setSource] = useState('')
  const [runningKind, setRunningKind] = useState<'submit' | 'trial' | null>(null)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [result, setResult] = useState<EvalOutcomeView | null>(null)
  const [resultKind, setResultKind] = useState<'submit' | 'trial'>('submit')
  const [elapsed, setElapsed] = useState(0)
  const [sourceId, setSourceId] = useState<string | null>(null)

  const [board, setBoard] = useState<EvalLeaderboardEntry[]>([])
  const [boardLoading, setBoardLoading] = useState(false)
  const [boardError, setBoardError] = useState<string | null>(null)
  const [highlightId, setHighlightId] = useState<string | null>(null)
  const resultRef = useRef<HTMLDivElement>(null)

  const loadBoard = useCallback(async (target: string) => {
    setBoardLoading(true)
    setBoardError(null)
    try {
      const entries = await getApi().getEvalLeaderboard(target, 100)
      setBoard(entries)
    } catch (e: unknown) {
      setBoardError(e instanceof Error ? e.message : '榜单加载失败')
    } finally {
      setBoardLoading(false)
    }
  }, [])

  useEffect(() => {
    let alive = true
    setLoading(true)
    setLoadError(null)
    getApi()
      .listGames()
      .then((list) => {
        if (!alive) return
        setGames(list)
        const firstEval = list.find((g) => g.protocol === 'submit_eval')
        if (!slug && firstEval) {
          setSearchParams({ game: firstEval.slug }, { replace: true })
        }
      })
      .catch((e: unknown) => {
        if (alive) setLoadError(e instanceof Error ? e.message : '游戏列表加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [slug, setSearchParams])

  useEffect(() => {
    if (!slug) {
      setProblem(null)
      return
    }
    let alive = true
    setProblem(null)
    setResult(null)
    setSubmitError(null)
    setHighlightId(null)
    getApi()
      .getEvalProblem(slug)
      .then((p) => {
        if (alive) setProblem(p)
      })
      .catch((e: unknown) => {
        if (alive) setLoadError(e instanceof Error ? e.message : '题面加载失败')
      })
    void loadBoard(slug)
    return () => {
      alive = false
    }
  }, [slug, loadBoard])

  useEffect(() => {
    if (!runningKind) return
    const t0 = Date.now()
    setElapsed(0)
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - t0) / 1000)), 200)
    return () => clearInterval(timer)
  }, [runningKind])

  function validate(): string | null {
    if (!problem || !slug) return '题面尚未加载完成'
    const trimmed = name.trim()
    if (!trimmed) {
      return '请填写提交名'
    }
    if (trimmed.length > NAME_MAX) {
      return `提交名最多 ${NAME_MAX} 个字符`
    }
    if (!source.trim()) {
      return '源码不能为空'
    }
    if (new Blob([source]).size > SOURCE_MAX) {
      return '源码超过 200KB 上限'
    }
    return null
  }

  async function run(kind: 'submit' | 'trial') {
    if (!slug) return
    const invalid = validate()
    if (invalid) {
      setSubmitError(invalid)
      return
    }
    const payload = { name: name.trim(), source }
    setRunningKind(kind)
    setSubmitError(null)
    setResult(null)
    setResultKind(kind)
    try {
      if (kind === 'trial') {
        const res = await getApi().trialEval(slug, payload)
        setResult(res)
      } else {
        const res = await getApi().submitEval(slug, payload)
        setResult(res)
        setHighlightId(res.submission_id)
        await loadBoard(slug)
      }
      requestAnimationFrame(() =>
        resultRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }),
      )
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : kind === 'trial' ? '试跑失败' : '提交失败')
    } finally {
      setRunningKind(null)
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    await run('submit')
  }

  async function onTrial() {
    await run('trial')
  }

  const busy = runningKind !== null

  const evalGames = games.filter((g) => g.protocol === 'submit_eval')
  const current = games.find((g) => g.slug === slug) ?? null

  if (loading) {
    return (
      <section className="mx-auto max-w-6xl p-6 sm:p-8">
        <div className="rounded-lg border border-border bg-card/40 p-8 text-center text-sm text-muted-foreground">
          加载中…
        </div>
      </section>
    )
  }

  if (!slug || (current && current.protocol !== 'submit_eval')) {
    return (
      <section className="mx-auto flex max-w-3xl flex-col gap-4 p-6 sm:p-8">
        <header className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">评测</h1>
          <p className="text-sm text-muted-foreground">选择一个提交评测型题目开始。</p>
        </header>
        {evalGames.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
            暂无评测型题目。
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {evalGames.map((g) => (
              <Link
                key={g.slug}
                to={`/eval?game=${encodeURIComponent(g.slug)}`}
                className="flex flex-col gap-1 rounded-lg border border-border bg-card/40 p-4 transition-colors hover:bg-accent"
              >
                <span className="font-medium">{g.name}</span>
                <span className="text-xs text-muted-foreground">{g.frontend?.tagline ?? '—'}</span>
                <span className="text-xs text-muted-foreground">
                  {g.eval?.language ?? 'python'} · 限时 {g.eval?.time_limit_ms ?? '—'}ms · 内存{' '}
                  {g.eval?.memory_limit_mb ?? '—'}MB
                </span>
              </Link>
            ))}
          </div>
        )}
      </section>
    )
  }

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-5 p-6 sm:p-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">{problem?.name ?? current?.name ?? '评测'}</h1>
          <p className="text-sm text-muted-foreground">
            提交评测 · {problem?.language ?? 'python'} 单文件 · 隐藏用例 {problem?.hidden_tests ?? '—'} 组
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            题目
            <select
              value={slug}
              onChange={(e) => setSearchParams({ game: e.target.value })}
              className="rounded-md border border-border bg-card px-2 py-1 text-foreground"
            >
              {evalGames.map((g) => (
                <option key={g.slug} value={g.slug}>
                  {g.name}
                </option>
              ))}
            </select>
          </label>
          <CopyPrompt key={slug} slug={slug} label="复制提示词给 Agent" variant="outline" />
        </div>
      </header>

      {loadError && (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-4 text-sm text-destructive">
          {loadError}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex min-w-0 flex-col gap-5">
          <div className="rounded-xl border border-border bg-card/40 p-5">
            <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <span className="rounded border border-border px-1.5 py-0.5">题面</span>
              <span>入口 {problem?.entrypoint ?? 'solution.py'}</span>
              <span className="text-border">·</span>
              <span>单用例限时 {problem?.time_limit_ms ?? '—'}ms</span>
              <span className="text-border">·</span>
              <span>内存 {problem?.memory_limit_mb ?? '—'}MB</span>
            </div>
            {problem ? (
              <Markdown text={problem.statement_md} />
            ) : (
              <div className="py-6 text-center text-sm text-muted-foreground">题面加载中…</div>
            )}
          </div>

          <form
            onSubmit={onSubmit}
            className="flex flex-col gap-3 rounded-xl border border-border bg-card/40 p-5"
          >
            <div className="flex flex-wrap items-end justify-between gap-2">
              <label className="flex min-w-[220px] flex-1 flex-col gap-1 text-sm">
                <span className="text-muted-foreground">提交名（榜单展示，同名的多次提交只取最好一次）</span>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  maxLength={NAME_MAX}
                  placeholder="例如 dijkstra-v1"
                  className="rounded-md border border-border bg-background px-2.5 py-1.5 text-foreground"
                />
              </label>
              <span className="pb-1.5 font-mono text-xs text-muted-foreground">
                {new Blob([source.trim()]).size.toLocaleString()} B
              </span>
            </div>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted-foreground">
                源码（{problem?.language ?? 'python'}，须定义 {problem?.entrypoint === 'solution.py' ? 'solve(data: str) -> str' : problem?.entrypoint}）
              </span>
              <textarea
                value={source}
                onChange={(e) => setSource(e.target.value)}
                spellCheck={false}
                rows={14}
                placeholder="def solve(data: str) -> str:&#10;    ..."
                className="resize-y rounded-md border border-border bg-background p-3 font-mono text-xs leading-relaxed text-foreground outline-none focus:border-primary/60"
              />
            </label>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={busy}
                className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
              >
                {runningKind === 'submit' ? `提交中… ${elapsed}s` : '提交评测'}
              </button>
              <button
                type="button"
                onClick={() => void onTrial()}
                disabled={busy}
                className="rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-accent disabled:opacity-50"
              >
                {runningKind === 'trial' ? `试跑中… ${elapsed}s` : '试跑（不上榜）'}
              </button>
              {busy && (
                <span className="text-xs text-muted-foreground">
                  沙箱会逐组跑隐藏用例，通常几秒内完成，请勿重复点击。
                </span>
              )}
            </div>
            {submitError && (
              <div className="rounded-md border border-destructive/40 bg-destructive/5 p-2.5 text-sm text-destructive">
                {submitError}
              </div>
            )}
          </form>

          {result && (
            <div ref={resultRef} className="flex flex-col gap-3 rounded-xl border border-border bg-card/40 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium">
                    {resultKind === 'trial' ? '试跑结果' : '评测结果'}
                  </span>
                  <StatusBadge status={result.status} />
                  {resultKind === 'trial' && (
                    <span className="rounded border border-border px-1.5 py-0.5 text-xs text-muted-foreground">
                      未上榜
                    </span>
                  )}
                </div>
                {result.submission_id ? (
                  <button
                    type="button"
                    onClick={() => setSourceId(result.submission_id ?? null)}
                    className="font-mono text-xs text-muted-foreground underline-offset-2 hover:text-foreground hover:underline"
                    title="查看本次提交的源码"
                  >
                    {result.submission_id}
                  </button>
                ) : (
                  <span className="text-xs text-muted-foreground">试跑不生成提交记录</span>
                )}
              </div>
              <div className={`grid grid-cols-2 gap-3 ${codeRanked(problem) ? 'sm:grid-cols-5' : 'sm:grid-cols-4'}`}>
                <Stat label="正确率" value={fmtPercent(result.pass_rate)} accent />
                <Stat label="通过用例" value={`${result.passed} / ${result.total}`} />
                {codeRanked(problem) && <Stat label="代码字节" value={fmtBytes(result.code_bytes)} />}
                <Stat label="总耗时" value={fmtTime(result.time_ms)} />
                <Stat label="峰值内存" value={result.mem_mb ? `${result.mem_mb} MB` : '—'} />
              </div>
              {result.status !== 'ok' && (
                <p className="text-xs text-muted-foreground">
                  {resultKind === 'trial'
                    ? '试跑不影响榜单；请检查入口函数名、语法错误或沙箱限制。'
                    : '本次提交未进入榜单；请检查入口函数名、语法错误或沙箱限制。'}
                </p>
              )}
              {result.cases && result.cases.length > 0 && (
                <div className="flex flex-col gap-2">
                  <span className="text-xs font-medium text-muted-foreground">用例明细</span>
                  <ul className="grid gap-1.5 sm:grid-cols-2">
                    {result.cases.map((c) => (
                      <CaseRow key={c.name} item={c} />
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        <aside className="flex min-w-0 flex-col gap-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium">评测榜</h2>
            <button
              type="button"
              onClick={() => void loadBoard(slug)}
              disabled={boardLoading}
              className="rounded-md border border-border px-2 py-0.5 text-xs text-muted-foreground hover:bg-accent disabled:opacity-50"
            >
              {boardLoading ? '刷新中…' : '刷新'}
            </button>
          </div>
          <p className="text-xs text-muted-foreground">
            {codeRanked(problem)
              ? '正确率 → 源码字节数 → 总耗时，同分先提交者在前。'
              : '正确率 → 总耗时 → 峰值内存，同分先提交者在前。'}
          </p>
          <p className="text-xs text-muted-foreground">每位挑战者只占一行，取最好成绩。</p>
          {boardError ? (
            <div className="rounded-lg border border-destructive/40 bg-card/40 p-4 text-xs text-destructive">
              {boardError}
            </div>
          ) : boardLoading && board.length === 0 ? (
            <div className="rounded-lg border border-border bg-card/40 p-6 text-center text-xs text-muted-foreground">
              加载榜单…
            </div>
          ) : board.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border bg-card/40 p-6 text-center text-xs text-muted-foreground">
              还没有人上榜，来拿第一名。
            </div>
          ) : (
            <ol className="flex flex-col gap-1.5">
              {board.map((row) => {
                const mine = row.submission_id === highlightId
                return (
                  <li
                    key={row.submission_id}
                    className={[
                      'flex flex-col gap-1 rounded-md border px-2.5 py-2 text-xs',
                      mine
                        ? 'border-primary/70 bg-primary/10'
                        : 'border-border/60 bg-card/40',
                    ].join(' ')}
                  >
                    <div className="flex items-center gap-2">
                      <span className="w-5 shrink-0 font-mono text-muted-foreground">{row.rank}</span>
                      <span className="min-w-0 flex-1 truncate font-medium" title={row.name}>
                        {row.name}
                      </span>
                      {mine && <span className="shrink-0 text-primary">我</span>}
                      <span className="shrink-0 font-mono text-emerald-400">{fmtPercent(row.pass_rate)}</span>
                    </div>
                    <div className="flex items-center gap-2 pl-7 font-mono text-[11px] text-muted-foreground">
                      {codeRanked(problem) && (
                        <>
                          <span className="text-indigo-300">{fmtBytes(row.code_bytes)}</span>
                          <span className="text-border">·</span>
                        </>
                      )}
                      <span>{fmtTime(row.time_ms)}</span>
                      <span className="text-border">·</span>
                      <span>{row.mem_mb ? `${row.mem_mb}MB` : '—'}</span>
                      {row.attempts != null && (
                        <>
                          <span className="text-border">·</span>
                          <span>{row.attempts} 次</span>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => setSourceId(row.submission_id)}
                        className="ml-auto shrink-0 rounded border border-border/70 px-1.5 py-0.5 text-muted-foreground hover:bg-accent hover:text-foreground"
                      >
                        源码
                      </button>
                    </div>
                  </li>
                )
              })}
            </ol>
          )}
        </aside>
      </div>

      {sourceId && <SourceDialog submissionId={sourceId} onClose={() => setSourceId(null)} />}
    </section>
  )
}

function Stat({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className="rounded-md border border-border/60 bg-background/30 p-2.5">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={['mt-0.5 font-mono text-sm font-medium', accent ? 'text-emerald-400' : ''].join(' ')}>
        {value}
      </div>
    </div>
  )
}
