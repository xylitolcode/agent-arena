import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChatPanel, type ChatSeat } from '@/components/ChatPanel'
import { CastPanel } from '@/components/CastPanel'
import { GameView } from '@/components/GameView'
import { getBoard } from '@/games/boards/registry'
import { useDefaultGameSlug, useGameViewDescriptor } from '@/games/descriptor'
import {
  adaptViewFrameLive,
  hasGameRenderer,
  loadGameAdapt,
  loadGameLabels,
  type GameAdapt,
  type GameLabels,
} from '@/games/sandbox'
import type { ViewFrame } from '@/games/types'
import { getApi } from '@/lib/api'
import type {
  ChatMessage,
  LiveCastFrame,
  LiveRoom,
  LiveSeatInfo,
  LiveStateFrame,
  LivePlayerState,
  Opponent,
} from '@/lib/api/types'
import { connectLiveResilient, type LiveConn, type LiveConnState } from '@/lib/api/live'
import { getGuestId } from '@/lib/guest'
import { DIFFICULTY_LABEL, friendlyBotName, seatName, translateEvent } from '@/lib/labels'

// 队伍配色（2v2/3v3 通用）；自由混战按下标轮转
const TEAM_COLORS = ['#38bdf8', '#fb7185', '#a78bfa', '#34d399', '#f59e0b', '#22d3ee']
const SEAT_COLORS = ['#60a5fa', '#f472b6', '#a78bfa', '#34d399', '#f59e0b', '#22d3ee']

type Status = 'connecting' | 'running' | 'ended' | 'error'
type MyTurn = { legal: string[]; tick: number }

export function LivePage() {
  const [searchParams] = useSearchParams()
  const sessionParam = searchParams.get('session')
  const watchMode = Boolean(sessionParam)
  const gameParam = searchParams.get('game')

  // 被观战的游戏 slug：创建模式来自 ?game（缺省从 /api/games 推导）；观战模式先从 ?session 拿到会话再回填。
  const [slug, setSlug] = useState<string>(gameParam || '')
  const { descriptor, error: descError } = useGameViewDescriptor(slug)
  const defaultSlug = useDefaultGameSlug(gameParam || null)

  const [spawnOpponents, setSpawnOpponents] = useState<Opponent[]>([])
  // 开一局 bot 互打：每个座位单独选内置档位（空 = 还没解析出对手）
  const [spawnPicks, setSpawnPicks] = useState<string[]>([])
  // 原始帧（state / your_turn / end 同形）：用 useMemo 归一到 ViewFrame，避免依赖 descriptor 时机
  const [raw, setRaw] = useState<LiveStateFrame | null>(null)
  const [players, setPlayers] = useState<LivePlayerState[]>([])
  const [roster, setRoster] = useState<LiveSeatInfo[]>([])
  // 有 cast（解说）座才显示解说栏；没有就完全不渲染，其他游戏零影响。
  const hasCastSeat = roster.some((s) => s.kind === 'cast')
  const [seatNames, setSeatNames] = useState<Record<number, string>>({})
  const [events, setEvents] = useState<string[]>([])
  const [status, setStatus] = useState<Status>('connecting')
  const [connState, setConnState] = useState<LiveConnState>('connecting')
  const [connAttempt, setConnAttempt] = useState(0)
  const [scores, setScores] = useState<number[] | null>(null)
  const [teamResult, setTeamResult] = useState<{
    scores?: Record<string, number>
    winner?: string | null
  } | null>(null)
  const [sessionId, setSessionId] = useState<string | null>(sessionParam)
  const [bigBoard, setBigBoard] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // 浏览态：没带 ?session 时先看「正在进行的对局」列表，不自动开新局。
  // spawn=true 才走原来的「自己开一局 bot 互打」，避免一进页面就凭空开一局。
  const [spawn, setSpawn] = useState(false)
  const [rooms, setRooms] = useState<LiveRoom[]>([])
  const [gameNames, setGameNames] = useState<Record<string, string>>({})
  const [roomsError, setRoomsError] = useState<string | null>(null)
  // 下场模式（仅创建模式）：自己坐 human 座位，轮到我就停表等我点
  const [playMode, setPlayMode] = useState(false)
  const [mySeat, setMySeat] = useState<number | null>(null)
  const [myTurn, setMyTurn] = useState<MyTurn | null>(null)
  const [submitting, setSubmitting] = useState(false)
  // 聊天：当前游客身份、座位表（含 owner_id）、我占的座位、WS 累计聊天帧
  const myOwner = useMemo(() => `guest:${getGuestId()}`, [])
  const [chatSeats, setChatSeats] = useState<ChatSeat[]>([])
  const [chatSeat, setChatSeat] = useState<number | null>(null)
  const [chatLog, setChatLog] = useState<ChatMessage[]>([])
  // 解说席（cast）：公开解说流水（仅当房间有 cast 座时才显示/拉取）
  const [casts, setCasts] = useState<LiveCastFrame[]>([])
  const connRef = useRef<LiveConn | null>(null)
  const runIdRef = useRef(0)

  // 牌桌大屏：Esc 退出，打开时锁住页面滚动（否则背景还在滚）
  useEffect(() => {
    if (!bigBoard) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setBigBoard(false)
    }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
    }
  }, [bigBoard])

  const stopConn = useCallback(() => {
    connRef.current?.close()
    connRef.current = null
  }, [])

  const resetBoardState = useCallback(() => {
    setRaw(null)
    setPlayers([])
    setEvents([])
    setScores(null)
    setTeamResult(null)
    setMyTurn(null)
    setMySeat(null)
    setSubmitting(false)
    setError(null)
    setCasts([])
  }, [])

  // 建立（或重建）到某个会话的 WS 连接；观战默认断线自动重连。
  const attach = useCallback(
    (sid: string, role: 'player' | 'viewer', seatOpt?: number, guestOpt?: string) => {
      stopConn()
      const runId = ++runIdRef.current
      setConnState('connecting')
      setConnAttempt(0)
      connRef.current = connectLiveResilient(
        sid,
        {
          onConnectionState: (st, attempt) => {
            if (runId !== runIdRef.current) return
            setConnState(st)
            setConnAttempt(attempt)
            if (st === 'open') setStatus((s) => (s === 'ended' ? s : 'running'))
          },
          onJoined: (seat, r, info) => {
            if (runId !== runIdRef.current) return
            if (r === 'player') {
              setMySeat(seat)
              setSeatNames((prev) => ({ ...prev, [seat]: '我' }))
            }
            // 房间还没全员 ready：先挂着等开局
            if (info.waiting) setStatus('connecting')
          },
          onYourTurn: (f) => {
            if (runId !== runIdRef.current) return
            setMyTurn({ legal: f.legal_actions, tick: f.tick })
            setSubmitting(false)
            setPlayers(f.players)
            setRaw(f as unknown as LiveStateFrame)
          },
          onState: (f) => {
            if (runId !== runIdRef.current) return
            setRaw(f)
            setPlayers(f.players)
          },
          onEvent: (f) => {
            if (runId !== runIdRef.current) return
            setEvents((prev) => [...prev, ...f.events].slice(-12))
          },
          onChat: (f) => {
            if (runId !== runIdRef.current) return
            setChatLog((prev) => (prev.some((m) => m.id === f.id) ? prev : [...prev, f]))
          },
          onCast: (f) => {
            if (runId !== runIdRef.current) return
            // 重连会重发快照：按 seq 去重，按 seq 升序合并
            setCasts((prev) => {
              if (prev.some((c) => c.seq === f.seq)) return prev
              return [...prev, f].sort((a, b) => a.seq - b.seq)
            })
          },
          onEnd: (f) => {
            if (runId !== runIdRef.current) return
            setScores(Array.isArray(f.scores) ? f.scores : null)
            setTeamResult({ scores: f.team_scores, winner: f.winner_team ?? null })
            // 终局帧自带完整快照，整帧喂给渲染器，否则最后一张牌/结算会丢
            if (f.players?.length || f.board?.length || f.size != null) {
              setRaw({ ...(f as unknown as LiveStateFrame), type: 'state', you: 0, ts: Date.now() })
              setPlayers(f.players ?? [])
            }
            setMyTurn(null)
            setStatus('ended')
          },
          onClose: () => {
            /* 连接状态由 onConnectionState 反映；终局由 onEnd 收尾 */
          },
          onServerError: (reason, detail) => {
            if (runId !== runIdRef.current) return
            // 开闸拒绝（如 spectate=false）：显示原因并停重连，别当断线。
            setStatus('error')
            setError(reason === 'spectate_disabled' ? '该局不开放观战' : detail || `连接被拒绝：${reason}`)
          },
        },
        { role, autoReconnect: true, seat: seatOpt, guest: guestOpt },
      )
    },
    [stopConn],
  )

  // 观战模式：按 ?session 拉会话元数据（座位/队伍/房主），再连 WS。中途加入从当前 tick 续看。
  useEffect(() => {
    if (!sessionParam) return
    let alive = true
    resetBoardState()
    setRoster([])
    setSeatNames({})
    setChatSeats([])
    setChatSeat(null)
    setChatLog([])
    setSessionId(sessionParam)
    setStatus('connecting')
    getApi()
      .getRoom(sessionParam)
      .then((room) => {
        if (!alive) return
        setSlug(room.game_slug)
        setRoster(room.seats)
        setSeatNames(
          Object.fromEntries(room.seats.map((s) => [s.seat_index, friendlyBotName(s.bot_name)])),
        )
        const seats: ChatSeat[] = room.seats.map((s) => ({
          seat_index: s.seat_index,
          kind: s.kind,
          team: s.team,
          owner_id: s.owner_id,
          bot_name: s.bot_name,
        }))
        setChatSeats(seats)
        // 若当前游客认领了 human 座：以该座位视角连 WS（只读版，拿不到私有信息），
        // 走 role=player 坐回自己的座下场（带 guest 校验归属）；否则就是纯观众。
        const mine = seats.find((s) => s.owner_id === myOwner)?.seat_index ?? null
        setChatSeat(mine)
        attach(
          room.session_id,
          mine != null ? 'player' : 'viewer',
          mine ?? undefined,
          mine != null ? getGuestId() : undefined,
        )
      })
      .catch((e: unknown) => {
        if (!alive) return
        setStatus('error')
        setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      alive = false
      runIdRef.current += 1
      stopConn()
    }
  }, [sessionParam, attach, stopConn, resetBoardState, myOwner])

  // 解说席回填：有 cast 座时按 since=0 拉全量历史（404/失败静默吞掉，视为无解说）。
  useEffect(() => {
    if (!sessionId || !hasCastSeat) return
    let alive = true
    getApi()
      .getCasts(sessionId, 0)
      .then((res) => {
        if (!alive) return
        setCasts((prev) => {
          const seen = new Set(prev.map((c) => c.seq))
          const add = res.casts.filter((c) => !seen.has(c.seq))
          if (!add.length) return prev
          return [...prev, ...add].sort((a, b) => a.seq - b.seq)
        })
      })
      .catch(() => {
        /* 槽位没开（404）或网络失败：静默，视为无解说 */
      })
    return () => {
      alive = false
    }
  }, [sessionId, hasCastSeat])

  // 浏览态：轮询正在进行的对局（含 agent 通过 API 开的局），5 秒一刷。
  useEffect(() => {
    if (sessionParam || spawn) return
    let alive = true
    const load = () => {
      getApi()
        .listLobbyRooms()
        .then((list) => {
          if (!alive) return
          setRooms(list)
          setRoomsError(null)
        })
        .catch((e: unknown) => {
          if (alive) setRoomsError(e instanceof Error ? e.message : String(e))
        })
    }
    void load()
    const t = window.setInterval(load, 5000)
    return () => {
      alive = false
      window.clearInterval(t)
    }
  }, [sessionParam, spawn])

  // 游戏名映射（列表里显示中文名，不露 slug）
  useEffect(() => {
    if (sessionParam || spawn) return
    let alive = true
    getApi()
      .listGames()
      .then((list) => {
        if (alive) setGameNames(Object.fromEntries(list.map((g) => [g.slug, g.name])))
      })
      .catch(() => {
        /* 拿不到就回落 slug */
      })
    return () => {
      alive = false
    }
  }, [sessionParam, spawn])

  // 创建模式且没带 ?game：从 /api/games 推导缺省游戏，不写死具体 slug。
  useEffect(() => {
    if (sessionParam || !spawn || slug || !defaultSlug) return
    setSlug(defaultSlug)
  }, [sessionParam, spawn, slug, defaultSlug])

  // 创建模式：换游戏时从 /api/opponents 解析座位上可选的档位（默认档 vs 另一档），之后逐座可改
  useEffect(() => {
    if (sessionParam || !spawn || !slug) return
    let alive = true
    setSpawnOpponents([])
    setSpawnPicks([])
    getApi()
      .listOpponents(slug)
      .then((list) => {
        if (!alive || list.length === 0) return
        setSpawnOpponents(list)
        const first = list.find((o) => o.is_default) ?? list[0]
        const second = list.find((o) => o.name !== first.name) ?? first
        const n = Math.max(2, Math.min(9, descriptor?.maxPlayers ?? descriptor?.minPlayers ?? 2))
        setSpawnPicks(Array.from({ length: n }, (_, i) => (i === 0 ? first.name : second.name)))
      })
      .catch(() => {
        /* 解析失败保持空，页面提示等待玩家 */
      })
    return () => {
      alive = false
    }
  }, [slug, sessionParam, spawn, descriptor])

  // 创建模式：描述与座位就绪后开一局新的再连上。
  const start = useCallback(() => {
    if (!descriptor || spawnPicks.length === 0) return
    // 能不能画只问适配器：声明了沙盘，或 board 命中平台 fallback 表（新游戏的 board 名可以是任意值）
    if (!hasGameRenderer(descriptor)) {
      setStatus('error')
      setError(`这局画不出来：${descriptor.slug} 既没声明沙盘，board 也不认识（${descriptor.board || '空'}）`)
      return
    }
    resetBoardState()
    setRoster([])
    setSeatNames({})
    setSessionId(null)
    setStatus('connecting')

    const nSeats = Math.max(2, Math.min(9, descriptor.maxPlayers ?? descriptor.minPlayers ?? 2))
    const teams = descriptor.teams
    const teamOf = (i: number) =>
      teams && teams.size > 0 ? Math.min(teams.count - 1, Math.floor(i / teams.size)) : undefined
    const botOf = (i: number) => spawnPicks[i] || spawnPicks[0]
    const table: Array<string | { name: string; team?: number }> = Array.from(
      { length: nSeats },
      (_, i) => (teams ? { name: botOf(i), team: teamOf(i) } : botOf(i)),
    )
    if (playMode) table[0] = teams ? { name: 'human', team: teamOf(0) } : 'human'

    getApi()
      .createLiveSession({
        game_slug: slug,
        seats: nSeats > 2 || playMode || teams ? table : undefined,
        seat_a: botOf(0),
        seat_b: botOf(1),
        tick_rate_ms: playMode ? 120 : 200,
        visibility: 'public',
      })
      .then((session) => {
        setRoster(session.seats)
        setSeatNames(
          Object.fromEntries(session.seats.map((s) => [s.seat_index, friendlyBotName(s.bot_name)])),
        )
        setSessionId(session.session_id)
        attach(session.session_id, playMode ? 'player' : 'viewer')
      })
      .catch((e: unknown) => {
        setStatus('error')
        setError(e instanceof Error ? e.message : String(e))
      })
  }, [descriptor, spawnPicks, slug, playMode, attach, resetBoardState])

  useEffect(() => {
    if (sessionParam) return
    if (!spawn) return
    if (!descriptor || spawnPicks.length === 0) return
    start()
    return () => {
      runIdRef.current += 1
      stopConn()
    }
  }, [sessionParam, spawn, descriptor, spawnPicks, start, stopConn])

  // 沙盘 adapt（可选顶层导出）：优先用沙盘自带 raw→ViewFrame 归一；无 adapt/失败则由页面占位兜底（P4 已删 board.frameFrom* 副本）。
  const [gameAdapt, setGameAdapt] = useState<GameAdapt | null>(null)
  useEffect(() => {
    let disposed = false
    setGameAdapt(null)
    if (!descriptor) return
    void loadGameAdapt(descriptor).then((a) => {
      if (!disposed) setGameAdapt(a)
    })
    return () => {
      disposed = true
    }
  }, [descriptor])

  // 原始帧 → 统一 ViewFrame（等 descriptor 就绪后再换算，不丢帧；adapt 优先，board 兜底）
  const frame: ViewFrame | null = useMemo(() => {
    if (!raw || !descriptor) return null
    return adaptViewFrameLive(descriptor, raw, gameAdapt)
  }, [raw, descriptor, gameAdapt])

  // 渲染层文案钩子（招式 / 分数 / 事件翻译）：优先沙盘自带，回落 board，再回落平台默认。
  // 平台页只消费这组函数，不 import 任何具体游戏或 board。
  const [gameLabels, setGameLabels] = useState<GameLabels | undefined>(undefined)
  useEffect(() => {
    let disposed = false
    if (!descriptor) {
      setGameLabels(undefined)
      return
    }
    void loadGameLabels(descriptor).then((labels) => {
      if (!disposed) setGameLabels(labels)
    })
    return () => {
      disposed = true
    }
  }, [descriptor])

  // 仅文案/单位的 fallback 用（沙盘 labels 缺席时兜底），不参与渲染决策
  const board = useMemo(() => (descriptor ? getBoard(descriptor.board) : undefined), [descriptor])
  const scoreUnit = gameLabels?.score ?? board?.labels?.score ?? '得分'
  const actLabel = (a: string) => gameLabels?.action?.(a) ?? board?.actionLabel?.(a) ?? a
  const eventLabel = (e: string) => gameLabels?.event?.(e) ?? translateEvent(e)

  const statusText =
    status === 'ended'
      ? '已结束'
      : status === 'error'
        ? '连接失败'
        : connState === 'reconnecting'
          ? `重连中…(${connAttempt})`
          : status === 'running' && connState === 'open'
            ? '进行中'
            : '连接中…'
  const statusColor =
    status === 'ended'
      ? 'text-muted-foreground'
      : status === 'error'
        ? 'text-destructive'
        : connState === 'open' && status === 'running'
          ? 'text-emerald-400'
          : 'text-amber-400'

  const seatLabel = (seat: number) =>
    seatNames[seat] ? friendlyBotName(seatNames[seat]) : seatName(seat)
  const teamColor = (team: number | null | undefined, seat: number) =>
    team != null ? TEAM_COLORS[team % TEAM_COLORS.length] : SEAT_COLORS[seat % SEAT_COLORS.length]
  const teamLabel = (team: number | null | undefined) =>
    team == null ? null : (descriptor?.teamLabels?.[team] ?? `队伍 ${team + 1}`)
  const scoreOf = (seat: number) => players.find((p) => p.seat === seat)?.score

  const submit = (action: string) => {
    setSubmitting(true)
    connRef.current?.sendAction(action)
  }
  const myActions = (myTurn?.legal ?? []).filter((a) => a !== 'STAY')
  const shownError = error ?? (watchMode && !slug ? null : descError)
  const orderedRoster = roster.length ? [...roster].sort((a, b) => a.seat_index - b.seat_index) : []

  // 浏览态：没带 ?session、也没主动开新局 —— 先看正在打什么，点进去才观战。
  if (!watchMode && !spawn) {
    // ready=true 的 pending 房（全 baseline / 座位都认领好）点进去那一刻就开跑，
    // 和 running 一起当成「现在就能看」；剩下的才是真等人。
    const playable = rooms.filter((r) => r.status === 'running' || r.readiness?.ready)
    const playableIds = new Set(playable.map((r) => r.session_id))
    const waiting = rooms.filter((r) => !playableIds.has(r.session_id))
    const seatSummary = (r: LiveRoom) =>
      r.seats
        .map((s) => {
          if (s.kind === 'baseline') return friendlyBotName(s.bot_name)
          if (s.kind === 'agent') return s.owner_id ? '在线 Agent' : '空座(Agent)'
          if (s.kind === 'bot') return s.owner_id ? friendlyBotName(s.bot_name) || 'Bot' : '空座(Bot)'
          return s.owner_id ? '网页玩家' : '空座'
        })
        .join(' vs ')

    const RoomRow = ({ r }: { r: LiveRoom }) => {
      const running = r.status === 'running'
      const ready = Boolean(r.readiness?.ready)
      const tag = running
        ? { text: '进行中', cls: 'bg-emerald-500/15 text-emerald-400' }
        : ready
          ? { text: '就绪可看', cls: 'bg-sky-500/15 text-sky-400' }
          : { text: '待人齐', cls: 'bg-amber-500/15 text-amber-400' }
      return (
        <div className="flex items-center justify-between gap-3 rounded-md border border-border/60 px-3 py-2 text-sm">
          <span className="flex min-w-0 flex-col">
            <span className="flex items-center gap-2">
              <span className="font-medium">{gameNames[r.game_slug] ?? r.game_slug}</span>
              <span className="font-mono text-[11px] text-muted-foreground">{r.session_id.slice(0, 8)}</span>
              <span className={`rounded px-1.5 py-0.5 text-[11px] ${tag.cls}`}>{tag.text}</span>
            </span>
            <span className="truncate text-[11px] text-muted-foreground">{seatSummary(r)}</span>
          </span>
          <span className="flex shrink-0 items-center gap-3">
            {running && <span className="text-[11px] text-muted-foreground">{r.turns} 拍</span>}
            <Link
              to={`/live?session=${r.session_id}`}
              className="rounded-md bg-primary px-3 py-1 text-xs font-medium text-primary-foreground hover:opacity-90"
            >
              {running ? '去观战' : ready ? '开跑并观战' : '去观战'}
            </Link>
          </span>
        </div>
      )
    }

    return (
      <section className="mx-auto flex max-w-4xl flex-col gap-4 p-6 sm:p-8">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold tracking-tight">观战</h1>
            <p className="text-sm text-muted-foreground">
              正在进行的实时对局 · 5 秒自动刷新 · 点进去即可看到当前盘面
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setSpawn(true)}
              className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
            >
              开一局 bot 互打（自己看）
            </button>
          </div>
        </header>

        {roomsError && (
          <div className="rounded-lg border border-destructive/40 bg-card/40 p-3 text-sm text-destructive">
            {roomsError}
          </div>
        )}

        <div className="flex flex-col gap-2 rounded-lg border border-border bg-card/40 p-4">
          <h2 className="text-sm font-semibold">现在能看的对局（{playable.length}）</h2>
          {playable.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              现在没有正在进行的对局。Agent 或 Bot 一旦开打就会出现在这里；也可以先去大厅建房，或直接开一局 bot 互打。
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              {playable.map((r) => (
                <RoomRow key={r.session_id} r={r} />
              ))}
            </div>
          )}
        </div>

        <div className="flex flex-col gap-2 rounded-lg border border-border bg-card/40 p-4">
          <h2 className="text-sm font-semibold">还在等人齐（{waiting.length}）</h2>
          {waiting.length === 0 ? (
            <p className="text-xs text-muted-foreground">没有待开局的房间。</p>
          ) : (
            <div className="flex max-h-[360px] flex-col gap-2 overflow-auto">
              {waiting.map((r) => (
                <RoomRow key={r.session_id} r={r} />
              ))}
            </div>
          )}
        </div>

        <p className="text-xs text-muted-foreground">
          想自己下场打一局，去大厅建房；想看两个 bot 怎么打，点右上「开一局 bot 互打」。
        </p>
      </section>
    )
  }

  return (
    <section className="flex w-full max-w-none flex-col gap-3 px-4 py-4 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h1 className="text-xl font-semibold tracking-tight">观战</h1>
          <p className="text-sm text-muted-foreground">
            {descriptor?.name ?? '加载中'}
            {watchMode && sessionId ? ` · 房间 ${sessionId}` : ''}
          </p>
          <span className={`text-sm ${statusColor}`}>● {statusText}</span>
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => setBigBoard((v) => !v)}
            className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
          >
            {bigBoard ? '退出大屏' : '牌桌大屏'}
          </button>
          {!watchMode && (
            <>
              <button
                type="button"
                onClick={() => {
                  stopConn()
                  setSessionId(null)
                  resetBoardState()
                  setSpawn(false)
                }}
                className="rounded-md border border-border px-3 py-1 text-sm hover:bg-accent"
              >
                ← 对局列表
              </button>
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
            </>
          )}
        </div>
      </header>

      {shownError && (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-4 text-sm text-destructive">
          {shownError}
        </div>
      )}
      {status !== 'ended' && status !== 'error' && connState === 'reconnecting' && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-sm text-amber-300">
          实时连接断开，正在重连（第 {connAttempt} 次）…续上后从当前进度继续，不重放。
        </div>
      )}
      {status !== 'ended' && status !== 'error' && connState === 'closed' && (
        <div className="rounded-lg border border-destructive/40 bg-card/40 px-4 py-2 text-sm text-destructive">
          连接已断开。
        </div>
      )}

      {spawn && spawnOpponents.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-border/60 bg-card/40 px-3 py-2 text-xs">
          <span className="text-muted-foreground">内置对手（换人即重开一局）</span>
          {Array.from({ length: Math.max(2, Math.min(9, descriptor?.maxPlayers ?? descriptor?.minPlayers ?? 2)) }, (_, i) => {
            if (playMode && i === 0) {
              return (
                <span key={i} className="flex items-center gap-1.5">
                  <span className="text-muted-foreground">{i + 1} 号座</span>
                  <span className="font-medium">我 / 网页玩家</span>
                </span>
              )
            }
            const picked = spawnPicks[i] || spawnPicks[0] || ''
            const info = spawnOpponents.find((o) => o.name === picked)
            return (
              <label key={i} className="flex items-center gap-1.5">
                <span className="text-muted-foreground">{i + 1} 号座</span>
                <select
                  value={picked}
                  title={info?.desc || ''}
                  onChange={(e) =>
                    setSpawnPicks((prev) => prev.map((x, j) => (j === i ? e.target.value : x)))
                  }
                  className="rounded-md border border-border bg-background px-2 py-1 text-xs"
                >
                  {spawnOpponents.map((o) => (
                    <option key={o.name} value={o.name}>
                      {o.label || friendlyBotName(o.name)}
                      {o.difficulty ? ` · ${DIFFICULTY_LABEL[o.difficulty] ?? o.difficulty}` : ''}
                    </option>
                  ))}
                </select>
              </label>
            )
          })}
        </div>
      )}

      <div className="grid min-h-0 gap-3 lg:grid-cols-[minmax(0,1fr)_264px] 2xl:grid-cols-[minmax(0,1fr)_264px_320px]">
        <div
          className={
            bigBoard
              ? 'fixed inset-0 z-50 flex items-center justify-center bg-[#05090c] p-2'
              : 'flex h-[min(72vh,660px)] min-h-[420px] min-w-0 flex-col lg:h-[calc(100dvh-118px)] lg:min-h-[540px]'
          }
        >
          <div
            className={bigBoard ? 'flex min-h-0 flex-col' : 'flex min-h-0 flex-1 flex-col'}
            style={
              bigBoard
                ? {
                    // 牌桌别拉成一条宽扁带子：最宽按高度的 1.35 倍收住，四周留边居中
                    height: 'calc(100dvh - 16px)',
                    width: 'min(calc(100vw - 16px), calc((100dvh - 16px) * 1.35))',
                  }
                : undefined
            }
          >
            {bigBoard && (
              <div className="flex items-center justify-between gap-3 px-1 pb-1.5 text-xs text-muted-foreground">
                <span className="flex items-center gap-2">
                  <span className={statusColor}>● {statusText}</span>
                  <span>
                    {descriptor?.name ?? ''} · 第 {raw?.tick ?? 0} 拍
                  </span>
                </span>
                <button
                  type="button"
                  onClick={() => setBigBoard(false)}
                  className="rounded-md border border-border px-2.5 py-1 hover:bg-accent"
                >
                  退出大屏（Esc）
                </button>
              </div>
            )}
            <div className="min-h-0 flex-1">
              {descriptor ? (
                <GameView descriptor={descriptor} frame={frame} seatNames={seatNames} />
              ) : (
                <div className="grid h-full place-items-center rounded-lg border border-border bg-card/40 text-sm text-muted-foreground">
                  加载游戏…
                </div>
              )}
            </div>
          </div>
        </div>
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-3 lg:h-[calc(100dvh-118px)] lg:overflow-auto">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">回合</span>
            <span className="font-medium">{raw?.tick ?? 0}</span>
          </div>

          {/* 座位/队伍面板：优先用会话元数据（含队伍、bot 名、ready 状态），否则退回实时 players */}
          <div className="flex flex-col gap-2">
            {orderedRoster.length > 0
              ? orderedRoster.map((s) => {
                  const score = scoreOf(s.seat_index)
                  const tl = teamLabel(s.team)
                  return (
                    <div
                      key={s.seat_index}
                      className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
                    >
                      <span className="flex items-center gap-2">
                        <span
                          className="inline-block size-2.5 rounded-full"
                          style={{ background: teamColor(s.team, s.seat_index) }}
                        />
                        <span className="font-medium">{seatLabel(s.seat_index)}</span>
                        {tl && (
                          <span
                            className="rounded px-1.5 py-0.5 text-[11px]"
                            style={{
                              color: teamColor(s.team, s.seat_index),
                              background: `${teamColor(s.team, s.seat_index)}1a`,
                            }}
                          >
                            {tl}
                          </span>
                        )}
                        {s.kind && s.kind !== 'baseline' && (
                          <span className="text-[11px] text-muted-foreground">{kindLabel(s.kind)}</span>
                        )}
                        {s.status && s.status !== 'ready' && (
                          <span className="text-[11px] text-amber-400">{seatStatusLabel(s.status)}</span>
                        )}
                      </span>
                      <span className="font-medium">
                        {score != null ? `${scoreUnit} ${score}` : '—'}
                      </span>
                    </div>
                  )
                })
              : players.length > 0
                ? players.map((p) => (
                    <div
                      key={p.seat}
                      className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
                    >
                      <span className="flex items-center gap-2">
                        <span
                          className="inline-block size-2 rounded-full"
                          style={{ background: SEAT_COLORS[p.seat % SEAT_COLORS.length] }}
                        />
                        {seatLabel(p.seat)}
                      </span>
                      <span className="font-medium">
                        {`${scoreUnit} ${p.score}`}
                      </span>
                    </div>
                  ))
                : null}
            {orderedRoster.length === 0 && players.length === 0 && (
              <p className="text-xs text-muted-foreground">等待玩家…</p>
            )}
            {scores && scores.length > 0 && (
              <p className="pt-1 text-xs text-emerald-400">
                终局比分 {scores.join(' : ')}
                {teamResult?.winner ? ` · 胜方 ${teamResult.winner}` : ''}
              </p>
            )}
            {status === 'ended' && sessionId && (
              <Link
                to={`/replay?match_id=${sessionId}&game=${slug}`}
                className="text-xs text-emerald-400 underline-offset-2 hover:underline"
              >
                看这一局的回放 →
              </Link>
            )}
          </div>

          {mySeat != null && (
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
              <div className="flex max-h-40 flex-wrap gap-2 overflow-auto">
                {myActions.map((a) => (
                  <button
                    key={a}
                    type="button"
                    disabled={submitting}
                    onClick={() => submit(a)}
                    className="rounded-md border border-border px-2.5 py-1 text-xs hover:bg-accent disabled:opacity-40"
                  >
                    {actLabel(a)}
                  </button>
                ))}
              </div>
              {myActions.length > 0 && (
                <span className="text-[11px] text-muted-foreground">
                  共 {myActions.length} 个合法动作
                </span>
              )}
              {mySeat != null && <span className="text-[11px] text-muted-foreground">我坐 {mySeat} 号位</span>}
            </div>
          )}

          <div className="flex flex-col gap-1">
            <span className="text-xs text-muted-foreground">事件</span>
            <div className="max-h-24 overflow-auto rounded-md border border-border/60 p-2 text-xs text-muted-foreground">
              {events.length === 0 ? (
                <span>—</span>
              ) : (
                events.map((e, i) => <div key={i}>{eventLabel(e)}</div>)
              )}
            </div>
          </div>
          {hasCastSeat && (
            <div className="h-[240px] shrink-0">
              <CastPanel casts={casts} />
            </div>
          )}
          <p className="mt-auto text-xs text-muted-foreground">
            {watchMode
              ? mySeat != null
                ? '你在本局下场：轮到你时点动作按钮，断线会自动重连。'
                : '观战为只读视角；断线会自动重连。'
              : '对局实时同步，结束后可直接查看回放。'}
          </p>
        </div>
        {sessionId && (
          <div className="h-[420px] lg:col-span-2 lg:h-[380px] 2xl:col-span-1 2xl:h-[calc(100dvh-118px)]">
            <ChatPanel
              sessionId={sessionId}
              myOwner={myOwner}
              mySeat={chatSeat}
              seats={chatSeats}
              teams={descriptor?.teams ?? null}
              teamLabels={descriptor?.teamLabels}
              liveMessages={chatLog}
              disabled={status === 'ended' || status === 'error'}
            />
          </div>
        )}
      </div>
    </section>
  )
}

function kindLabel(kind: string): string {
  switch (kind) {
    case 'agent':
      return '· 在线 Agent'
    case 'bot':
      return '· 挑战者 Bot'
    case 'human':
      return '· 人类'
    default:
      return ''
  }
}

function seatStatusLabel(status: string): string {
  switch (status) {
    case 'open':
      return '待认领'
    case 'claimed':
      return '已认领·未准备'
    default:
      return status
  }
}
