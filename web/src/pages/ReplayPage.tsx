import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { GameView } from '@/components/GameView'
import { getBoard } from '@/games/boards/registry'
import { useGameViewDescriptor } from '@/games/descriptor'
import type { ViewFrame } from '@/games/types'
import { getApi } from '@/lib/api'
import type { ReplayMeta } from '@/lib/api'
import type { ArenaReplay } from '@/types'

export function ReplayPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const matchId = searchParams.get('match_id')
  // 游戏由 ?game= 指定，缺省回退 grid-forage：同一套回放查看器按 board 类型换渲染器。
  const SLUG = searchParams.get('game') || 'grid-forage'
  const { descriptor, error: descError } = useGameViewDescriptor(SLUG)

  const [meta, setMeta] = useState<ReplayMeta | null>(null)
  const [replay, setReplay] = useState<ArenaReplay | null>(null)
  const [loading, setLoading] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [input, setInput] = useState(matchId ?? '')

  useEffect(() => {
    setInput(matchId ?? '')
    setPlaying(false)
    setIndex(0)
    setError(null)
    setNotice(null)
    setMeta(null)

    if (!matchId) {
      setReplay(null)
      setLoading(false)
      return
    }

    setReplay(null)
    setLoading(true)
    let alive = true
    const api = getApi()
    api
      .getReplayMeta(matchId)
      .then((m) => {
        if (alive) setMeta(m)
      })
      .catch(() => {
        /* meta 缺失不阻断，body 可能仍可取 */
      })
    api
      .getReplayBody(matchId)
      .then((body) => {
        if (!alive) return
        setReplay(body)
      })
      .catch((e: unknown) => {
        if (!alive) return
        setReplay(null)
        setNotice(e instanceof Error ? e.message : `回放 ${matchId} 加载失败`)
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [matchId])

  useEffect(() => {
    if (!replay) {
      setError(null)
    } else if (replay.format !== 'arena-replay') {
      setError(`不支持的格式: ${String(replay.format)}`)
    } else if (typeof replay.version !== 'number') {
      setError('缺少 version 字段')
    } else {
      setError(null)
    }
  }, [replay])

  const turns = replay?.turns ?? []
  const total = turns.length

  useEffect(() => {
    if (!playing) return
    const ms = Math.max(120, 700 / speed)
    const timer = setInterval(() => {
      setIndex((i) => Math.min(i + 1, Math.max(0, total - 1)))
    }, ms)
    return () => clearInterval(timer)
  }, [playing, speed, total])

  useEffect(() => {
    if (playing && index >= total - 1) setPlaying(false)
  }, [playing, index, total])

  const frame = useMemo<ViewFrame | null>(() => {
    const turn = turns[index]
    if (!turn || !descriptor) return null
    const board = getBoard(descriptor.board)
    if (!board) return null
    return board.frameFromReplayTurn(turn, descriptor.size)
  }, [index, turns, descriptor])

  const clampIndex = (i: number) => Math.min(Math.max(0, i), Math.max(0, total - 1))
  const cur = turns[index]

  function loadById(e: FormEvent) {
    e.preventDefault()
    const v = input.trim()
    const game = searchParams.get('game')
    setSearchParams(v ? { match_id: v, ...(game ? { game } : {}) } : {})
  }

  const shownError = error ?? descError

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold tracking-tight">回放</h1>
            <p className="text-sm text-muted-foreground">
              自包含 replay JSON 查看器 · {descriptor?.name ?? SLUG}
              {replay ? ` · gameVersion ${replay.gameVersion}` : ''}
              {matchId && <span className="text-emerald-400"> · {matchId}</span>}
            </p>
          </div>
          <form onSubmit={loadById} className="flex items-center gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="输入 match_id 加载"
              className="w-44 rounded-md border border-border bg-background px-2 py-1 font-mono text-xs"
            />
            <button
              type="submit"
              className="rounded-md border border-border px-2 py-1 text-xs hover:bg-accent"
            >
              加载
            </button>
          </form>
        </div>
        {notice && (
          <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-2 text-xs text-amber-300">
            {notice}
          </div>
        )}
      </header>

      {shownError ? (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-6 text-sm text-destructive">
          {shownError}
        </div>
      ) : !replay ? (
        <div className="grid min-h-64 place-items-center rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          {loading
            ? '正在加载回放…'
            : matchId
              ? '回放加载失败，请检查 match_id 或稍后重试。'
              : '输入 match_id 加载回放；也可从挑战结果页跳转。'}
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
          {descriptor ? (
            <GameView descriptor={descriptor} frame={frame} />
          ) : (
            <div className="grid h-[352px] w-[352px] place-items-center rounded-lg border border-border bg-card/40 text-sm text-muted-foreground">
              加载游戏…
            </div>
          )}
          <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setIndex(clampIndex(index - 1))}
                className="rounded-md border border-border px-2 py-1 text-sm hover:bg-accent"
              >
                ‹
              </button>
              <button
                type="button"
                onClick={() => setPlaying((p) => !p)}
                className="rounded-md bg-primary px-3 py-1 text-sm font-medium text-primary-foreground hover:opacity-90"
              >
                {playing ? '暂停' : '播放'}
              </button>
              <button
                type="button"
                onClick={() => setIndex(clampIndex(index + 1))}
                className="rounded-md border border-border px-2 py-1 text-sm hover:bg-accent"
              >
                ›
              </button>
              <select
                value={speed}
                onChange={(e) => setSpeed(Number(e.target.value))}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              >
                <option value={0.5}>0.5×</option>
                <option value={1}>1×</option>
                <option value={2}>2×</option>
              </select>
              <span className="ml-auto font-mono text-xs text-muted-foreground">
                turn {cur?.t ?? 0} / {Math.max(0, total - 1)}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={Math.max(0, total - 1)}
              value={index}
              onChange={(e) => setIndex(Number(e.target.value))}
              className="w-full accent-[var(--primary)]"
            />
            <div className="flex flex-col gap-2">
              {replay.bots.map((b) => (
                <div
                  key={b.seat}
                  className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
                >
                  <span className="flex items-center gap-2">
                    <span
                      className="inline-block size-2 rounded-full"
                      style={{ background: b.seat === 0 ? '#60a5fa' : '#f472b6' }}
                    />
                    {b.name}
                  </span>
                  <span className="font-mono">比分 {replay.results.scores[b.seat] ?? 0}</span>
                </div>
              ))}
            </div>
            {meta && (
              <p className="mt-auto font-mono text-xs text-muted-foreground">
                match {meta.match_id} · seed {meta.seed} · {meta.hash_alg} · {meta.turns} turns
              </p>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
