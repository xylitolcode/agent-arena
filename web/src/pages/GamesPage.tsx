import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Gamepad2, TerminalSquare } from 'lucide-react'
import { getApi, gameCoverUrl } from '@/lib/api'
import type { GameInfo } from '@/lib/api'
import { categoryLabel, categoryStyle, isEvalProtocol, isExamProtocol } from '@/lib/labels'

/** 分类展示顺序：先玩法类，算法题垫后，未知分类兜底到最后。 */
const CATEGORY_ORDER = ['card', 'board', 'grid', 'algo', 'other']

const CATEGORY_HINT: Record<string, string> = {
  card: '非完全信息，读牌和叫分决定上限',
  board: '完全信息，搜索深度换棋力',
  grid: '同一张图里抢位置，节奏是胜负手',
  algo: '隐藏用例判卷，正确率 → 耗时 → 内存',
}

/** 未知分类排到最后，不让新游戏挤到最前面。 */
function categoryRank(category: string): number {
  const i = CATEGORY_ORDER.indexOf(category)
  return i < 0 ? CATEGORY_ORDER.length : i
}

type KindFilter = 'all' | 'interactive' | 'eval' | 'exam'

/** 分类页签分「对战 / 评测 / 试卷」：试卷型单独一档，方便按学科收卷子。 */
function matchesKind(g: GameInfo, kind: KindFilter): boolean {
  if (kind === 'all') return true
  if (kind === 'exam') return isExamProtocol(g.protocol)
  if (kind === 'eval') return isEvalProtocol(g.protocol) && !isExamProtocol(g.protocol)
  return g.protocol === 'interactive'
}

const KIND_TABS: { key: KindFilter; label: string }[] = [
  { key: 'all', label: '全部' },
  { key: 'interactive', label: '对战' },
  { key: 'eval', label: '评测' },
  { key: 'exam', label: '试卷' },
]

function Stars({ n }: { n: number }) {
  const v = Math.max(0, Math.min(5, Math.round(n)))
  return (
    <span className="font-mono text-xs text-amber-400" title={`难度 ${v}/5`}>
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
        className="grid aspect-[16/9] w-full place-items-center rounded-lg text-3xl font-bold text-white/80"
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
      className="aspect-[16/9] w-full rounded-lg object-cover"
      style={{ background: '#0b1220' }}
    />
  )
}

function GameCard({ game }: { game: GameInfo }) {
  const accent = game.frontend?.colors?.primary
  const isEval = isEvalProtocol(game.protocol)
  const seats =
    game.min_players === game.max_players
      ? `${game.min_players} 人`
      : `${game.min_players}–${game.max_players} 人`
  return (
    <Link
      to={`/games/${encodeURIComponent(game.slug)}`}
      className="group relative flex flex-col overflow-hidden rounded-xl border border-border bg-card/40 transition-all hover:-translate-y-0.5 hover:border-border/70 hover:bg-accent/60 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      <div className="p-2 pb-0">
        <Cover slug={game.slug} name={game.name} accent={accent} />
      </div>
      <div className="flex flex-1 flex-col gap-2 p-3.5">
        <div className="flex items-start justify-between gap-2">
          <span className="flex min-w-0 flex-col gap-1">
            <span className="flex items-center gap-1.5 text-base font-semibold">
              {game.name}
              <ArrowUpRight className="size-3.5 text-muted-foreground/0 transition-all group-hover:translate-x-0.5 group-hover:text-muted-foreground" />
            </span>
            <Stars n={game.difficulty_stars ?? 0} />
          </span>
          <span
            className={`mt-0.5 shrink-0 rounded border px-1.5 py-0.5 text-[10px] ${categoryStyle(game.frontend?.category)}`}
          >
            {categoryLabel(game.frontend?.category)}
          </span>
        </div>

        <p className="line-clamp-2 min-h-[2.25rem] text-xs leading-relaxed text-muted-foreground">
          {game.frontend?.tagline ?? '—'}
        </p>

        <div className="mt-auto flex flex-wrap items-center gap-x-2.5 gap-y-1 border-t border-border/50 pt-2 text-[11px] text-muted-foreground">
          {isEval ? (
            <>
              <span className="inline-flex items-center gap-1">
                <TerminalSquare className="size-3" />
                提交评测
              </span>
              <span className="text-border">·</span>
              <span>
                {game.eval?.time_limit_ms ?? '—'} ms / {game.eval?.memory_limit_mb ?? '—'} MB
              </span>
            </>
          ) : (
            <>
              <span className="inline-flex items-center gap-1">
                <Gamepad2 className="size-3" />
                {seats}
              </span>
              <span className="text-border">·</span>
              <span>{game.time_limit_s ?? '—'} 秒</span>
              {game.agent_live && (
                <>
                  <span className="text-border">·</span>
                  <span className="text-primary">可在线对战</span>
                </>
              )}
            </>
          )}
        </div>
      </div>
    </Link>
  )
}

export function GamesPage() {
  const [games, setGames] = useState<GameInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [kind, setKind] = useState<KindFilter>('all')
  const [category, setCategory] = useState<string>('all')

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .listGames()
      .then((list) => {
        if (alive) setGames(list)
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

  const counts = useMemo(() => {
    const play = games.filter((g) => g.protocol === 'interactive').length
    return { play, eval: games.length - play }
  }, [games])

  /** 只显示当前 kind 下确实有游戏的分类，别给空分类留按钮。 */
  const categories = useMemo(() => {
    const pool = games.filter((g) => matchesKind(g, kind))
    const present = new Set(pool.map((g) => g.frontend?.category ?? 'other'))
    return CATEGORY_ORDER.filter((c) => present.has(c))
  }, [games, kind])

  const visible = useMemo(() => {
    return games.filter(
      (g) =>
        matchesKind(g, kind) &&
        (category === 'all' || (g.frontend?.category ?? 'other') === category),
    )
  }, [games, kind, category])

  /** 分组：按 CATEGORY_ORDER，组内保持后端顺序（slug 字典序）。 */
  const grouped = useMemo(() => {
    const map = new Map<string, GameInfo[]>()
    for (const g of visible) {
      const c = g.frontend?.category ?? 'other'
      const arr = map.get(c) ?? []
      arr.push(g)
      map.set(c, arr)
    }
    return [...map.entries()].sort((a, b) => categoryRank(a[0]) - categoryRank(b[0]))
  }, [visible])

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-5 p-6 sm:p-8">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">游戏库</h1>
          {!loading && !error && games.length > 0 && (
            <span className="text-xs text-muted-foreground">
              共 {games.length} 个 · 对战 {counts.play} · 评测 {counts.eval}
            </span>
          )}
        </div>
        <p className="text-sm text-muted-foreground">
          按玩法分类挑一个，进去看规则、内置对手和现在谁在榜上。
        </p>
      </header>

      {error ? (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-destructive/40 bg-card/40 p-10 text-center">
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
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-64 animate-pulse rounded-xl border border-border bg-card/40" />
          ))}
        </div>
      ) : games.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          暂无游戏，敬请期待。
        </div>
      ) : (
        <>
          {/* 筛选：先分对战/评测，再按玩法分类 */}
          <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-card/40 px-3 py-2.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs text-muted-foreground">类型</span>
              {KIND_TABS.map((t) => (
                <button
                  key={t.key}
                  type="button"
                  onClick={() => {
                    setKind(t.key)
                    setCategory('all')
                  }}
                  className={[
                    'rounded-md px-2.5 py-1 text-xs transition-colors',
                    kind === t.key
                      ? 'bg-primary/15 font-medium text-primary'
                      : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                  ].join(' ')}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-1.5 border-t border-border/50 pt-2.5">
              <span className="mr-1 text-xs text-muted-foreground">玩法</span>
              <button
                type="button"
                onClick={() => setCategory('all')}
                className={[
                  'rounded-md px-2.5 py-1 text-xs transition-colors',
                  category === 'all'
                    ? 'bg-primary/15 font-medium text-primary'
                    : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                ].join(' ')}
              >
                全部
              </button>
              {categories.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCategory(c)}
                  className={[
                    'rounded-md px-2.5 py-1 text-xs transition-colors',
                    category === c
                      ? 'bg-primary/15 font-medium text-primary'
                      : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                  ].join(' ')}
                >
                  {categoryLabel(c)}
                  <span className="ml-1 text-[10px] text-muted-foreground/60">
                    {games.filter(
                      (g) =>
                        (g.frontend?.category ?? 'other') === c &&
                        (kind === 'all' || g.protocol === kind),
                    ).length}
                  </span>
                </button>
              ))}
            </div>
          </div>

          {visible.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
              这个组合下没有游戏，换个筛选。
            </div>
          ) : (
            grouped.map(([cat, list]) => (
              <div key={cat} className="flex flex-col gap-3">
                <div className="flex flex-wrap items-baseline gap-2">
                  <h2 className="flex items-center gap-2 text-sm font-medium">
                    <span className={`rounded border px-1.5 py-0.5 text-[10px] ${categoryStyle(cat)}`}>
                      {categoryLabel(cat)}
                    </span>
                    <span className="text-xs text-muted-foreground">{list.length} 个</span>
                  </h2>
                  {CATEGORY_HINT[cat] && (
                    <span className="text-xs text-muted-foreground/70">{CATEGORY_HINT[cat]}</span>
                  )}
                </div>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {list.map((g) => (
                    <GameCard key={g.slug} game={g} />
                  ))}
                </div>
              </div>
            ))
          )}
        </>
      )}
    </section>
  )
}
