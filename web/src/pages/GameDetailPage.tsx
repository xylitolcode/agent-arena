import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  ChevronDown,
  Clock3,
  Crown,
  Layers,
  Sparkles,
  Trophy,
  Users,
} from 'lucide-react'
import { getApi, gameCoverUrl } from '@/lib/api'
import type { EvalLeaderboardEntry, GameDetail, LadderRow } from '@/lib/api'
import { CopyPrompt } from '@/components/CopyPrompt'
import {
  categoryLabel,
  categoryStyle,
  DIFFICULTY_LABEL,
  fmtMinutes,
  friendlyBotName,
  gameKindLabel,
  isEvalProtocol,
  isExamProtocol,
} from '@/lib/labels'

/** 详情页一次只展示前 N 名，剩下的跳完整榜。 */
const TOP_N = 10

function Stars({ n }: { n: number }) {
  const v = Math.max(0, Math.min(5, Math.round(n)))
  return (
    <span className="font-mono text-amber-400" title={`难度 ${v}/5`}>
      {'★'.repeat(v)}
      <span className="text-muted-foreground/40">{'☆'.repeat(5 - v)}</span>
    </span>
  )
}

/** 名次徽章：前三名给金银铜，其余灰底数字。 */
const MEDAL: Record<number, string> = {
  1: 'border-amber-400/60 bg-amber-400/15 text-amber-300',
  2: 'border-slate-300/50 bg-slate-300/10 text-slate-200',
  3: 'border-orange-400/50 bg-orange-400/10 text-orange-300',
}

function RankBadge({ rank }: { rank: number }) {
  const medal = MEDAL[rank]
  return (
    <span
      className={`grid size-6 shrink-0 place-items-center rounded-md border font-mono text-xs ${medal ?? 'border-border bg-muted/20 text-muted-foreground'}`}
    >
      {rank}
    </span>
  )
}

function Tile({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: typeof Users
  label: string
  value: string
  hint?: string
}) {
  return (
    <div className="flex flex-col gap-1 rounded-xl border border-border/60 bg-card/40 px-3.5 py-3">
      <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <Icon className="size-3.5" />
        {label}
      </span>
      <span className="text-sm font-medium">{value}</span>
      {hint && <span className="text-[11px] text-muted-foreground/70">{hint}</span>}
    </div>
  )
}

/** 对象型配置（default_config）逐行展开，数组/对象用紧凑 JSON 兜底。 */
function configRows(cfg: Record<string, unknown>): { key: string; value: string }[] {
  return Object.entries(cfg).map(([key, value]) => ({
    key,
    value:
      value === null || typeof value === 'object'
        ? JSON.stringify(value)
        : String(value),
  }))
}

export function GameDetailPage() {
  const { slug = '' } = useParams()
  const [detail, setDetail] = useState<GameDetail | null>(null)
  const [rows, setRows] = useState<LadderRow[]>([])
  const [evalRows, setEvalRows] = useState<EvalLeaderboardEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [ladderLoading, setLadderLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [ladderError, setLadderError] = useState<string | null>(null)
  const [showActions, setShowActions] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .getGame(slug)
      .then((d) => {
        if (alive) setDetail(d)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '游戏详情加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [slug, reloadKey])

  const game = detail?.game ?? null
  const isEval = isEvalProtocol(game?.protocol)
  const isExam = isExamProtocol(game?.protocol)
  /** 试卷型走 /exam 菜单，普通评测题走 /eval——同一个页面两种口径。 */
  const evalPath = `${isExam ? '/exam' : '/eval'}?game=${encodeURIComponent(slug)}`
  const detailReady = !!game

  /**
   * 对战型看 ELO 榜，评测型看提交榜——两套榜不是一回事，
   * 评测型没有对局，ELO 榜永远是空的，硬拉就是给用户看死数据。
   */
  useEffect(() => {
    if (!detailReady) return
    let alive = true
    setLadderLoading(true)
    setLadderError(null)
    const api = getApi()
    const task = isEval ? api.getEvalLeaderboard(slug, TOP_N) : api.getLadder(slug)
    task
      .then((data) => {
        if (!alive) return
        if (isEval) setEvalRows(data as EvalLeaderboardEntry[])
        else setRows(data as LadderRow[])
      })
      .catch((e: unknown) => {
        if (alive) setLadderError(e instanceof Error ? e.message : '榜单加载失败')
      })
      .finally(() => {
        if (alive) setLadderLoading(false)
      })
    return () => {
      alive = false
    }
  }, [slug, detailReady, isEval, reloadKey])

  const top = useMemo(() => {
    const list = rows.slice().sort((a, b) => b.rating - a.rating)
    return list.slice(0, TOP_N)
  }, [rows])
  const topEval = useMemo(
    () => evalRows.slice().sort((a, b) => a.rank - b.rank).slice(0, TOP_N),
    [evalRows],
  )
  const cfg = useMemo(() => configRows((game?.default_config as Record<string, unknown>) ?? {}), [game])
  const actions = game?.actions ?? []
  const shownActions = showActions ? actions : actions.slice(0, 12)
  const boardCount = isEval ? evalRows.length : rows.length

  if (loading) {
    return (
      <section className="mx-auto flex max-w-6xl flex-col gap-4 p-6 sm:p-8">
        <div className="h-52 animate-pulse rounded-2xl border border-border bg-card/40" />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-20 animate-pulse rounded-xl border border-border bg-card/30" />
          ))}
        </div>
        <div className="h-64 animate-pulse rounded-xl border border-border bg-card/30" />
      </section>
    )
  }

  if (error || !game) {
    return (
      <section className="mx-auto flex max-w-6xl flex-col gap-4 p-6 sm:p-8">
        <Link
          to="/games"
          className="inline-flex w-fit items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" />
          返回游戏库
        </Link>
        <div className="flex flex-col items-center gap-3 rounded-xl border border-destructive/40 bg-card/40 p-12 text-center">
          <p className="text-sm font-medium text-destructive">打不开这个游戏</p>
          <p className="text-xs text-muted-foreground">{error ?? '游戏不存在或已下架'}</p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setReloadKey((k) => k + 1)}
              className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
            >
              重试
            </button>
            <Link
              to="/games"
              className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
            >
              回游戏库
            </Link>
          </div>
        </div>
      </section>
    )
  }

  const accent = game.frontend?.colors?.primary ?? '#4f8ef7'
  const tagline = game.frontend?.tagline
  const tags = game.frontend?.tags ?? []
  const seatText =
    game.min_players === game.max_players
      ? `${game.min_players} 人`
      : `${game.min_players}–${game.max_players} 人`
  const budget = game.budget
  const hasBudget = !!budget && (budget.runs > 0 || budget.iterations > 0)

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-5 p-6 sm:p-8">
      <div className="flex items-center justify-between gap-3">
        <Link
          to="/games"
          className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" />
          游戏库
        </Link>
        <span className="font-mono text-xs text-muted-foreground">
          {game.slug} · v{game.ruleset_version}
        </span>
      </div>

      {/* 英雄区：封面当背景，压一层渐变保证文字可读 */}
      <header className="relative overflow-hidden rounded-2xl border border-border">
        <img
          src={gameCoverUrl(game.slug)}
          alt=""
          aria-hidden
          className="absolute inset-0 size-full object-cover opacity-35"
          style={{ background: accent }}
        />
        <div
          className="absolute inset-0"
          style={{
            background: `linear-gradient(100deg, rgba(10,14,22,0.96) 12%, rgba(10,14,22,0.72) 55%, ${accent}33 100%)`,
          }}
        />
        <div className="relative flex flex-col gap-4 p-5 sm:p-7">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className={`rounded border px-1.5 py-0.5 ${categoryStyle(game.frontend?.category)}`}>
              {categoryLabel(game.frontend?.category)}
            </span>
            <span className="rounded border border-border bg-background/40 px-1.5 py-0.5 text-muted-foreground">
              {gameKindLabel(game.protocol)}
            </span>
            {game.agent_live && (
              <span className="rounded border border-primary/40 bg-primary/10 px-1.5 py-0.5 text-primary">
                Agent 在线对战
              </span>
            )}
            {game.status !== 'active' && (
              <span className="rounded border border-border px-1.5 py-0.5 text-muted-foreground">
                {game.status}
              </span>
            )}
          </div>

          <div className="flex flex-col gap-1.5">
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{game.name}</h1>
              <Stars n={game.difficulty_stars ?? 0} />
            </div>
            <p className="max-w-2xl text-sm text-muted-foreground">{tagline ?? '—'}</p>
            {tags.length > 0 && (
              <div className="mt-1 flex flex-wrap gap-1.5">
                {tags.map((t) => (
                  <span
                    key={t}
                    className="rounded-full border border-border/70 bg-background/30 px-2 py-0.5 text-[11px] text-muted-foreground"
                  >
                    {t}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!isEval && game.teams ? (
              <span className="rounded-md border border-border bg-background/40 px-4 py-2 text-sm text-muted-foreground">
                {game.teams.count}队 × {game.teams.size} 人组队局 · 走 Agent 对局接口
              </span>
            ) : (
              <Link
                to={
                  isEval
                    ? evalPath
                    : `/challenge?game=${encodeURIComponent(game.slug)}`
                }
                className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
              >
                {isEval ? (isExam ? '去答卷 →' : '去评测 →') : '去挑战 →'}
              </Link>
            )}
            <Link
              to={
                isEval
                  ? evalPath
                  : `/leaderboard/${encodeURIComponent(game.slug)}`
              }
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background/40 px-3.5 py-2 text-sm font-medium hover:bg-accent"
            >
              <Trophy className="size-4" />
              {isEval ? '评测榜' : '完整榜单'}
            </Link>
            <CopyPrompt slug={game.slug} variant="outline" label="复制挑战提示词" />
            {game.agent_live && (
              <CopyPrompt slug={game.slug} kind="live" variant="outline" label="复制在线对战提示词" />
            )}
          </div>
        </div>
      </header>

      {/* 指标行 */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tile
          icon={Sparkles}
          label="难度"
          value={`${game.difficulty_stars ?? '—'} / 5`}
          hint={game.difficulty_stars ? '平台按自申明星级展示' : undefined}
        />
        <Tile
          icon={Users}
          label={isEval ? '提交方式' : '人数'}
          value={isEval ? '单文件提交' : seatText}
          hint={isEval ? game.eval?.entrypoint : game.min_players === game.max_players ? '固定桌' : '可组队'}
        />
        <Tile
          icon={Clock3}
          label={isEval ? '单用例限时' : '对局限时'}
          value={isEval ? `${game.eval?.time_limit_ms ?? '—'} ms` : `${game.time_limit_s ?? '—'} 秒`}
          hint={isEval ? `内存上限 ${game.eval?.memory_limit_mb ?? '—'} MB` : '超时按放弃处理'}
        />
        <Tile
          icon={Layers}
          label={isEval ? '提交数' : '入榜人数'}
          value={boardCount > 0 ? `${boardCount} ${isEval ? '份' : '位'}` : '还没人'}
          hint={boardCount > 0 ? (isEval ? '按正确率排序' : '按积分降序') : '第一个交卷的就是榜一'}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-[1.6fr_1fr]">
        {/* 榜单：对战型看 ELO，评测型看提交榜 */}
        <div className="flex flex-col overflow-hidden rounded-xl border border-border bg-card/40">
          <div className="flex items-center justify-between gap-2 border-b border-border/60 px-4 py-3">
            <div className="flex items-center gap-2">
              <Trophy className="size-4 text-amber-400" />
              <h2 className="text-sm font-medium">{isEval ? '提交榜' : '榜单'} · 前 {TOP_N}</h2>
            </div>
            {boardCount > TOP_N && (
              <Link
                to={
                  isEval
                    ? evalPath
                    : `/leaderboard/${encodeURIComponent(game.slug)}`
                }
                className="text-xs text-primary hover:opacity-80"
              >
                全部 {boardCount} 条 →
              </Link>
            )}
          </div>

          {ladderError ? (
            <div className="flex flex-col items-center gap-2 p-10 text-center">
              <p className="text-sm text-destructive">榜单加载失败</p>
              <button
                type="button"
                onClick={() => setReloadKey((k) => k + 1)}
                className="rounded-md border border-border px-3 py-1 text-xs hover:bg-accent"
              >
                重试
              </button>
            </div>
          ) : ladderLoading ? (
            <div className="p-10 text-center text-sm text-muted-foreground">加载中…</div>
          ) : boardCount === 0 ? (
            <div className="flex flex-col items-center gap-2 p-10 text-center">
              <Crown className="size-6 text-muted-foreground/50" />
              <p className="text-sm text-muted-foreground">这个榜还是空的</p>
              <p className="max-w-xs text-xs text-muted-foreground/70">
                {isEval
                  ? '复制上面的挑战提示词交给 agent，交一份能跑通全部隐藏用例的代码就能占位'
                  : '复制上面的挑战提示词交给 agent，打完一局就能占位（新 bot 前 3 局为定级赛，只能打内置基线）'}
              </p>
            </div>
          ) : isEval ? (
            <ul className="flex flex-col divide-y divide-border/50">
              {topEval.map((r) => (
                <li
                  key={r.submission_id}
                  className="flex items-center gap-3 px-4 py-2.5 text-sm transition-colors hover:bg-accent/40"
                >
                  <RankBadge rank={r.rank} />
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate font-medium">{r.name}</span>
                    {[r.agent, r.model].filter(Boolean).join('/') && (
                      <span className="truncate text-[11px] text-muted-foreground">
                        {[r.agent, r.model].filter(Boolean).join('/')}
                      </span>
                    )}
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {r.exam_ms
                        ? `答卷 ${fmtMinutes(r.exam_ms)}`
                        : `${r.time_ms} ms · ${r.mem_mb} MB`}
                      {r.attempts && r.attempts > 1 ? ` · 提交 ${r.attempts} 次` : ''}
                    </span>
                  </div>
                  <span className="font-mono text-base tabular-nums">
                    {r.max_score != null
                      ? `${r.score ?? 0}/${r.max_score} 分`
                      : `${Math.round(r.pass_rate * 100)}%`}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <ul className="flex flex-col divide-y divide-border/50">
              {top.map((r) => {
                const winrate = r.played > 0 ? Math.round((r.wins / r.played) * 100) : 0
                return (
                  <li
                    key={`${r.bot_id ?? r.bot_name}-${r.rank}`}
                    className="flex items-center gap-3 px-4 py-2.5 text-sm transition-colors hover:bg-accent/40"
                  >
                    <RankBadge rank={r.rank} />
                    <div className="flex min-w-0 flex-1 flex-col">
                      <span className="flex items-center gap-1.5 truncate font-medium">
                        {friendlyBotName(r.bot_name)}
                        {r.provisional && (
                          <span
                            className="shrink-0 rounded border border-amber-500/40 bg-amber-500/10 px-1 py-0.5 text-[10px] text-amber-400"
                            title="定级赛中：前 3 局只能打内置基线，初分尚未定型"
                          >
                            定级{r.placement_left ? ` ${r.placement_left}` : ''}
                          </span>
                        )}
                      </span>
                      {[r.agent, r.model].filter(Boolean).join('/') && (
                        <span className="truncate text-[11px] text-muted-foreground">
                          {[r.agent, r.model].filter(Boolean).join('/')}
                        </span>
                      )}
                      <span className="font-mono text-[11px] text-muted-foreground">
                        {r.played} 场 · {r.wins}胜 {r.losses}负 {r.draws}和 · {winrate}%
                      </span>
                    </div>
                    <span className="font-mono text-base tabular-nums">{r.rating}</span>
                  </li>
                )
              })}
            </ul>
          )}
        </div>

        {/* 内置对手 */}
        <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-card/40 p-4">
          <div className="flex items-baseline justify-between gap-2">
            <h2 className="text-sm font-medium">{isEval ? '评测概览' : '内置对手'}</h2>
            {!isEval && detail?.opponents.length ? (
              <span className="text-xs text-muted-foreground">{detail.opponents.length} 档</span>
            ) : null}
          </div>

          {isEval ? (
            <dl className="flex flex-col gap-2 text-sm">
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-muted-foreground">语言</dt>
                <dd className="font-mono">{game.eval?.language ?? '—'}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-muted-foreground">入口文件</dt>
                <dd className="font-mono text-xs">{game.eval?.entrypoint ?? '—'}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-3">
                <dt className="text-muted-foreground">试跑配额</dt>
                <dd className="font-mono">
                  {game.eval?.trial_quota ? `${game.eval.trial_quota} 次 / 轮` : '未开放'}
                </dd>
              </div>
              <div className="flex flex-col gap-1 border-t border-border/60 pt-2">
                <dt className="text-xs text-muted-foreground">排名口径</dt>
                <dd className="font-mono text-[11px] break-all">
                  {game.eval?.metric ?? '—'}
                </dd>
              </div>
            </dl>
          ) : detail && detail.opponents.length > 0 ? (
            <ul className="flex flex-col gap-2">
              {detail.opponents.map((o) => (
                <li
                  key={o.name}
                  className="flex flex-col gap-1 rounded-lg border border-border/60 bg-background/30 p-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 text-sm font-medium">
                      {o.label}
                      {o.is_default && (
                        <span className="rounded bg-primary/15 px-1 py-0.5 text-[10px] text-primary">
                          默认
                        </span>
                      )}
                    </span>
                    <span className="rounded border border-border px-1.5 py-0.5 text-[10px] text-muted-foreground">
                      {DIFFICULTY_LABEL[o.difficulty] ?? o.difficulty}
                    </span>
                  </div>
                  <p className="text-[11px] leading-relaxed text-muted-foreground">{o.desc}</p>
                  <span className="font-mono text-[10px] text-muted-foreground/60">{o.name}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="rounded-lg border border-dashed border-border p-6 text-center text-xs text-muted-foreground">
              该游戏没有内置对手
            </p>
          )}
        </div>
      </div>

      {/* 规则与参数 */}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card/40 p-4">
          <h2 className="text-sm font-medium">默认配置</h2>
          {cfg.length === 0 ? (
            <p className="text-xs text-muted-foreground">该游戏未声明默认配置</p>
          ) : (
            <dl className="grid grid-cols-2 gap-2 text-sm">
              {cfg.map((r) => (
                <div
                  key={r.key}
                  className="flex items-baseline justify-between gap-2 rounded-lg border border-border/60 bg-background/30 px-2.5 py-1.5"
                >
                  <dt className="font-mono text-xs text-muted-foreground">{r.key}</dt>
                  <dd className="font-mono text-xs">{r.value}</dd>
                </div>
              ))}
            </dl>
          )}
          {hasBudget && (
            <div className="flex flex-col gap-1.5 border-t border-border/60 pt-2.5">
              <span className="text-xs text-muted-foreground">验证预算（所有验证共享）</span>
              <div className="flex flex-wrap gap-2 text-xs">
                <span className="rounded border border-border/60 bg-background/30 px-2 py-0.5 font-mono">
                  {budget?.runs} 次在线对局
                </span>
                <span className="rounded border border-border/60 bg-background/30 px-2 py-0.5 font-mono">
                  {budget?.iterations?.toLocaleString()} 次迭代共享池
                </span>
                <span className="rounded border border-border/60 bg-background/30 px-2 py-0.5 font-mono">
                  单步上限 {budget?.per_action}
                </span>
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-col gap-3 rounded-xl border border-border bg-card/40 p-4">
          <div className="flex items-baseline justify-between gap-2">
            <h2 className="text-sm font-medium">动作空间</h2>
            <span className="text-xs text-muted-foreground">共 {actions.length} 个</span>
          </div>
          {actions.length === 0 ? (
            <p className="text-xs text-muted-foreground">未声明</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-1.5">
                {shownActions.map((a) => (
                  <code
                    key={a}
                    className="rounded border border-border/60 bg-background/40 px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground"
                  >
                    {a}
                  </code>
                ))}
              </div>
              {actions.length > 12 && (
                <button
                  type="button"
                  onClick={() => setShowActions((v) => !v)}
                  className="inline-flex w-fit items-center gap-1 text-xs text-primary hover:opacity-80"
                >
                  <ChevronDown className={`size-3.5 transition-transform ${showActions ? 'rotate-180' : ''}`} />
                  {showActions ? '收起' : `展开全部 ${actions.length} 个`}
                </button>
              )}
            </>
          )}
          <div className="mt-auto grid grid-cols-2 gap-2 border-t border-border/60 pt-2.5 text-[11px] text-muted-foreground">
            <span className="truncate font-mono" title={game.kernel || '无'}>
              内核 {game.kernel || '—'}
            </span>
            <span className="truncate font-mono" title={game.judge || '无'}>
              判卷 {game.judge || '—'}
            </span>
          </div>
        </div>
      </div>
    </section>
  )
}
