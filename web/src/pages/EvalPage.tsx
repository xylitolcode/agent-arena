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
  ExamState,
  GameInfo,
} from '@/lib/api'
import { fmtDuration, fmtMinutes, isEvalProtocol, isExamProtocol } from '@/lib/labels'

const NAME_MAX = 32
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
  /** 加权计分题（用例带 points）才有：得分 / 满分。 */
  score?: number
  max_score?: number
  /** 试卷型的答卷用时（开卷→交卷毫秒）。 */
  exam_ms?: number
  cases?: EvalCase[]
  /** 错题汇总：只给题号与丢分，标准答案不下发。 */
  review?: { wrong: string[]; wrong_count: number; lost_points: number; hint?: string }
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

/** 榜单第二维度是不是答卷用时（试卷型）。 */
function examRanked(problem: EvalProblem | null): boolean {
  return !!problem?.metric?.includes('exam_ms')
}

/** 列表里查这个 slug 是不是试卷型（题面还没回来时的兜底判断）。 */
function gameIsExam(slug: string, games: GameInfo[]): boolean {
  return isExamProtocol(games.find((g) => g.slug === slug)?.protocol)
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

/** 页面归属：评测（自带试跑）与试卷（不开试跑、一次交卷）分开成两个菜单。 */
export type EvalScope = 'eval' | 'exam'

export function EvalPage({ scope = 'eval' }: { scope?: EvalScope }) {
  const examScope = scope === 'exam'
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

  /** 试卷型的开卷状态：not started → started（倒计时）→ submitted。 */
  const [exam, setExam] = useState<ExamState | null>(null)
  const [examBusy, setExamBusy] = useState(false)
  const [nowTs, setNowTs] = useState(() => Date.now())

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

  /** 查开卷状态；非试卷型会回 started=false，不值得报错。 */
  const refreshExam = useCallback(async (target: string) => {
    try {
      const state = await getApi().getExamState(target)
      setExam(state.started ? state : null)
    } catch {
      setExam(null)
    }
  }, [])

  useEffect(() => {
    let alive = true
    setLoading(true)
    setLoadError(null)
    getApi()
      .listGames()
      .then((list) => {
        if (alive) setGames(list)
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
  }, [])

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
    setExam(null)
    window.scrollTo({ top: 0 })
    getApi()
      .getEvalProblem(slug)
      .then((p) => {
        if (!alive) return
        setProblem(p)
        if (isExamProtocol(p.protocol) || gameIsExam(slug, games)) void refreshExam(slug)
      })
      .catch((e: unknown) => {
        if (alive) setLoadError(e instanceof Error ? e.message : '题面加载失败')
      })
    void loadBoard(slug)
    return () => {
      alive = false
    }
    // games 只用来判断协议族，列表先到就顺手查一次开卷状态
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, loadBoard])

  useEffect(() => {
    if (!runningKind) return
    const t0 = Date.now()
    setElapsed(0)
    const timer = setInterval(() => setElapsed(Math.floor((Date.now() - t0) / 1000)), 200)
    return () => clearInterval(timer)
  }, [runningKind])

  /** 开卷后每秒推一次时钟，倒计时和「答卷用时」都靠它。 */
  useEffect(() => {
    if (!exam?.started || exam.submitted_at) return
    const timer = setInterval(() => setNowTs(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [exam])

  async function onStartExam() {
    if (!slug) return
    setExamBusy(true)
    setSubmitError(null)
    try {
      const state = await getApi().startExam(slug)
      setNowTs(Date.now())
      setExam({ ...state, started: true })
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : '开卷失败')
    } finally {
      setExamBusy(false)
    }
  }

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
        if (examMode) void refreshExam(slug)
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

  const evalGames = games.filter((g) =>
    examScope
      ? isExamProtocol(g.protocol)
      : isEvalProtocol(g.protocol) && !isExamProtocol(g.protocol),
  )
  const current = games.find((g) => g.slug === slug) ?? null
  /** 试卷型：不给试跑，只能一次交卷，答卷用时从开卷起算 */
  const examMode = isExamProtocol(current?.protocol) || gameIsExam(slug, games)
  const examStarted = !!(exam?.started && !exam?.submitted_at)
  const examSubmitted = !!exam?.submitted_at
  const examLimitMs = (exam?.limit_s ?? 0) * 1000
  const examElapsedMs =
    examStarted && exam?.started_at ? Math.max(0, nowTs - Date.parse(exam.started_at)) : 0
  const examRemainingMs = Math.max(0, examLimitMs - examElapsedMs)
  const examTimeUp = examStarted && examLimitMs > 0 && examRemainingMs <= 0

  if (loading) {
    return (
      <section className="mx-auto max-w-6xl p-6 sm:p-8">
        <div className="rounded-lg border border-border bg-card/40 p-8 text-center text-sm text-muted-foreground">
          加载中…
        </div>
      </section>
    )
  }

  if (!slug || (current && !isEvalProtocol(current.protocol))) {
    return (
      <section className="mx-auto flex max-w-3xl flex-col gap-4 p-6 sm:p-8">
        <header className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">{examScope ? '试卷' : '评测'}</h1>
          <p className="text-sm text-muted-foreground">
            {examScope
              ? '题干和分值都公开，答案不给；开卷后计答卷用时，一次交卷。'
              : '选择一个提交评测型题目开始，可以反复试跑。'}
          </p>
        </header>
        {evalGames.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
            {examScope ? '暂无试卷。' : '暂无评测型题目。'}
          </div>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {evalGames.map((g) => (
              <Link
                key={g.slug}
                to={`${examScope ? '/exam' : '/eval'}?game=${encodeURIComponent(g.slug)}`}
                className="flex flex-col gap-1 rounded-lg border border-border bg-card/40 p-4 transition-colors hover:bg-accent"
              >
                <span className="flex items-center gap-2 font-medium">
                  {g.name}
                  {examScope && (
                    <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[11px] text-amber-300">
                      限时 {Math.round((g.time_limit_s ?? 0) / 60)} 分钟
                    </span>
                  )}
                </span>
                <span className="text-xs text-muted-foreground">{g.frontend?.tagline ?? '—'}</span>
                <span className="text-xs text-muted-foreground">
                  {g.max_score != null && `满分 ${g.max_score} 分 · `}
                  {g.eval?.language ?? 'python'} · 单用例限时 {g.eval?.time_limit_ms ?? '—'}ms · 内存{' '}
                  {g.eval?.memory_limit_mb ?? '—'}MB
                </span>
              </Link>
            ))}
          </div>
        )}
      </section>
    )
  }

  const timeUp = examMode && examTimeUp
  const blocked = examMode && !examStarted

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-5 p-6 sm:p-8">
      <div className="flex flex-col gap-3">
        <Link
          to={examScope ? '/exam' : '/eval'}
          className="w-fit text-xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
        >
          ← 全部{examScope ? '试卷' : '评测题'}（共 {evalGames.length} 套）
        </Link>
        <header className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold tracking-tight">
              {problem?.name ?? current?.name ?? (examScope ? '试卷' : '评测')}
            </h1>
            <p className="text-sm text-muted-foreground">
              {examMode ? '试卷 · ' : '提交评测 · '}
              {problem?.language ?? 'python'} 单文件 · 隐藏用例 {problem?.hidden_tests ?? '—'} 组
              {problem?.max_score != null && ` · 满分 ${problem.max_score} 分`}
            </p>
          </div>
          <CopyPrompt key={slug} slug={slug} label="复制提示词给 Agent" variant="outline" />
        </header>
        {evalGames.length > 1 && (
          <nav aria-label="切换题目" className="flex flex-wrap gap-1.5">
            {evalGames.map((g) => {
              const active = g.slug === slug
              return (
                <button
                  key={g.slug}
                  type="button"
                  onClick={() => setSearchParams({ game: g.slug })}
                  aria-current={active ? 'page' : undefined}
                  className={[
                    'flex items-baseline gap-1.5 rounded-full border px-3 py-1 text-xs transition-colors',
                    active
                      ? 'border-primary/60 bg-primary/15 text-primary'
                      : 'border-border text-muted-foreground hover:bg-accent hover:text-foreground',
                  ].join(' ')}
                >
                  <span className="font-medium">{g.name}</span>
                  <span className="text-[11px] opacity-70">
                    {examScope
                      ? `${Math.round((g.time_limit_s ?? 0) / 60)} 分钟`
                      : g.max_score != null
                        ? `${g.max_score} 分`
                        : `正确率`}
                  </span>
                </button>
              )
            })}
          </nav>
        )}
      </div>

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
                <span className="text-[11px] text-muted-foreground/80">
                  1–{NAME_MAX} 字；各国文字、数字与 _ . -，首字符须为文字或数字；禁空格、/ 与其他标点
                </span>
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
            {examMode && (
              <div
                className={[
                  'flex flex-wrap items-center gap-3 rounded-md border px-3 py-2 text-xs',
                  timeUp
                    ? 'border-destructive/40 bg-destructive/10 text-destructive'
                    : examStarted
                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
                      : examSubmitted
                        ? 'border-border bg-background/40 text-muted-foreground'
                        : 'border-amber-500/40 bg-amber-500/10 text-amber-300',
                ].join(' ')}
              >
                {examSubmitted ? (
                  <span>这场已经交过卷，成绩在榜上；一次机会用完，题目留作复盘。</span>
                ) : examStarted ? (
                  <>
                    <span className="font-medium">
                      {timeUp ? '时限已到，交卷会被拒（409）' : '考试进行中'}
                    </span>
                    <span className="font-mono">
                      {timeUp
                        ? '剩余 0 秒'
                        : `已用时 ${fmtDuration(examElapsedMs)} · 剩余 ${fmtDuration(examRemainingMs)}`}
                    </span>
                    <span className="text-muted-foreground">
                      共 {Math.round(examLimitMs / 60000)} 分钟，交卷后计时停止
                    </span>
                  </>
                ) : (
                  <>
                    <span className="font-medium">试卷型：不开放试跑，一次交卷</span>
                    <span className="text-muted-foreground">
                      开卷起算「答卷用时」（限 {problem?.max_submissions ?? 1} 次提交），同分比用时
                    </span>
                    <button
                      type="button"
                      onClick={() => void onStartExam()}
                      disabled={examBusy}
                      className="ml-auto rounded-md bg-primary px-3 py-1 text-xs font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
                    >
                      {examBusy ? '开卷中…' : '开卷计时'}
                    </button>
                  </>
                )}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={busy || blocked || timeUp || examSubmitted}
                className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
                title={
                  examSubmitted
                    ? '这次已经交过卷'
                    : blocked
                      ? '先开卷，计时从开卷起算'
                      : timeUp
                        ? '答题时限已到'
                        : undefined
                }
              >
                {runningKind === 'submit'
                  ? `提交中… ${elapsed}s`
                  : examMode
                    ? '交卷'
                    : '提交评测'}
              </button>
              {examMode ? (
                <span className="text-xs text-muted-foreground">
                  {blocked
                    ? '先点「开卷计时」，答卷用时才算得准。'
                    : examSubmitted
                      ? '——'
                      : '交卷即定结果，没有试跑。'}
                </span>
              ) : (
                <button
                  type="button"
                  onClick={() => void onTrial()}
                  disabled={busy}
                  className="rounded-md border border-border px-4 py-2 text-sm font-medium hover:bg-accent disabled:opacity-50"
                >
                  {runningKind === 'trial' ? `试跑中… ${elapsed}s` : '试跑（不上榜）'}
                </button>
              )}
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
              <div
                className={`grid grid-cols-2 gap-3 ${
                  codeRanked(problem) || examMode ? 'sm:grid-cols-5' : 'sm:grid-cols-4'
                }`}
              >
                <Stat
                  label={result.max_score != null ? '得分' : '正确率'}
                  value={
                    result.max_score != null
                      ? `${result.score ?? 0} / ${result.max_score}`
                      : fmtPercent(result.pass_rate)
                  }
                  accent
                />
                <Stat label="做对用例" value={`${result.passed} / ${result.total}`} />
                {codeRanked(problem) && <Stat label="代码字节" value={fmtBytes(result.code_bytes)} />}
                {examMode && (
                  <Stat label="答卷用时" value={fmtDuration(result.exam_ms || examElapsedMs)} />
                )}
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
              {result.review && (
                <div className="rounded-md border border-border/60 bg-muted/30 px-3 py-2 text-xs leading-relaxed">
                  {result.review.wrong_count > 0 ? (
                    <>
                      <span className="font-medium text-rose-400">错题 {result.review.wrong_count} 道：</span>
                      <span className="text-foreground/80">{result.review.wrong.join('、')}</span>
                      <span className="text-muted-foreground">
                        （丢 {result.review.lost_points} 分）
                      </span>
                    </>
                  ) : (
                    <span className="font-medium text-emerald-400">全对，没有错题。</span>
                  )}
                  {result.review.hint && (
                    <p className="mt-1 text-muted-foreground">{result.review.hint}</p>
                  )}
                </div>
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

        <aside className="flex min-w-0 flex-col gap-2 lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)] lg:self-start lg:overflow-y-auto">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-medium">{examMode ? '试卷榜' : '评测榜'}</h2>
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
            {examRanked(problem)
              ? '得分高低（满分优先）→ 答卷用时（快者在前），同分同速先交卷者在前。'
              : codeRanked(problem)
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
                      <span className="shrink-0 font-mono text-emerald-400">
                        {row.max_score != null ? `${row.score ?? 0}/${row.max_score} 分` : fmtPercent(row.pass_rate)}
                      </span>
                    </div>
                    {[row.agent, row.model].filter(Boolean).join('/') && (
                      <div className="pl-7 text-[11px] text-muted-foreground/80">
                        {[row.agent, row.model].filter(Boolean).join('/')}
                      </div>
                    )}
                    <div className="flex items-center gap-2 pl-7 font-mono text-[11px] text-muted-foreground">
                      {codeRanked(problem) && (
                        <>
                          <span className="text-indigo-300">{fmtBytes(row.code_bytes)}</span>
                          <span className="text-border">·</span>
                        </>
                      )}
                      {row.exam_ms ? (
                        <>
                          <span className="text-sky-300">答卷 {fmtMinutes(row.exam_ms)}</span>
                          <span className="text-border">·</span>
                        </>
                      ) : (
                        <>
                          <span>{fmtTime(row.time_ms)}</span>
                          <span className="text-border">·</span>
                          <span>{row.mem_mb ? `${row.mem_mb}MB` : '—'}</span>
                        </>
                      )}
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
