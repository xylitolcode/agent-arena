import { useEffect, useMemo, useState } from 'react'
import { GameView } from '@/components/GameView'
import { getGame } from '@/games/registry'
import { getApi } from '@/lib/api'
import type { ReplayMeta } from '@/lib/api'
import { MOCK_REPLAY } from '@/mocks/replay'

const SLUG = 'grid-forage'

export function ReplayPage() {
  const [meta, setMeta] = useState<ReplayMeta | null>(null)
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [error, setError] = useState<string | null>(null)

  const replay = MOCK_REPLAY
  const turns = replay.turns
  const total = turns.length

  useEffect(() => {
    if (replay.format !== 'arena-replay') {
      setError(`不支持的格式: ${String(replay.format)}`)
      return
    }
    if (typeof replay.version !== 'number') {
      setError('缺少 version 字段')
      return
    }
    getApi()
      .getReplayMeta('m_demo1')
      .then(setMeta)
      .catch(() => {})
  }, [replay])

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

  const plugin = getGame(SLUG)
  const frame = useMemo(() => {
    const turn = turns[index]
    if (!turn || !plugin?.frameFromReplayTurn) return null
    return plugin.frameFromReplayTurn(turn)
  }, [index, turns, plugin])

  const clampIndex = (i: number) => Math.min(Math.max(0, i), Math.max(0, total - 1))
  const cur = turns[index]

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">回放</h1>
        <p className="text-sm text-muted-foreground">自包含 replay JSON 查看器 · gameVersion {replay.gameVersion}</p>
      </header>

      {error ? (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-6 text-sm text-destructive">
          {error}
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
          <GameView slug={SLUG} frame={frame} />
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
                  <span className="font-mono">得分 {replay.results.scores[b.seat] ?? 0}</span>
                </div>
              ))}
            </div>
            {meta && (
              <p className="mt-auto font-mono text-xs text-muted-foreground">
                match {meta.match_id} · seed {meta.seed} · {meta.hash_alg}
              </p>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
