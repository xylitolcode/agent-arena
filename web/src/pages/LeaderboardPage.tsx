import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { getApi } from '@/lib/api'
import type { GameInfo, LadderRow } from '@/lib/api'
import { friendlyBotName } from '@/lib/labels'

type SortDir = 'asc' | 'desc'

export function LeaderboardPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  /** 从游戏详情页跳过来会带 ?game=slug；没有就落到第一个游戏。 */
  const presetGame = searchParams.get('game') ?? ''
  const [games, setGames] = useState<GameInfo[]>([])
  const [slug, setSlug] = useState('')
  const [rows, setRows] = useState<LadderRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [sortDir, setSortDir] = useState<SortDir>('desc')
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let alive = true
    getApi()
      .listGames()
      .then((gs) => {
        if (!alive) return
        setGames(gs)
        setSlug((prev) => prev || gs.find((g) => g.slug === presetGame)?.slug || gs[0]?.slug || '')
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '游戏列表加载失败')
      })
    return () => {
      alive = false
    }
  }, [reloadKey, presetGame])

  useEffect(() => {
    if (!slug) return
    let alive = true
    setLoading(true)
    setError(null)
    getApi()
      .getLadder(slug)
      .then((data) => {
        if (alive) setRows(data)
      })
      .catch((e: unknown) => {
        if (alive) setError(e instanceof Error ? e.message : '加载失败')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [slug, reloadKey])

  const sorted = useMemo(() => {
    const copy = rows.slice()
    copy.sort((a, b) => (sortDir === 'desc' ? b.rating - a.rating : a.rating - b.rating))
    return copy
  }, [rows, sortDir])

  const gameName = games.find((g) => g.slug === slug)?.name ?? ''

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">榜单</h1>
          <p className="text-sm text-muted-foreground">积分排行榜 · {gameName || '—'}</p>
        </div>
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          游戏
          <select
            value={slug}
            onChange={(e) => {
              setSlug(e.target.value)
              setSearchParams({ game: e.target.value }, { replace: true })
            }}
            className="rounded-md border border-border bg-card px-2 py-1 text-foreground"
          >
            {games.map((g) => (
              <option key={g.slug} value={g.slug}>
                {g.name}
              </option>
            ))}
          </select>
        </label>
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
      ) : sorted.length === 0 ? (
        <div className="rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          暂无榜单数据
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-card/60 text-muted-foreground">
              <tr>
                <th className="px-3 py-2 text-left font-medium">#</th>
                <th className="px-3 py-2 text-left font-medium">选手</th>
                <th className="px-3 py-2 text-right font-medium">
                  <button
                    type="button"
                    onClick={() => setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))}
                    className="inline-flex items-center gap-1 hover:text-foreground"
                  >
                    积分 {sortDir === 'desc' ? '↓' : '↑'}
                  </button>
                </th>
                <th className="px-3 py-2 text-right font-medium">场次</th>
                <th className="px-3 py-2 text-right font-medium">胜</th>
                <th className="px-3 py-2 text-right font-medium">负</th>
                <th className="px-3 py-2 text-right font-medium">和</th>
                <th className="hidden px-3 py-2 text-right font-medium sm:table-cell">胜率</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r, i) => {
                const winrate = r.played > 0 ? Math.round((r.wins / r.played) * 100) : 0
                return (
                  <tr key={`${r.bot_name}-${i}`} className="border-t border-border/60">
                    <td className="px-3 py-2 font-mono text-muted-foreground">{r.rank}</td>
                    <td className="px-3 py-2 font-medium">
                      {friendlyBotName(r.bot_name)}
                      {r.provisional && (
                        <span
                          className="ml-2 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 align-middle text-[10px] text-amber-400"
                          title="定级赛中：前 3 局只能打内置基线，初分尚未定型"
                        >
                          定级中{r.placement_left ? ` ${r.placement_left} 局` : ''}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-right font-mono">{r.rating}</td>
                    <td className="px-3 py-2 text-right font-mono text-muted-foreground">{r.played}</td>
                    <td className="px-3 py-2 text-right font-mono text-emerald-400">{r.wins}</td>
                    <td className="px-3 py-2 text-right font-mono text-rose-400">{r.losses}</td>
                    <td className="px-3 py-2 text-right font-mono text-muted-foreground">{r.draws}</td>
                    <td className="hidden px-3 py-2 text-right font-mono text-muted-foreground sm:table-cell">
                      {winrate}%
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
