import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { GameView } from '@/components/GameView'
import { getBoard } from '@/games/boards/registry'
import { useGameViewDescriptor } from '@/games/descriptor'
import type { ViewFrame } from '@/games/types'
import { getApi } from '@/lib/api'
import type { LivePlayerState } from '@/lib/api'
import { connectLive } from '@/lib/api/live'
import { friendlyBotName, seatName, translateEvent } from '@/lib/labels'

const DEFAULT_SEATS = { a: 'tier1_rule', b: 'tier0_random' }

// 合法动作的中文说法；没有映射的（如五子棋坐标 "H8"）原样显示
const ACTION_LABEL: Record<string, string> = {
  FOLD: '弃牌',
  CHECK: '过牌',
  CALL: '跟注',
  'RAISE:min': '最小加注',
  'RAISE:half': '半池加注',
  'RAISE:pot': '一池加注',
  'RAISE:allin': '全下',
  STAY: '过',
  UP: '上',
  DOWN: '下',
  LEFT: '左',
  RIGHT: '右',
  PASS: '不出',
  'BID:0': '不叫',
  'BID:1': '叫 1 分',
  'BID:2': '叫 2 分',
  'BID:3': '叫 3 分',
}

/** 牌类动作的可读说法：PLAY:TJQKA -> 出 TJQKA。其余按上面的词表，没映射的原样显示。 */
function actionLabel(a: string): string {
  if (a.startsWith('PLAY:')) return `出 ${a.slice(5)}`
  return ACTION_LABEL[a] ?? a
}

type Status = 'connecting' | 'running' | 'ended' | 'error'
type Conn = {
  close(): void
  sendAction(action: string): void
  sendJoin(seat?: number, role?: 'player' | 'viewer'): void
}
type Seats = { a: string; b: string }
type MyTurn = { legal: string[]; tick: number }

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
  // 会话 id 就是回放 id，终局后能直接跳回放
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  // 下场模式：自己坐 human 座位，轮到我就停表等我点
  const [playMode, setPlayMode] = useState(false)
  const [mySeat, setMySeat] = useState<number | null>(null)
  const [myTurn, setMyTurn] = useState<MyTurn | null>(null)
  const [submitting, setSubmitting] = useState(false)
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
    setSessionId(null)

    setMyTurn(null)
    setMySeat(null)
    const convert = (f: Parameters<typeof board.frameFromLiveState>[0]) =>
      board.frameFromLiveState(f, descriptor.size)
    const onState = (f: Parameters<typeof convert>[0]) => {
      if (runId !== runIdRef.current) return
      setTick(f.tick)
      setPlayers(f.players)
      setFrame(convert(f))
    }

    // 座位数按 manifest：min==max 的固定座位游戏（三人斗地主）整桌补齐同档对手，
    // 其余还是两人单挑。下场时第一席留给人。
    const nSeats = Math.max(2, Math.min(9, descriptor.maxPlayers ?? descriptor.minPlayers ?? 2))
    const table = Array.from({ length: nSeats }, () => seats.a)
    if (playMode) table[0] = 'human'
    getApi()
      .createLiveSession({
        game_slug: SLUG,
        seats: nSeats > 2 || playMode ? table : undefined,
        seat_a: seats.a,
        seat_b: seats.b,
        tick_rate_ms: playMode ? 120 : 200,
        visibility: 'public',
      })
      .then((session) => {
        if (runId !== runIdRef.current) return
        setSeatNames(
          Object.fromEntries(session.seats.map((s) => [s.seat_index, friendlyBotName(s.bot_name)])),
        )
        setStatus('running')
        setSessionId(session.session_id)
        connRef.current = connectLive(session.session_id, {
          onJoined: (seat, role) => {
            if (runId !== runIdRef.current) return
            if (role === 'player') {
              setMySeat(seat)
              setSeatNames((prev) => ({ ...prev, [seat]: '我' }))
            }
          },
          onYourTurn: (f) => {
            if (runId !== runIdRef.current) return
            setMyTurn({ legal: f.legal_actions, tick: f.tick })
            setSubmitting(false)
            setTick(f.tick)
            setPlayers(f.players)
            setFrame(convert({ ...f, type: 'state' } as never))
          },
          onState,
          onEvent: (f) => {
            if (runId !== runIdRef.current) return
            setEvents((prev) => [...prev, ...f.events].slice(-8))
          },
          onEnd: (f) => {
            if (runId !== runIdRef.current) return
            setScores(f.scores)
            // 终局帧自带完整快照（服务端就是 state 帧 + 结算字段），整帧喂给渲染器，
            // 否则牌桌的底池/街次/收池结果会在最后一帧丢掉
            if (f.board?.length || f.players?.length) {
              setFrame(convert({ ...f, type: 'state', you: 0, ts: Date.now() } as never))
            }
            setMyTurn(null)
            setStatus('ended')
          },
          onClose: () => {
            if (runId !== runIdRef.current) return
            setStatus((s) => (s === 'ended' ? s : 'ended'))
          },
        }, playMode ? 'player' : 'viewer')
      })
      .catch((e: unknown) => {
        if (runId !== runIdRef.current) return
        setStatus('error')
        setError(e instanceof Error ? e.message : String(e))
      })
  }, [descriptor, seats, stopConn, playMode])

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

  const submit = (action: string) => {
    setSubmitting(true)
    connRef.current?.sendAction(action)
  }
  // STAY 是引擎的「不是我回合」占位，别当按钮给人点
  const myActions = (myTurn?.legal ?? []).filter((a) => a !== 'STAY')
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
            onClick={() => setPlayMode((m) => !m)}
            className={`rounded-md px-3 py-1 text-sm ${
              playMode
                ? 'border border-emerald-500/50 text-emerald-400 hover:bg-emerald-500/10'
                : 'border border-border hover:bg-accent'
            }`}
          >
            {playMode ? '退出下场' : '我要下场'}
          </button>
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
          <GameView descriptor={descriptor} frame={frame} seatNames={seatNames} />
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
                <span className="font-medium">
                  {descriptor?.board === 'poker' ? `筹码 ${p.score}` : `得分 ${p.score}`}
                </span>
              </div>
            ))}
            {players.length === 0 && <p className="text-xs text-muted-foreground">等待玩家…</p>}
            {scores && (
              <p className="pt-1 text-xs text-emerald-400">终局比分 {scores.join(' : ')}</p>
            )}
            {status === 'ended' && sessionId && (
              <Link
                to={`/replay?match_id=${sessionId}&game=${SLUG}`}
                className="text-xs text-emerald-400 underline-offset-2 hover:underline"
              >
                看这一局的回放 →
              </Link>
            )}
          </div>
          {playMode && (
            <div
              className={`flex flex-col gap-2 rounded-md border p-3 ${
                myTurn ? 'border-emerald-500/50 bg-emerald-500/5' : 'border-border/60'
              }`}
            >
              <span className="text-xs text-muted-foreground">
                {status === 'ended'
                  ? '对局结束'
                  : mySeat == null
                    ? '正在占座…'
                    : myTurn
                      ? `轮到你（第 ${myTurn.tick} 拍）`
                      : '等对手出招…'}
              </span>
              {/* 斗地主一手能看到上百种合法出法，这里做成可滚动的动作池，别撑爆布局 */}
              <div className="flex max-h-40 flex-wrap gap-2 overflow-auto">
                {myActions.map((a) => (
                  <button
                    key={a}
                    type="button"
                    disabled={submitting}
                    onClick={() => submit(a)}
                    className="rounded-md border border-border px-2.5 py-1 text-xs hover:bg-accent disabled:opacity-40"
                  >
                    {actionLabel(a)}
                  </button>
                ))}
              </div>
              {myActions.length > 0 && (
                <span className="text-[11px] text-muted-foreground">共 {myActions.length} 个合法动作</span>
              )}
              {mySeat != null && (
                <span className="text-[11px] text-muted-foreground">我坐 {mySeat} 号位</span>
              )}
            </div>
          )}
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
