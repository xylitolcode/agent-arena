import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  Cpu,
  Eye,
  KeyRound,
  Lock,
  Package,
  Play,
  RefreshCw,
  Terminal,
  User,
  X,
} from 'lucide-react'
import { gameCoverUrl, getApi } from '@/lib/api'
import type { GameInfo, LiveRoom, Opponent, RoomSeatInfo, RoomSeatSpec } from '@/lib/api/types'
import { getGuestId } from '@/lib/guest'
import { DIFFICULTY_LABEL, categoryLabel, friendlyBotName } from '@/lib/labels'
import { cn } from '@/lib/utils'

type SeatType = 'human' | 'baseline' | 'agent' | 'bot'
type RoomState = 'ready' | 'wait' | 'run' | 'done'
type RoomFilter = 'all' | 'ready' | 'wait' | 'run'

const SEAT_TYPE_OPTIONS: { key: SeatType; label: string }[] = [
  { key: 'human', label: '我' },
  { key: 'baseline', label: '内置' },
  { key: 'agent', label: 'Agent' },
  { key: 'bot', label: 'Bot' },
]

const SEG_ACTIVE: Record<SeatType, string> = {
  human: 'border-primary/50 bg-primary/15 text-blue-200',
  baseline: 'border-teal-400/45 bg-teal-400/10 text-teal-200',
  agent: 'border-violet-400/45 bg-violet-400/10 text-violet-200',
  bot: 'border-pink-400/45 bg-pink-400/10 text-pink-200',
}

const AVATAR_KIND: Record<SeatType, string> = {
  human: 'border-primary/40 bg-primary/15 text-blue-200',
  baseline: 'border-teal-400/35 bg-teal-400/10 text-teal-200',
  agent: 'border-violet-400/35 bg-violet-400/10 text-violet-200',
  bot: 'border-pink-400/35 bg-pink-400/10 text-pink-200',
}

const TEAM_COLORS = ['#38bdf8', '#f87171', '#a78bfa', '#f59e0b']

const STATE_LABEL: Record<RoomState, string> = {
  ready: '可开局',
  wait: '待认领',
  run: '进行中',
  done: '已结束',
}

const STATE_PILL: Record<RoomState, string> = {
  ready: 'border-emerald-400/30 bg-emerald-400/10 text-emerald-300',
  wait: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
  run: 'border-sky-400/30 bg-sky-400/10 text-sky-300',
  done: 'border-white/10 bg-white/5 text-slate-400',
}

const STATE_LINE: Record<RoomState, string> = {
  ready: 'before:from-emerald-400',
  wait: 'before:from-amber-400',
  run: 'before:from-sky-400',
  done: 'before:from-slate-500',
}

const SD_STYLE = {
  rdy: 'border border-emerald-400/40 bg-emerald-400/15 text-emerald-300',
  base: 'border border-teal-400/40 bg-teal-400/10 text-teal-300',
  wait: 'border border-amber-400/40 bg-amber-400/10 text-amber-300',
  open: 'border border-dashed border-white/25 text-muted-foreground',
} as const

function roomStateOf(r: LiveRoom): RoomState {
  if (r.status === 'running') return 'run'
  if (r.status === 'finished') return 'done'
  return r.readiness?.ready ? 'ready' : 'wait'
}

function seatDotKind(seat: RoomSeatInfo, myOwner: string): 'rdy' | 'base' | 'wait' | 'open' {
  if (seat.owner_id === myOwner) return 'rdy'
  if (seat.kind === 'baseline') return 'base'
  if (seat.ready) return 'rdy'
  if (seat.owner_id) return 'wait'
  return 'open'
}

function teamLabelOf(game: GameInfo | null | undefined, seat: number): string | null {
  const t = game?.teams
  if (!t || !t.size) return null
  const idx = Math.min(t.count - 1, Math.floor(seat / t.size))
  return t.labels?.[idx] ?? `队伍 ${idx + 1}`
}

function teamColorOf(idx: number): string {
  return TEAM_COLORS[idx % TEAM_COLORS.length]
}

function gameMeta(g: GameInfo): string {
  const cat = categoryLabel(g.frontend?.category)
  if (g.teams && g.teams.size > 0) {
    return `${g.min_players === g.max_players ? g.min_players : `${g.min_players}–${g.max_players}`} 人 · ${cat}`
  }
  const n = g.min_players === g.max_players ? `${g.min_players} 人` : `${g.min_players}–${g.max_players} 人`
  return `${n} · ${cat}`
}

function Cover({ slug, className }: { slug: string; className?: string }) {
  const [broken, setBroken] = useState(false)
  if (broken) {
    return <span className={cn('grid place-items-center bg-[#0c1120] text-[10px] text-muted-foreground', className)}>?</span>
  }
  return (
    <img
      src={gameCoverUrl(slug)}
      alt=""
      onError={() => setBroken(true)}
      className={cn('object-cover', className)}
    />
  )
}

function Avatar({
  kind,
  className,
  dashed,
}: {
  kind: SeatType
  className?: string
  dashed?: boolean
}) {
  const Icon = kind === 'human' ? User : kind === 'baseline' ? Cpu : kind === 'agent' ? Terminal : Package
  return (
    <span
      className={cn(
        'grid size-8 shrink-0 place-items-center rounded-full border',
        dashed ? 'border-dashed border-white/25 bg-transparent text-muted-foreground' : AVATAR_KIND[kind],
        className,
      )}
    >
      <Icon className="size-[15px]" />
    </span>
  )
}

function Chip({ className, style, children }: { className?: string; style?: CSSProperties; children: ReactNode }) {
  return (
    <span style={style} className={cn('shrink-0 whitespace-nowrap rounded-full border px-1.5 py-px text-[10px] font-semibold', className)}>
      {children}
    </span>
  )
}

const CHIP_BLUE = 'border-primary/35 bg-primary/15 text-blue-200'
const CHIP_TEAL = 'border-teal-400/30 bg-teal-400/10 text-teal-200'
const CHIP_GREEN = 'border-emerald-400/30 bg-emerald-400/10 text-emerald-300'
const CHIP_AMBER = 'border-amber-400/30 bg-amber-400/10 text-amber-300'

export function LobbyPage() {
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const wantedGame = search.get('game')
  const myOwner = `guest:${getGuestId()}`
  const [games, setGames] = useState<GameInfo[]>([])
  const [rooms, setRooms] = useState<LiveRoom[]>([])
  const [roomsLoaded, setRoomsLoaded] = useState(false)
  const [selected, setSelected] = useState<LiveRoom | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [filter, setFilter] = useState<RoomFilter>('all')
  const builderRef = useRef<HTMLElement | null>(null)

  // 建房表单
  const [gameSlug, setGameSlug] = useState('')
  const [seatTypes, setSeatTypes] = useState<SeatType[]>([])
  // 每个「内置对手」座位单独选档位（空 = 用该游戏的默认档位）
  const [seatBots, setSeatBots] = useState<string[]>([])
  const [opponents, setOpponents] = useState<Opponent[]>([])

  const interactiveGames = useMemo(
    () => games.filter((g) => (g.protocol ?? 'interactive') === 'interactive'),
    [games],
  )
  const gameInfo = useMemo(
    () => games.find((g) => g.slug === gameSlug) ?? null,
    [games, gameSlug],
  )
  const defaultOpponent = useMemo(
    () => (opponents.find((o) => o.is_default) ?? opponents[0])?.name ?? '',
    [opponents],
  )

  const refreshRooms = useCallback(async () => {
    try {
      const list = await getApi().listLobbyRooms()
      setRooms(list)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setRoomsLoaded(true)
    }
  }, [])

  const openRoom = useCallback(async (id: string) => {
    setBusy(true)
    try {
      const room = await getApi().getRoom(id)
      setSelected(room)
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }, [])

  // 初始化：拉游戏列表
  useEffect(() => {
    let alive = true
    getApi()
      .listGames()
      .then((list) => {
        if (!alive) return
        setGames(list)
        // 从游戏详情「去挑战」带 ?game=slug 过来时，直接选中那个游戏
        const wanted = wantedGame
          ? list.find((g) => g.slug === wantedGame && (g.protocol ?? 'interactive') === 'interactive')
          : undefined
        const first = wanted ?? list.find((g) => (g.protocol ?? 'interactive') === 'interactive')
        if (first) setGameSlug(first.slug)
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
    return () => {
      alive = false
    }
  }, [])

  // 选游戏后：拉对手 + 重置座位类型（座位0=我，其余=内置对手）
  useEffect(() => {
    if (!gameInfo) return
    let alive = true
    getApi()
      .listOpponents(gameSlug)
      .then((list) => alive && setOpponents(list))
      .catch(() => alive && setOpponents([]))
    const n = Math.max(2, Math.min(9, gameInfo.max_players || 2))
    setSeatTypes(Array.from({ length: n }, (_, i) => (i === 0 ? 'human' : 'baseline')))
    setSeatBots([])
    return () => {
      alive = false
    }
  }, [gameInfo, gameSlug])

  // 列表轮询
  useEffect(() => {
    void refreshRooms()
    const t = window.setInterval(() => void refreshRooms(), 5000)
    return () => window.clearInterval(t)
  }, [refreshRooms])

  // 选中的房间轮询（保持 ready/座位态新鲜）
  useEffect(() => {
    if (!selected) return
    const t = window.setInterval(async () => {
      try {
        const room = await getApi().getRoom(selected.session_id)
        setSelected((prev) => (prev && prev.session_id === room.session_id ? room : prev))
      } catch {
        /* ignore transient */
      }
    }, 4000)
    return () => window.clearInterval(t)
  }, [selected])

  const buildSeatSpecs = useCallback((): RoomSeatSpec[] => {
    const teams = gameInfo?.teams
    const teamOf = (i: number) =>
      teams && teams.size > 0 ? Math.min(teams.count - 1, Math.floor(i / teams.size)) : undefined
    return seatTypes.map((t, i) => {
      const spec: RoomSeatSpec = { type: t }
      if (t === 'baseline') spec.name = seatBots[i] || defaultOpponent
      if (teams) spec.team = teamOf(i)
      return spec
    })
  }, [seatTypes, seatBots, gameInfo, defaultOpponent])

  const doCreate = useCallback(async () => {
    if (!gameSlug) return
    setBusy(true)
    setError(null)
    try {
      const hostSeat = seatTypes.findIndex((t) => t === 'human')
      const room = await getApi().createRoom({
        game_slug: gameSlug,
        seats: buildSeatSpecs(),
        host_seat: hostSeat >= 0 ? hostSeat : undefined,
      })
      setSelected(room)
      await refreshRooms()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }, [gameSlug, seatTypes, buildSeatSpecs, refreshRooms])

  const act = useCallback(
    async (fn: () => Promise<LiveRoom>) => {
      setBusy(true)
      setError(null)
      try {
        const room = await fn()
        setSelected(room)
        await refreshRooms()
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e))
      } finally {
        setBusy(false)
      }
    },
    [refreshRooms],
  )

  const doStart = useCallback(async () => {
    if (!selected) return
    setBusy(true)
    setError(null)
    try {
      const res = await getApi().startRoom(selected.session_id)
      await refreshRooms()
      setSelected(null)
      navigate(`/live?session=${res.session_id}`)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }, [selected, refreshRooms, navigate])

  const doClose = useCallback(async () => {
    if (!selected) return
    setBusy(true)
    setError(null)
    try {
      await getApi().closeRoom(selected.session_id)
      setSelected(null)
      await refreshRooms()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }, [selected, refreshRooms])

  const mySeat = selected?.seats?.find((s) => s.owner_id === myOwner) ?? null
  // 房主：坐了自己的 human 座，或（开纯 bot 观战局时）本人就是建房者
  const isHost = Boolean(mySeat) || selected?.created_by === myOwner
  const canStart = Boolean(selected && selected.status === 'pending' && selected.readiness?.ready)

  const counts = useMemo(() => {
    let ready = 0
    let wait = 0
    let run = 0
    for (const r of rooms) {
      const st = roomStateOf(r)
      if (st === 'ready') ready += 1
      else if (st === 'wait') wait += 1
      else if (st === 'run') run += 1
    }
    return { ready, wait, run }
  }, [rooms])

  const filteredRooms = useMemo(
    () => rooms.filter((r) => filter === 'all' || roomStateOf(r) === filter),
    [rooms, filter],
  )

  const filterTabs: { key: RoomFilter; label: string; count: number }[] = [
    { key: 'all', label: '全部', count: rooms.length },
    { key: 'ready', label: '可开局', count: counts.ready },
    { key: 'wait', label: '待认领', count: counts.wait },
    { key: 'run', label: '进行中', count: counts.run },
  ]

  const firstHumanIdx = seatTypes.indexOf('human')

  return (
    <section className="mx-auto flex w-full max-w-[1220px] flex-col gap-5 p-6 sm:p-8">
      {/* 顶部 */}
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">对局大厅</h1>
          <p className="mt-1.5 text-[13px] text-muted-foreground">
            挑个游戏、摆好座位，开一桌。也可以直接坐进别人开好的房间。
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex gap-1.5">
            <StatPill tone="green" label="可开局" count={counts.ready} />
            <StatPill tone="amber" label="等人" count={counts.wait} />
            <StatPill tone="sky" label="进行中" count={counts.run} />
          </div>
          <span className="inline-flex h-7 items-center gap-1.5 rounded-full border border-white/10 bg-white/[0.025] px-2.5 text-[11.5px] text-muted-foreground">
            <User className="size-3" />
            游客 <b className="font-mono font-medium text-slate-300">{getGuestId().slice(0, 8)}</b>
          </span>
        </div>
      </header>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-red-400/40 bg-red-400/10 px-3 py-2.5 text-sm text-red-300">
          <AlertTriangle className="size-4 shrink-0" />
          {error}
        </div>
      )}

      <div className="grid min-h-0 gap-5 lg:grid-cols-[412px_minmax(0,1fr)]">
        {/* ============ 左：开一局 ============ */}
        <section
          ref={builderRef}
          className="flex flex-col gap-3 self-start rounded-2xl border border-white/[0.07] bg-gradient-to-b from-white/[0.045] to-white/[0.015] p-4"
        >
          <div className="flex items-baseline justify-between">
            <h2 className="text-[15px] font-semibold">开一局</h2>
            <span className="text-[11px] text-muted-foreground/70">选游戏 → 摆座位 → 建房</span>
          </div>

          {/* 1 选游戏 */}
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <b className="grid size-[17px] place-items-center rounded-full bg-primary/15 font-mono text-[10px] text-primary">1</b>
              选游戏
            </span>
            <em className="text-[11px] not-italic text-muted-foreground/70">{interactiveGames.length} 个可对战</em>
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            {interactiveGames.map((g) => {
              const on = g.slug === gameSlug
              return (
                <button
                  key={g.slug}
                  type="button"
                  onClick={() => setGameSlug(g.slug)}
                  className={cn(
                    'flex min-w-0 items-center gap-2 rounded-[10px] border px-2 py-1.5 text-left transition-colors',
                    on
                      ? 'border-primary/55 bg-primary/10 shadow-[inset_0_0_0_1px_rgba(110,168,255,.12)]'
                      : 'border-transparent bg-white/[0.025] hover:bg-white/[0.055]',
                  )}
                >
                  <Cover slug={g.slug} className="size-[30px] shrink-0 rounded-[7px] border border-white/10 bg-[#0c1120]" />
                  <span className="flex min-w-0 flex-col gap-px">
                    <span className="truncate text-xs font-semibold">{g.name}</span>
                    <span className={cn('truncate text-[10px]', on ? 'text-primary/80' : 'text-muted-foreground/70')}>
                      {gameMeta(g)}
                    </span>
                  </span>
                </button>
              )
            })}
          </div>

          {/* 2 摆座位 */}
          <div className="mt-0.5 flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <b className="grid size-[17px] place-items-center rounded-full bg-primary/15 font-mono text-[10px] text-primary">2</b>
              摆座位
            </span>
            <em className="text-[11px] not-italic text-muted-foreground/70">
              {gameInfo
                ? `${seatTypes.length} 座 · 需 ${gameInfo.min_players}${gameInfo.max_players !== gameInfo.min_players ? `–${gameInfo.max_players}` : ''} 人`
                : '加载中…'}
            </em>
          </div>
          {gameInfo ? (
            <div className="grid grid-cols-2 gap-2">
              {seatTypes.map((t, i) => {
                const wide = seatTypes.length % 2 === 1 && i === seatTypes.length - 1
                const teamTxt = teamLabelOf(gameInfo, i)
                const teamIdx = gameInfo.teams?.size ? Math.min(gameInfo.teams.count - 1, Math.floor(i / gameInfo.teams.size)) : 0
                const tc = teamColorOf(teamIdx)
                const pickedBot = seatBots[i] || defaultOpponent
                const botInfo = opponents.find((o) => o.name === pickedBot)
                const botLabelText = botInfo
                  ? botInfo.label || friendlyBotName(botInfo.name)
                  : pickedBot || '加载中…'
                const diffText = botInfo?.difficulty
                  ? (DIFFICULTY_LABEL[botInfo.difficulty] ?? botInfo.difficulty)
                  : ''
                const isHostSeat = t === 'human' && i === firstHumanIdx
                const name =
                  t === 'human'
                    ? isHostSeat
                      ? '我'
                      : '网页玩家'
                    : t === 'baseline'
                      ? botLabelText
                      : t === 'agent'
                        ? '在线 Agent'
                        : '挑战者 Bot'
                const sub =
                  t === 'human'
                    ? isHostSeat
                      ? '网页玩家 · 落座即 ready'
                      : '网页玩家 · 由网页玩家认领'
                    : t === 'baseline'
                      ? botInfo?.desc || '开局自动就绪'
                      : t === 'agent'
                        ? '挑战者用 agent token 认领'
                        : '需挑战者用 token 认领'
                const tag = teamTxt ? (
                  <Chip style={{ color: tc, borderColor: `${tc}59`, background: `${tc}1f` }}>{teamTxt}</Chip>
                ) : isHostSeat ? (
                  <Chip className={CHIP_BLUE}>房主</Chip>
                ) : t === 'baseline' ? (
                  <Chip className={CHIP_TEAL}>开局即就绪</Chip>
                ) : t === 'agent' || t === 'bot' ? (
                  <Chip className={CHIP_AMBER}>建好后待认领</Chip>
                ) : (
                  <Chip className="border-white/10 bg-white/5 text-muted-foreground">网页玩家</Chip>
                )
                const seg = (
                  <div className={cn('grid grid-cols-2 gap-1', wide && 'w-full')}>
                    {SEAT_TYPE_OPTIONS.map((opt) => {
                      const Icon = opt.key === 'human' ? User : opt.key === 'baseline' ? Cpu : opt.key === 'agent' ? Terminal : Package
                      const active = t === opt.key
                      return (
                        <button
                          key={opt.key}
                          type="button"
                          onClick={() =>
                            setSeatTypes((prev) => prev.map((x, j) => (j === i ? opt.key : x)))
                          }
                          className={cn(
                            'inline-flex h-[26px] min-w-0 items-center justify-center gap-1 rounded-lg border px-1 text-[11px] font-semibold whitespace-nowrap transition-colors',
                            active
                              ? SEG_ACTIVE[opt.key]
                              : 'border-white/[0.07] bg-white/[0.025] text-muted-foreground hover:bg-white/[0.06]',
                          )}
                        >
                          <Icon className="size-3 shrink-0" />
                          {opt.label}
                        </button>
                      )
                    })}
                  </div>
                )
                const botPick =
                  t === 'baseline' ? (
                    <div className="relative flex h-7 min-w-0 items-center gap-1.5 rounded-lg border border-white/15 bg-[#0f1322] px-2 text-[11px]">
                      <span className="truncate font-semibold">{botLabelText}</span>
                      {diffText && (
                        <span className="ml-auto shrink-0 rounded-full bg-amber-400/10 px-1.5 py-px text-[10px] text-amber-300">
                          {diffText}
                        </span>
                      )}
                      <ChevronDown className="size-3 shrink-0 text-muted-foreground" />
                      <select
                        value={pickedBot}
                        disabled={opponents.length === 0}
                        title={botInfo?.desc || ''}
                        onChange={(e) =>
                          setSeatBots((prev) => {
                            const next = [...prev]
                            next[i] = e.target.value
                            return next
                          })
                        }
                        className="absolute inset-0 cursor-pointer opacity-0"
                      >
                        {opponents.length === 0 && <option value="">加载中…</option>}
                        {opponents.map((o) => (
                          <option key={o.name} value={o.name}>
                            {o.label || friendlyBotName(o.name)}
                            {o.difficulty ? ` · ${DIFFICULTY_LABEL[o.difficulty] ?? o.difficulty}` : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                  ) : null

                return (
                  <div
                    key={i}
                    className={cn(
                      'flex min-w-0 flex-col gap-2 rounded-[13px] border bg-[#131727]/80 p-2.5',
                      t === 'human' ? 'border-primary/30' : 'border-white/[0.07]',
                      wide && 'col-span-2',
                    )}
                  >
                    <div className="flex items-center gap-1.5">
                      <span className="inline-flex h-5 shrink-0 items-center rounded-md bg-white/[0.06] px-1.5 font-mono text-[10.5px] font-bold text-slate-300">
                        {i + 1} 号座
                      </span>
                      <span className="ml-auto">{tag}</span>
                    </div>
                    {wide ? (
                      <div className="flex min-w-0 items-center gap-3">
                        <div className="flex min-w-0 flex-1 items-center gap-2">
                          <Avatar kind={t} />
                          <span className="flex min-w-0 flex-col gap-px">
                            <span className="truncate text-[12.5px] font-semibold">{name}</span>
                            <span className="truncate text-[10.5px] text-muted-foreground/70">{sub}</span>
                          </span>
                        </div>
                        <div className="w-[206px] shrink-0">{seg}</div>
                      </div>
                    ) : (
                      <>
                        <div className="flex min-w-0 items-center gap-2">
                          <Avatar kind={t} />
                          <span className="flex min-w-0 flex-col gap-px">
                            <span className="truncate text-[12.5px] font-semibold">{name}</span>
                            <span className="truncate text-[10.5px] text-muted-foreground/70">{sub}</span>
                          </span>
                        </div>
                        {seg}
                        {botPick}
                      </>
                    )}
                  </div>
                )
              })}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">加载座位表…</p>
          )}

          <button
            type="button"
            disabled={busy || !gameSlug}
            onClick={doCreate}
            className="mt-0.5 flex h-[42px] items-center justify-center gap-2 rounded-xl bg-gradient-to-b from-[#83b8ff] to-[#5f97f7] text-sm font-bold text-[#0a1226] shadow-[0_10px_26px_rgba(95,151,247,.32),inset_0_1px_0_rgba(255,255,255,.35)] transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-45"
          >
            {busy ? '处理中…' : '建房开桌'}
            <ArrowRight className="size-[15px]" />
          </button>
          <p className="text-[10.5px] leading-relaxed text-muted-foreground/70">
            建房后自动以「我」入座并 ready；内置对手开局即就绪，Agent / Bot 座需挑战者用 token 认领。多出来的座位可以在上面随时改身份。
          </p>
        </section>

        {/* ============ 右：大厅房间 ============ */}
        <section className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-[15px] font-semibold">大厅房间</h2>
            <span className="rounded-full bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10.5px] font-semibold text-muted-foreground">
              {rooms.length}
            </span>
            <div className="ml-1 flex flex-wrap gap-1">
              {filterTabs.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  onClick={() => setFilter(f.key)}
                  className={cn(
                    'rounded-full border px-2.5 py-1 text-[11px] whitespace-nowrap transition-colors',
                    filter === f.key
                      ? 'border-primary/35 bg-primary/15 font-semibold text-blue-200'
                      : 'border-transparent text-muted-foreground hover:bg-white/[0.04]',
                  )}
                >
                  {f.label} {f.count}
                </button>
              ))}
            </div>
            <button
              type="button"
              title="刷新房间列表"
              onClick={() => void refreshRooms()}
              className="ml-auto grid size-7 place-items-center rounded-lg border border-white/10 bg-white/[0.02] text-muted-foreground transition-colors hover:bg-white/[0.06] hover:text-slate-200"
            >
              <RefreshCw className="size-3.5" />
            </button>
          </div>

          {!roomsLoaded ? (
            <p className="text-xs text-muted-foreground">加载房间列表…</p>
          ) : rooms.length === 0 ? (
            <div className="flex flex-col items-center gap-2 rounded-[15px] border border-dashed border-white/15 px-5 py-9 text-center text-xs text-muted-foreground">
              <span className="grid size-11 place-items-center rounded-[13px] bg-primary/10 text-primary">
                <GamepadIcon />
              </span>
              <b className="text-[13.5px] text-slate-100">大厅还空着</b>
              <span>没有开放中的房间。左边选个游戏摆好座位，开第一桌。</span>
              <button
                type="button"
                onClick={() => builderRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                className="mt-1 inline-flex h-8 items-center gap-1.5 rounded-lg bg-gradient-to-b from-[#83b8ff] to-[#5f97f7] px-3.5 text-xs font-bold text-[#0a1226] shadow-[0_8px_18px_rgba(95,151,247,.28)]"
              >
                开第一桌
              </button>
            </div>
          ) : filteredRooms.length === 0 ? (
            <div className="rounded-[15px] border border-dashed border-white/10 px-5 py-8 text-center text-xs text-muted-foreground">
              这个筛选下没有房间，换个筛选看看。
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {filteredRooms.map((r) => (
                <RoomCard
                  key={r.session_id}
                  room={r}
                  game={games.find((g) => g.slug === r.game_slug) ?? null}
                  myOwner={myOwner}
                  selected={selected?.session_id === r.session_id}
                  onClick={() => void openRoom(r.session_id)}
                />
              ))}
            </div>
          )}

          <div className="grid gap-2.5 sm:grid-cols-3">
            <div className="rounded-[10px] border border-white/[0.07] bg-white/[0.025] px-3 py-2.5 text-[12px] leading-relaxed text-muted-foreground">
              <b className="font-semibold text-slate-200">座位方块条</b>：绿色 = 已 ready（蓝圈 = 我），青色 = 内置对手，琥珀 = 已认领未 ready，虚线 = 空位待认领。
            </div>
            <div className="rounded-[10px] border border-white/[0.07] bg-white/[0.025] px-3 py-2.5 text-[12px] leading-relaxed text-muted-foreground">
              <b className="font-semibold text-slate-200">卡片顶部状态线</b>：一条 2px 渐变短线 + 右上胶囊双重标识状态，扫一眼就能区分可开局和等人。
            </div>
            <div className="rounded-[10px] border border-white/[0.07] bg-white/[0.025] px-3 py-2.5 text-[12px] leading-relaxed text-muted-foreground">
              <b className="font-semibold text-slate-200">整卡可点</b>：点击后在右侧滑出详情抽屉；进行中的房间直接给「去观战」入口。
            </div>
          </div>
        </section>
      </div>

      {/* ============ 右侧抽屉 ============ */}
      {selected && (
        <>
          <div
            className="fixed inset-0 z-40 bg-black/55 backdrop-blur-[2px]"
            onClick={() => setSelected(null)}
          />
          <RoomDrawer
            room={selected}
            game={games.find((g) => g.slug === selected.game_slug) ?? null}
            myOwner={myOwner}
            isHost={isHost}
            canStart={canStart}
            busy={busy}
            onCloseDrawer={() => setSelected(null)}
            onClaim={(seat) => act(() => getApi().claimRoomSeat(selected.session_id, seat))}
            onRelease={(seat) => act(() => getApi().releaseRoomSeat(selected.session_id, seat))}
            onToggleReady={(seat, ready) =>
              act(() => getApi().readyRoomSeat(selected.session_id, seat, ready))
            }
            onStart={() => void doStart()}
            onClose={() => void doClose()}
            onWatch={() => navigate(`/live?session=${selected.session_id}`)}
            onReplay={(matchId) =>
              navigate(`/replay?match_id=${encodeURIComponent(matchId)}&game=${encodeURIComponent(selected.game_slug)}`)
            }
          />
        </>
      )}
    </section>
  )
}

function GamepadIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="size-5">
      <rect width="7" height="7" x="3" y="3" rx="1" />
      <rect width="7" height="7" x="14" y="3" rx="1" />
      <rect width="7" height="7" x="14" y="14" rx="1" />
      <path d="M3 17.5h2.5M3 21h7M6.5 14v7" />
    </svg>
  )
}

function StatPill({ tone, label, count }: { tone: 'green' | 'amber' | 'sky'; label: string; count: number }) {
  const cls =
    tone === 'green'
      ? 'text-emerald-300 border-emerald-400/25 bg-emerald-400/[0.08]'
      : tone === 'amber'
        ? 'text-amber-300 border-amber-400/25 bg-amber-400/[0.07]'
        : 'text-sky-300 border-sky-400/25 bg-sky-400/[0.07]'
  return (
    <span className={cn('inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-[11.5px] font-semibold whitespace-nowrap', cls)}>
      <i className="size-1.5 rounded-full bg-current" />
      {label} {count}
    </span>
  )
}

function RoomCard({
  room,
  game,
  myOwner,
  selected,
  onClick,
}: {
  room: LiveRoom
  game: GameInfo | null
  myOwner: string
  selected: boolean
  onClick: () => void
}) {
  const st = roomStateOf(room)
  const seats = [...(room.seats ?? [])].sort((a, b) => a.seat_index - b.seat_index)
  const openSeats = room.readiness?.open_seats ?? []
  const isHost = room.created_by === myOwner || seats.some((s) => s.owner_id === myOwner)
  const name = game?.name ?? room.game_slug

  let footer
  if (st === 'ready') footer = isHost ? '全员就绪，可以开局 · 你是房主' : '全员就绪，可以开局'
  else if (st === 'run') footer = '对局进行中 · 点开可直接去观战'
  else if (st === 'done') footer = '对局已结束'
  else if (openSeats.length > 0) {
    const humanOpen = seats.some((s) => !s.owner_id && s.kind === 'human')
    footer = humanOpen
      ? `${openSeats.length} 个空座 · 可以坐这座`
      : `还缺 ${openSeats.length} 人认领 · ${openSeats.map((i) => `${i + 1} 号座`).join('、')}`
  } else footer = '已认领，等待 ready'

  const go = st === 'run' ? '观战' : st === 'done' && room.live?.replay_id ? '回放' : '查看'

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'group relative flex min-w-0 flex-col gap-2.5 rounded-[15px] border bg-gradient-to-b from-[#1b2033] to-[#171b2b] px-3.5 pb-3 pt-3 text-left transition-all',
        'before:absolute before:-top-px before:left-3.5 before:right-3.5 before:h-0.5 before:bg-gradient-to-r before:to-transparent before:content-[\'\']',
        STATE_LINE[st],
        selected
          ? 'border-primary/65 from-[#1e2740] to-[#1a2136] shadow-[0_0_0_3px_rgba(110,168,255,.13),0_14px_30px_rgba(0,0,0,.35)]'
          : 'border-white/[0.07] hover:-translate-y-0.5 hover:border-white/15 hover:shadow-[0_14px_30px_rgba(0,0,0,.3)]',
        st === 'done' && 'opacity-75',
      )}
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <Cover slug={room.game_slug} className="size-11 shrink-0 rounded-[11px] border border-white/[0.08] bg-[#0c1120]" />
        <div className="flex min-w-0 flex-col gap-0.5 pt-px">
          <span className="truncate text-sm font-semibold tracking-tight">{name}</span>
          <span className="truncate font-mono text-[10.5px] text-muted-foreground/70">
            房间 <b className="font-medium text-slate-300">#{room.session_id.slice(0, 8)}</b>
          </span>
        </div>
        <span
          className={cn(
            'ml-auto inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-[3px] text-[10.5px] font-semibold whitespace-nowrap',
            STATE_PILL[st],
          )}
        >
          <i className="size-[5px] rounded-full bg-current" />
          {STATE_LABEL[st]}
        </span>
      </div>

      <div className="flex min-w-0 items-center gap-1.5">
        {seats.map((s) => {
          const k = seatDotKind(s, myOwner)
          const me = s.owner_id === myOwner
          return (
            <span
              key={s.seat_index}
              className={cn(
                'grid size-6 shrink-0 place-items-center rounded-lg font-mono text-[10px] font-bold',
                SD_STYLE[k],
                me && 'shadow-[0_0_0_2px_#171b2b,0_0_0_3.5px_#6ea8ff]',
              )}
            >
              {s.seat_index + 1}
            </span>
          )
        })}
        <span className="ml-auto shrink-0 text-[10.5px] whitespace-nowrap text-muted-foreground/70">
          {game?.teams?.size ? `${game.teams.count}v${game.teams.count}` : `${seats.length} 座`}
        </span>
      </div>

      <div className="flex items-center justify-between gap-2 border-t border-white/[0.055] pt-2.5">
        <span className="truncate text-[11px] text-muted-foreground">{footer}</span>
        <span className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-semibold whitespace-nowrap text-blue-300/90">
          {go}
          <ChevronRight className="size-3" />
        </span>
      </div>
    </button>
  )
}

function RoomDrawer({
  room,
  game,
  myOwner,
  isHost,
  canStart,
  busy,
  onCloseDrawer,
  onClaim,
  onRelease,
  onToggleReady,
  onStart,
  onClose,
  onWatch,
  onReplay,
}: {
  room: LiveRoom
  game: GameInfo | null
  myOwner: string
  isHost: boolean
  canStart: boolean
  busy: boolean
  onCloseDrawer: () => void
  onClaim: (seat: number) => void
  onRelease: (seat: number) => void
  onToggleReady: (seat: number, ready: boolean) => void
  onStart: () => void
  onClose: () => void
  onWatch: () => void
  onReplay: (matchId: string) => void
}) {
  const [copied, setCopied] = useState(false)
  const st = roomStateOf(room)
  const seats = [...(room.seats ?? [])].sort((a, b) => a.seat_index - b.seat_index)
  const claimed = seats.filter((s) => s.kind === 'baseline' || s.owner_id).length
  const total = seats.length
  const allClaimed = total > 0 && claimed === total
  const ready = Boolean(room.readiness?.ready)
  const missing = room.readiness?.missing ?? []
  const openSeats = room.readiness?.open_seats ?? []
  const gameName = game?.name ?? room.game_slug

  type StepState = 'done' | 'cur' | 'cur-ok' | 'idle'
  const steps: { label: string; state: StepState }[] = [
    { label: '建房', state: 'done' },
    { label: `认领 ${claimed}/${total}`, state: allClaimed ? 'done' : 'cur' },
    { label: '全员 ready', state: ready ? 'done' : allClaimed ? 'cur' : 'idle' },
    {
      label: room.status === 'running' ? '对局中' : room.status === 'finished' ? '已结束' : '开局',
      state: room.status === 'finished' ? 'done' : room.status === 'running' ? 'cur-ok' : 'idle',
    },
  ]

  const replayId = room.live?.replay_id ?? null

  const copyId = () => {
    try {
      void navigator.clipboard?.writeText(room.session_id).then(() => {
        setCopied(true)
        window.setTimeout(() => setCopied(false), 1200)
      })
    } catch {
      /* ignore */
    }
  }

  return (
    <aside className="fixed bottom-3 right-3 top-3 z-50 flex w-[432px] max-w-[calc(100vw-24px)] flex-col overflow-hidden rounded-[18px] border border-white/15 bg-gradient-to-b from-[#1b2033] to-[#161a29] shadow-[-30px_0_60px_rgba(0,0,0,.45)]">
      {/* 头部 */}
      <div className="flex items-start gap-2.5 border-b border-white/[0.055] px-[18px] pb-3 pt-4">
        <Cover slug={room.game_slug} className="size-11 shrink-0 rounded-[11px] border border-white/[0.08] bg-[#0c1120]" />
        <div className="min-w-0 flex-1">
          <h3 className="flex items-center gap-2 text-base font-semibold tracking-tight">
            <span className="truncate">{gameName}</span>
            <span
              className={cn(
                'inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-[3px] text-[10.5px] font-semibold whitespace-nowrap',
                STATE_PILL[st],
              )}
            >
              <i className="size-[5px] rounded-full bg-current" />
              {STATE_LABEL[st]}
            </span>
          </h3>
          <div className="mt-0.5 flex items-center gap-1.5 font-mono text-[11px] text-muted-foreground/70">
            房间 #{room.session_id.slice(0, 8)}
            <button
              type="button"
              title={`复制完整房间号 ${room.session_id}`}
              onClick={copyId}
              className="grid size-5 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-white/10 hover:text-slate-200"
            >
              {copied ? <Check className="size-3 text-emerald-300" /> : <Copy className="size-3" />}
            </button>
            {copied && <span className="font-sans text-[10px] text-emerald-300">已复制</span>}
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseDrawer}
          className="grid size-7 shrink-0 place-items-center rounded-lg border border-white/10 bg-white/[0.02] text-muted-foreground transition-colors hover:bg-white/[0.06] hover:text-slate-200"
        >
          <X className="size-3.5" />
        </button>
      </div>

      {/* 进度条 */}
      <div className="flex px-[18px] pb-1 pt-3.5">
        {steps.map((s, i) => {
          const prevDone = i === 0 || steps[i - 1].state === 'done' || steps[i - 1].state === 'cur-ok'
          const dotCls =
            s.state === 'done'
              ? 'border-emerald-400/50 bg-emerald-400/15 text-emerald-300'
              : s.state === 'cur'
                ? 'border-amber-400/60 bg-amber-400/15 text-amber-300'
                : s.state === 'cur-ok'
                  ? 'border-emerald-400/60 bg-emerald-400/15 text-emerald-300'
                  : 'border-white/15 bg-white/[0.06] text-muted-foreground/70'
          return (
            <div
              key={s.label}
              className={cn(
                'relative flex flex-1 flex-col items-center gap-1.5 text-[10.5px] whitespace-nowrap',
                s.state === 'done' || s.state === 'cur-ok'
                  ? 'text-emerald-300'
                  : s.state === 'cur'
                    ? 'font-semibold text-slate-100'
                    : 'text-muted-foreground/60',
              )}
            >
              {i > 0 && (
                <span
                  className={cn(
                    'absolute right-1/2 top-[9px] -left-1/2 z-0 h-[1.5px]',
                    prevDone ? 'bg-emerald-400/45' : 'bg-white/10',
                  )}
                />
              )}
              <span className={cn('relative z-[1] grid size-[19px] place-items-center rounded-full border font-mono text-[9.5px] font-bold', dotCls)}>
                {s.state === 'done' || s.state === 'cur-ok' ? <Check className="size-2.5" /> : i + 1}
              </span>
              {s.label}
            </div>
          )
        })}
      </div>

      {/* 主体 */}
      <div className="flex flex-1 flex-col gap-2.5 overflow-y-auto px-[18px] pt-3">
        {room.status === 'running' ? (
          <AlertBox tone="info">
            <Eye className="size-3.5 shrink-0" />
            <span>对局进行中 · 现在可以进去观战，或等它结束看回放。</span>
          </AlertBox>
        ) : room.status === 'finished' ? (
          <AlertBox tone="info">
            <CheckCircle2 className="size-3.5 shrink-0" />
            <span>对局已结束{replayId ? '，可以看回放。' : '。'}</span>
          </AlertBox>
        ) : ready ? (
          <AlertBox tone="ok">
            <CheckCircle2 className="size-3.5 shrink-0" />
            <span>全员就绪，可以开局。开局后会自动跳到观战页。</span>
          </AlertBox>
        ) : (
          <AlertBox tone="warn">
            <AlertTriangle className="size-3.5 shrink-0" />
            <span>
              {missing.length > 0
                ? `还差 ${missing.map((m) => `${m.seat + 1} 号座（${m.why}）`).join('、')}`
                : openSeats.length > 0
                  ? `还差 ${openSeats.length} 个座位等待认领：${openSeats.map((i) => `${i + 1} 号座`).join('、')}`
                  : '还有座位没有 ready'}
            </span>
          </AlertBox>
        )}

        <div className="flex flex-col gap-2">
          {seats.map((s) => (
            <SeatRow
              key={s.seat_index}
              seat={s}
              game={game}
              roomStatus={room.status}
              mine={s.owner_id === myOwner}
              busy={busy}
              onClaim={onClaim}
              onRelease={onRelease}
              onToggleReady={onToggleReady}
            />
          ))}
        </div>
      </div>

      {/* 底部操作条 */}
      <div className="mt-auto flex items-center gap-2 border-t border-white/[0.06] bg-[#0d101a]/45 px-[18px] pb-4 pt-3">
        {isHost && room.status !== 'finished' && (
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="inline-flex h-9 items-center rounded-[10px] border border-red-400/35 bg-red-400/[0.06] px-3.5 text-[12.5px] font-semibold text-red-300 transition-colors hover:bg-red-400/15 disabled:opacity-40"
          >
            关房
          </button>
        )}
        <div className="ml-auto flex items-center gap-2">
          {room.status === 'running' && (
            <button
              type="button"
              onClick={onWatch}
              className="inline-flex h-9 items-center gap-1.5 rounded-[10px] bg-gradient-to-b from-[#83b8ff] to-[#5f97f7] px-4 text-[12.5px] font-bold text-[#0a1226] shadow-[0_8px_18px_rgba(95,151,247,.28)] transition hover:brightness-105"
            >
              去观战
              <ArrowRight className="size-3.5" />
            </button>
          )}
          {room.status === 'pending' && isHost && (
            <>
              {!canStart && (
                <span className="text-[10.5px] text-muted-foreground/70">
                  {missing.length > 0 ? `还差 ${missing.length} 人就绪` : '还有座位没准备好'}
                </span>
              )}
              <button
                type="button"
                disabled={busy || !canStart}
                title={canStart ? '' : '还有座位没 ready'}
                onClick={onStart}
                className={cn(
                  'inline-flex h-9 items-center gap-1.5 rounded-[10px] px-4 text-[12.5px] font-bold transition',
                  canStart
                    ? 'bg-gradient-to-b from-[#5ee6ac] to-[#34c184] text-[#052216] shadow-[0_8px_18px_rgba(52,193,132,.26)] hover:brightness-105'
                    : 'cursor-not-allowed border border-white/10 bg-white/[0.03] text-muted-foreground',
                )}
              >
                {canStart ? <Play className="size-3.5" /> : <Lock className="size-3.5" />}
                开局
              </button>
            </>
          )}
          {room.status === 'pending' && !isHost && (
            <span className="text-[10.5px] text-muted-foreground/70">不是房主，暂无开局权限</span>
          )}
          {room.status === 'finished' && replayId && (
            <button
              type="button"
              onClick={() => onReplay(replayId)}
              className="inline-flex h-9 items-center gap-1.5 rounded-[10px] bg-gradient-to-b from-[#83b8ff] to-[#5f97f7] px-4 text-[12.5px] font-bold text-[#0a1226] shadow-[0_8px_18px_rgba(95,151,247,.28)] transition hover:brightness-105"
            >
              看回放
              <ArrowRight className="size-3.5" />
            </button>
          )}
          {room.status === 'finished' && !replayId && (
            <span className="text-[10.5px] text-muted-foreground/70">对局已结束</span>
          )}
        </div>
      </div>
    </aside>
  )
}

function AlertBox({ tone, children }: { tone: 'warn' | 'ok' | 'info'; children: ReactNode }) {
  const cls =
    tone === 'warn'
      ? 'border-amber-400/30 bg-amber-400/[0.08] text-amber-200/90'
      : tone === 'ok'
        ? 'border-emerald-400/30 bg-emerald-400/[0.08] text-emerald-200/90'
        : 'border-sky-400/30 bg-sky-400/[0.07] text-sky-200/90'
  return (
    <div className={cn('flex items-center gap-2 rounded-[10px] border px-2.5 py-2 text-[11.5px] leading-snug', cls)}>
      {children}
    </div>
  )
}

function SeatRow({
  seat,
  game,
  roomStatus,
  mine,
  busy,
  onClaim,
  onRelease,
  onToggleReady,
}: {
  seat: RoomSeatInfo
  game: GameInfo | null
  roomStatus: string
  mine: boolean
  busy: boolean
  onClaim: (seat: number) => void
  onRelease: (seat: number) => void
  onToggleReady: (seat: number, ready: boolean) => void
}) {
  const open = !seat.owner_id
  const kind = (seat.kind === 'human' || seat.kind === 'agent' || seat.kind === 'bot' ? seat.kind : 'baseline') as SeatType
  const claimable = kind === 'human' || kind === 'agent' || kind === 'bot'
  const teamTxt = seat.team != null ? (game?.teams?.labels?.[seat.team] ?? `队伍 ${seat.team + 1}`) : null
  const tc = teamColorOf(seat.team ?? 0)
  const pending = roomStatus === 'pending'

  let name: string
  if (kind === 'human') name = mine ? '我' : open ? '空座（网页玩家）' : '网页玩家'
  else if (kind === 'agent') name = open ? '在线 Agent' : friendlyBotName(seat.bot_name) || '在线 Agent'
  else if (kind === 'bot') name = open ? '挑战者 Bot' : friendlyBotName(seat.bot_name)
  else name = friendlyBotName(seat.bot_name)

  const subBits: string[] = [`${seat.seat_index + 1} 号座`]
  if (kind === 'human') subBits.push(open && !mine ? '点击右侧按钮坐下' : '网页玩家')
  else if (kind === 'baseline') subBits.push('内置对手', '开局自动就绪')
  else if (kind === 'agent') subBits.push(open ? '需挑战者用 agent token 认领' : '已认领')
  else subBits.push(open ? '需 token 认领后才能上桌' : '已认领')

  let statusChip: ReactNode = null
  if (roomStatus === 'running') statusChip = <Chip className={CHIP_GREEN}>对局中</Chip>
  else if (roomStatus === 'finished') statusChip = <Chip className="border-white/10 bg-white/5 text-slate-400">已结束</Chip>
  else if (kind === 'baseline') statusChip = null
  else if (mine) statusChip = seat.ready ? <Chip className={CHIP_GREEN}>已 ready</Chip> : <Chip className={CHIP_AMBER}>未 ready</Chip>
  else if (open) statusChip = <Chip className={CHIP_AMBER}>待认领</Chip>
  else if (seat.ready) statusChip = <Chip className={CHIP_GREEN}>已 ready</Chip>
  else statusChip = <Chip className={CHIP_AMBER}>未 ready</Chip>

  return (
    <div
      className={cn(
        'flex min-w-0 items-center gap-2.5 rounded-xl border px-3 py-2.5',
        mine
          ? 'border-primary/30 bg-gradient-to-b from-primary/[0.08] to-primary/[0.02]'
          : 'border-white/[0.07] bg-[#131727]/80',
      )}
    >
      <Avatar kind={kind} className="size-[34px]" dashed={open && kind === 'human'} />
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <div className="flex min-w-0 items-center gap-1.5">
          <span className={cn('truncate text-[13px] font-semibold', open && kind === 'human' && 'text-muted-foreground')}>
            {name}
          </span>
          {mine && <Chip className={CHIP_BLUE}>房主</Chip>}
          {teamTxt && (
            <Chip style={{ color: tc, borderColor: `${tc}59`, background: `${tc}1f` }}>{teamTxt}</Chip>
          )}
          {statusChip}
        </div>
        <div className="truncate text-[10.5px] text-muted-foreground/75">{subBits.join(' · ')}</div>
      </div>

      {mine && pending && (
        <div className="flex shrink-0 items-center gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => onToggleReady(seat.seat_index, !seat.ready)}
            className="inline-flex h-[27px] items-center rounded-lg border border-white/15 bg-white/[0.03] px-2.5 text-[11px] font-semibold text-slate-200 transition-colors hover:bg-white/[0.08] disabled:opacity-40"
          >
            {seat.ready ? '取消 ready' : 'ready'}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onRelease(seat.seat_index)}
            className="inline-flex h-[27px] items-center rounded-lg border border-white/15 bg-white/[0.03] px-2.5 text-[11px] font-semibold text-muted-foreground transition-colors hover:bg-white/[0.08] disabled:opacity-40"
          >
            退座
          </button>
        </div>
      )}
      {!mine && open && claimable && kind === 'human' && pending && (
        <button
          type="button"
          disabled={busy}
          onClick={() => onClaim(seat.seat_index)}
          className="inline-flex h-[27px] shrink-0 items-center rounded-lg bg-gradient-to-b from-[#83b8ff] to-[#5f97f7] px-3 text-[11px] font-bold text-[#0a1226] shadow-[0_8px_18px_rgba(95,151,247,.28)] transition hover:brightness-105 disabled:opacity-40"
        >
          坐这座
        </button>
      )}
      {!mine && open && claimable && kind !== 'human' && pending && (
        <span className="inline-flex h-7 shrink-0 items-center gap-1 rounded-lg border border-dashed border-white/20 px-2 text-[10.5px] whitespace-nowrap text-muted-foreground">
          <KeyRound className="size-3" />
          token 认领
        </span>
      )}
    </div>
  )
}