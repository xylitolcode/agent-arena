import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { GameView } from '@/components/GameView'
import { getBoard } from '@/games/boards/registry'
import { useGameViewDescriptor } from '@/games/descriptor'
import type { ViewFrame } from '@/games/types'
import { getApi } from '@/lib/api'
import type { LivePlayerState } from '@/lib/api'
import { connectLive } from '@/lib/api/live'
import { friendlyBotName, seatName, translateEvent } from '@/lib/labels'

const DEFAULT_SEATS = { a: 'tier1_rule', b: 'tier0_random' }

type Status = 'connecting' | 'running' | 'ended' | 'error'
type Conn = { close(): void }
type Seats = { a: string; b: string }

export function LivePage() {
  const [searchParams] = useSearchParams()
  // 游戏由 ?game= 指定，缺省 grid-forage；双方座位取该游戏 manifest 的内置对手。
  const SLUG = searchParams.get('game') || 'grid-forage'
  const { descriptor, error: descError } = useGameViewDescriptor(SLUG)
  const [seats, setSeats] = useState<Seats | null>(
    SLUG === 'grid-forage' ? DEFAULT_SEATS : null,
  )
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

  // 换游戏时重新解析座位：默认档 vs 另一档（同游戏内置对手）
  useEffect(() => {
    let alive = true
    if (SLUG === 'grid-forage') {
      setSeats(DEFAULT_SEATS)
      return
    }
    setSeats(null)
    getApi()
      .listOpponents(SLUG)
      .then((list) => {
        if (!alive || list.length === 0) return
        const first = list.find((o) => o.is_default) ?? list[0]
        const second = list.find((o) => o.name !== first.name) ?? first
        setSeats({ a: first.name, b: second.name })
      })
      .catch(() => {
        /* 解析失败保持 null，页面提示等待玩家 */
      })
    return () => {
      alive = false
    }
  }, [SLUG])

  const stopConn = useCallback(() => {
    connRef.current?.close()
    connRef.current = null
  }, [])

  const start = useCallback(() => {
    if (!descriptor || !seats) return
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

    const convert = (f: Parameters<typeof board.frameFromLiveState>[0]) =>
      board.frameFromLiveState(f, descriptor.size)
    const onState = (f: Parameters<typeof convert>[0]) => {
      if (runId !== runIdRef.current) return
      setTick(f.tick)
      setPlayers(f.players)
      setFrame(convert(f))
    }

    getApi()
      .createLiveSession({
        game_slug: SLUG,
        seat_a: seats.a,
        seat_b: seats.b,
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
            // 终局帧自带快照：补渲染最后一手/胜负线
            if (f.board?.length) {
              setFrame(
                convert({
                  type: 'state',
                  tick: f.tick ?? 0,
                  you: 0,
                  players: f.players ?? [],
                  food: f.food ?? [],
                  ts: Date.now(),
                  size: f.size,
                  board: f.board,
                  turn: f.turn,
                  last_move: f.last_move,
                  win_line: f.win_line,
                  winner: f.winner,
                }),
              )
            }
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
  }, [descriptor, seats, stopConn])

  useEffect(() => {
    if (!descriptor || !seats) return
    start()
    return () => {
      runIdRef.current += 1
      stopConn()
    }
  }, [descriptor, seats, start, stopConn])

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

  const seatLabel = (seat: number) =>
    seatNames[seat] ? friendlyBotName(seatNames[seat]) : seatName(seat)
  const shownError = error ?? descError

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex items-center justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">观战</h1>
          <p className="text-sm text-muted-foreground">
            实时对局 · {descriptor?.name ?? '加载中'}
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
            <span className="text-muted-foreground">回合</span>
            <span className="font-medium">{tick}</span>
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
                <span className="font-medium">得分 {p.score}</span>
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
            <div className="max-h-24 overflow-auto rounded-md border border-border/60 p-2 text-xs text-muted-foreground">
              {events.length === 0 ? (
                <span>—</span>
              ) : (
                events.map((e, i) => <div key={i}>{translateEvent(e)}</div>)
              )}
            </div>
          </div>
          <p className="mt-auto text-xs text-muted-foreground">对局实时同步，结束后可直接查看回放。</p>
        </div>
      </div>
    </section>
  )
}
