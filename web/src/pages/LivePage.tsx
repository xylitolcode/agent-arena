import { useCallback, useEffect, useRef, useState } from 'react'
import { GameView } from '@/components/GameView'
import { getBoard } from '@/games/boards/registry'
import { useGameViewDescriptor } from '@/games/descriptor'
import type { ViewFrame } from '@/games/types'
import { getApi } from '@/lib/api'
import type { LivePlayerState } from '@/lib/api'
import { connectLive } from '@/lib/api/live'
import { createMockLive } from '@/mocks/live'

const SLUG = 'grid-forage'
const SEAT_A = 'tier1_rule'
const SEAT_B = 'tier0_random'
const MAX_TICKS = 80

type Status = 'connecting' | 'running' | 'ended' | 'error'
type Conn = { close(): void }

export function LivePage() {
  const { descriptor, error: descError } = useGameViewDescriptor(SLUG)
  const [frame, setFrame] = useState<ViewFrame | null>(null)
  const [tick, setTick] = useState(0)
  const [players, setPlayers] = useState<LivePlayerState[]>([])
  const [seatNames, setSeatNames] = useState<Record<number, string>>({})
  const [events, setEvents] = useState<string[]>([])
  const [status, setStatus] = useState<Status>('connecting')
  const [scores, setScores] = useState<[number, number] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const connRef = useRef<Conn | null>(null)
  const runIdRef = useRef(0)

  const stopConn = useCallback(() => {
    connRef.current?.close()
    connRef.current = null
  }, [])

  const start = useCallback(() => {
    if (!descriptor) return
    const board = getBoard(descriptor.board)
    if (!board) {
      setStatus('error')
      setError(`未知渲染类型: ${descriptor.board}`)
      return
    }
    const runId = ++runIdRef.current
    stopConn()
    setFrame(null)
    setTick(0)
    setPlayers([])
    setEvents([])
    setScores(null)
    setError(null)
    setStatus('connecting')

    const api = getApi()
    const convert = (f: Parameters<typeof board.frameFromLiveState>[0]) =>
      board.frameFromLiveState(f, descriptor.size)
    const onState = (f: Parameters<typeof convert>[0]) => {
      if (runId !== runIdRef.current) return
      setTick(f.tick)
      setPlayers(f.players)
      setFrame(convert(f))
    }

    if (api.mode === 'mock') {
      const handle = createMockLive(
        (f) => {
          if (runId !== runIdRef.current) return
          onState(f)
          if (f.tick >= MAX_TICKS) setStatus('ended')
        },
        { intervalMs: 300, maxTicks: MAX_TICKS },
      )
      connRef.current = { close: () => handle.stop() }
      setStatus('running')
      return
    }

    api
      .createLiveSession({
        game_slug: SLUG,
        seat_a: SEAT_A,
        seat_b: SEAT_B,
        tick_rate_ms: 200,
        visibility: 'public',
      })
      .then((session) => {
        if (runId !== runIdRef.current) return
        setSeatNames(Object.fromEntries(session.seats.map((s) => [s.seat_index, s.bot_name])))
        setStatus('running')
        connRef.current = connectLive(session.session_id, {
          onState,
          onEvent: (f) => {
            if (runId !== runIdRef.current) return
            setEvents((prev) => [...prev, ...f.events].slice(-8))
          },
          onEnd: (f) => {
            if (runId !== runIdRef.current) return
            setScores(f.scores)
            setStatus('ended')
          },
          onClose: () => {
            if (runId !== runIdRef.current) return
            setStatus((s) => (s === 'ended' ? s : 'ended'))
          },
        })
      })
      .catch((e: unknown) => {
        if (runId !== runIdRef.current) return
        setStatus('error')
        setError(e instanceof Error ? e.message : String(e))
      })
  }, [descriptor, stopConn])

  useEffect(() => {
    if (!descriptor) return
    start()
    return () => {
      runIdRef.current += 1
      stopConn()
    }
  }, [descriptor, start, stopConn])

  const statusText =
    status === 'connecting'
      ? '连接中…'
      : status === 'running'
        ? '进行中'
        : status === 'ended'
          ? '已结束'
          : '连接失败'
  const statusColor =
    status === 'running'
      ? 'text-emerald-400'
      : status === 'ended'
        ? 'text-muted-foreground'
        : status === 'error'
          ? 'text-destructive'
          : 'text-amber-400'

  const seatLabel = (seat: number) => seatNames[seat] ?? `座位 ${seat}`
  const shownError = error ?? descError

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex items-center justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">观战</h1>
          <p className="text-sm text-muted-foreground">
            实时对局 · {getApi().mode === 'mock' ? 'mock 帧循环' : '真实 WS /ws/live'} ·{' '}
            {descriptor?.name ?? SLUG}
            {descriptor?.viewer ? ` · ${descriptor.viewer}` : ''}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className={`text-sm ${statusColor}`}>● {statusText}</span>
          <button
            type="button"
            onClick={start}
            className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
          >
            再来一局
          </button>
        </div>
      </header>

      {shownError && (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-4 text-sm text-destructive">
          {shownError}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
        {descriptor ? (
          <GameView descriptor={descriptor} frame={frame} />
        ) : (
          <div className="grid h-[352px] w-[352px] place-items-center rounded-lg border border-border bg-card/40 text-sm text-muted-foreground">
            加载游戏…
          </div>
        )}
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">tick</span>
            <span className="font-mono">{tick}</span>
          </div>
          <div className="flex flex-col gap-2">
            {players.map((p) => (
              <div
                key={p.seat}
                className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
              >
                <span className="flex items-center gap-2">
                  <span
                    className="inline-block size-2 rounded-full"
                    style={{ background: p.seat === 0 ? '#60a5fa' : '#f472b6' }}
                  />
                  {seatLabel(p.seat)}
                </span>
                <span className="font-mono">得分 {p.score}</span>
              </div>
            ))}
            {players.length === 0 && <p className="text-xs text-muted-foreground">等待玩家…</p>}
            {scores && (
              <p className="pt-1 text-xs text-emerald-400">
                终局比分 {scores[0]} : {scores[1]}
              </p>
            )}
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-xs text-muted-foreground">事件</span>
            <div className="max-h-24 overflow-auto rounded-md border border-border/60 p-2 font-mono text-xs text-muted-foreground">
              {events.length === 0 ? <span>—</span> : events.map((e, i) => <div key={i}>{e}</div>)}
            </div>
          </div>
          <p className="mt-auto text-xs text-muted-foreground">
            {getApi().mode === 'mock'
              ? '当前 mock 模式；切 VITE_API_MODE=http 即接真实 Live WS。'
              : '真实后端会话：POST /api/live/sessions → WS /ws/live/{session}。'}
          </p>
        </div>
      </div>
    </section>
  )
}
