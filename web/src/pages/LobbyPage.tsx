import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getApi } from '@/lib/api'
import type { GameInfo, LiveRoom, Opponent, RoomSeatInfo, RoomSeatSpec } from '@/lib/api/types'
import { getGuestId } from '@/lib/guest'
import { friendlyBotName } from '@/lib/labels'

type SeatType = 'human' | 'baseline' | 'agent' | 'bot'

const SEAT_TYPE_LABEL: Record<SeatType, string> = {
  human: '我/网页玩家',
  baseline: '内置对手',
  agent: '在线 Agent（认领）',
  bot: '挑战者 Bot（认领）',
}

const STATUS_LABEL: Record<string, string> = {
  pending: '待开局',
  running: '进行中',
  finished: '已结束',
}

export function LobbyPage() {
  const navigate = useNavigate()
  const myOwner = `guest:${getGuestId()}`
  const [games, setGames] = useState<GameInfo[]>([])
  const [rooms, setRooms] = useState<LiveRoom[]>([])
  const [selected, setSelected] = useState<LiveRoom | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // 建房表单
  const [gameSlug, setGameSlug] = useState('')
  const [seatTypes, setSeatTypes] = useState<SeatType[]>([])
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
        const first = list.find((g) => (g.protocol ?? 'interactive') === 'interactive')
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
      if (t === 'baseline') spec.name = defaultOpponent
      if (teams) spec.team = teamOf(i)
      return spec
    })
  }, [seatTypes, gameInfo, defaultOpponent])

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

  return (
    <section className="mx-auto flex max-w-6xl flex-col gap-5 p-6 sm:p-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">对局大厅</h1>
        <p className="text-sm text-muted-foreground">
          建房 → 认领座位 → 全员 ready → 开局 → 跳观战 · 游客身份 {getGuestId().slice(0, 8)}…
        </p>
      </header>

      {error && (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-3 text-sm text-destructive">
          {error}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_1.15fr]">
        {/* 左：建房 + 房间列表 */}
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
            <h2 className="text-sm font-semibold">开一局</h2>
            <label className="flex items-center justify-between gap-3 text-sm">
              <span className="text-muted-foreground">游戏</span>
              <select
                value={gameSlug}
                onChange={(e) => setGameSlug(e.target.value)}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              >
                {interactiveGames.map((g) => (
                  <option key={g.slug} value={g.slug}>
                    {g.name}（{g.min_players}-{g.max_players} 人{gameInfo?.teams ? '·组队' : ''}）
                  </option>
                ))}
              </select>
            </label>

            <div className="flex flex-col gap-2">
              <span className="text-xs text-muted-foreground">座位表（{seatTypes.length} 座）</span>
              {seatTypes.map((t, i) => (
                <div key={i} className="flex items-center justify-between gap-2 text-sm">
                  <span className="text-muted-foreground">
                    {i + 1} 号座
                    {gameInfo?.teams && (
                      <span className="ml-1 text-[11px]">
                        {teamLabelOf(gameInfo, i)}
                      </span>
                    )}
                  </span>
                  <select
                    value={t}
                    onChange={(e) =>
                      setSeatTypes((prev) =>
                        prev.map((x, j) => (j === i ? (e.target.value as SeatType) : x)),
                      )
                    }
                    className="rounded-md border border-border bg-background px-2 py-1 text-xs"
                  >
                    {(Object.keys(SEAT_TYPE_LABEL) as SeatType[]).map((opt) => (
                      <option key={opt} value={opt}>
                        {SEAT_TYPE_LABEL[opt]}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
              <p className="text-[11px] text-muted-foreground">
                我/网页玩家占 human 座；内置对手开局即 ready；agent/bot 座要挑战者用 token 认领。
              </p>
            </div>

            <button
              type="button"
              disabled={busy || !gameSlug}
              onClick={doCreate}
              className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-40"
            >
              建房
            </button>
          </div>

          <div className="flex flex-col gap-2 rounded-lg border border-border bg-card/40 p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold">大厅房间（{rooms.length}）</h2>
              <button
                type="button"
                onClick={() => void refreshRooms()}
                className="rounded-md border border-border px-2 py-0.5 text-xs hover:bg-accent"
              >
                刷新
              </button>
            </div>
            {rooms.length === 0 ? (
              <p className="text-xs text-muted-foreground">还没有开放房间，先开一局吧。</p>
            ) : (
              <div className="flex max-h-[420px] flex-col gap-2 overflow-auto">
                {rooms.map((r) => {
                  const name = games.find((g) => g.slug === r.game_slug)?.name ?? r.game_slug
                  const openSeats = r.readiness?.open_seats?.length ?? 0
                  return (
                    <button
                      key={r.session_id}
                      type="button"
                      onClick={() => void openRoom(r.session_id)}
                      className={`flex items-center justify-between rounded-md border px-3 py-2 text-left text-sm hover:bg-accent ${
                        selected?.session_id === r.session_id
                          ? 'border-primary/50 bg-primary/10'
                          : 'border-border/60'
                      }`}
                    >
                      <span className="flex flex-col">
                        <span className="font-medium">{name}</span>
                        <span className="text-[11px] text-muted-foreground">
                          房间 {r.session_id.slice(0, 8)} · {r.seats?.length ?? 0} 座 ·{' '}
                          {STATUS_LABEL[r.status] ?? r.status}
                          {openSeats > 0 ? ` · 空 ${openSeats}` : ''}
                        </span>
                      </span>
                      <span
                        className={`text-xs ${
                          r.readiness?.ready ? 'text-emerald-400' : 'text-amber-400'
                        }`}
                      >
                        {r.readiness?.ready ? '可开局' : '待准备'}
                      </span>
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        {/* 右：房间详情 */}
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
          {!selected ? (
            <p className="grid h-full place-items-center text-sm text-muted-foreground">
              选一个房间，或新建一局
            </p>
          ) : (
            <RoomDetail
              room={selected}
              gameName={games.find((g) => g.slug === selected.game_slug)?.name ?? selected.game_slug}
              gameInfo={games.find((g) => g.slug === selected.game_slug) ?? null}
              myOwner={myOwner}
              isHost={isHost}
              canStart={canStart}
              busy={busy}
              onClaim={(seat) => act(() => getApi().claimRoomSeat(selected.session_id, seat))}
              onRelease={(seat) => act(() => getApi().releaseRoomSeat(selected.session_id, seat))}
              onToggleReady={(seat, ready) =>
                act(() => getApi().readyRoomSeat(selected.session_id, seat, ready))
              }
              onStart={() => void doStart()}
              onClose={() => void doClose()}
              onWatch={() => navigate(`/live?session=${selected.session_id}`)}
            />
          )}
        </div>
      </div>
    </section>
  )
}

function teamLabelOf(game: GameInfo, seat: number): string {
  const t = game.teams
  if (!t || !t.size) return ''
  const idx = Math.min(t.count - 1, Math.floor(seat / t.size))
  return t.labels?.[idx] ?? `队伍 ${idx + 1}`
}

function RoomDetail(props: {
  room: LiveRoom
  gameName: string
  gameInfo: GameInfo | null
  myOwner: string
  isHost: boolean
  canStart: boolean
  busy: boolean
  onClaim: (seat: number) => void
  onRelease: (seat: number) => void
  onToggleReady: (seat: number, ready: boolean) => void
  onStart: () => void
  onClose: () => void
  onWatch: () => void
}) {
  const { room, gameName, gameInfo, myOwner, isHost, canStart, busy } = props
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <div className="flex flex-col">
          <h2 className="text-base font-semibold">{gameName}</h2>
          <span className="text-xs text-muted-foreground">
            房间 {room.session_id} · {STATUS_LABEL[room.status] ?? room.status}
            {room.readiness?.ready ? ' · 全员就绪' : ' · 待准备'}
          </span>
        </div>
        <div className="flex gap-2">
          {room.status === 'running' && (
            <button
              type="button"
              onClick={props.onWatch}
              className="rounded-md bg-primary px-3 py-1 text-sm text-primary-foreground hover:opacity-90"
            >
              去观战
            </button>
          )}
          {room.status === 'pending' && isHost && (
            <button
              type="button"
              disabled={busy || !canStart}
              onClick={props.onStart}
              className="rounded-md bg-emerald-600 px-3 py-1 text-sm text-white hover:bg-emerald-500 disabled:opacity-40"
              title={canStart ? '' : '还有座位没 ready'}
            >
              开局
            </button>
          )}
          {isHost && room.status !== 'finished' && (
            <button
              type="button"
              disabled={busy}
              onClick={props.onClose}
              className="rounded-md border border-destructive/50 px-3 py-1 text-sm text-destructive hover:bg-destructive/10 disabled:opacity-40"
            >
              关房
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-col gap-2">
        {[...(room.seats ?? [])]
          .sort((a, b) => a.seat_index - b.seat_index)
          .map((s) => (
            <SeatRow
              key={s.seat_index}
              seat={s}
              gameInfo={gameInfo}
              mine={s.owner_id === myOwner}
              busy={busy}
              onClaim={props.onClaim}
              onRelease={props.onRelease}
              onToggleReady={props.onToggleReady}
            />
          ))}
      </div>

      {!room.readiness?.ready && room.readiness?.missing?.length ? (
        <p className="text-xs text-amber-400">
          还差：{room.readiness.missing.map((m) => `${m.seat + 1}号座(${m.why})`).join('、')}
        </p>
      ) : null}
    </div>
  )
}

function SeatRow(props: {
  seat: RoomSeatInfo
  gameInfo: GameInfo | null
  mine: boolean
  busy: boolean
  onClaim: (seat: number) => void
  onRelease: (seat: number) => void
  onToggleReady: (seat: number, ready: boolean) => void
}) {
  const { seat, gameInfo, mine, busy } = props
  const claimable = seat.kind === 'human' || seat.kind === 'agent' || seat.kind === 'bot'
  const open = !seat.owner_id
  const teamTxt =
    seat.team != null
      ? (gameInfo?.teams?.labels?.[seat.team] ?? `队伍 ${seat.team + 1}`)
      : null
  const name =
    seat.kind === 'human'
      ? seat.owner_id
        ? mine
          ? '我'
          : '网页玩家'
        : '空座（网页玩家）'
      : seat.kind === 'agent'
        ? open
          ? '空座（Agent）'
          : '在线 Agent'
        : seat.kind === 'bot'
          ? open
            ? '空座（Bot）'
            : friendlyBotName(seat.bot_name)
          : friendlyBotName(seat.bot_name)

  return (
    <div className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm">
      <span className="flex items-center gap-2">
        <span className="text-muted-foreground">{seat.seat_index + 1}号</span>
        <span className="font-medium">{name}</span>
        {teamTxt && <span className="text-[11px] text-sky-300">{teamTxt}</span>}
        <span
          className={`text-[11px] ${
            seat.ready ? 'text-emerald-400' : seat.kind === 'baseline' ? 'text-muted-foreground' : 'text-amber-400'
          }`}
        >
          {seat.kind === 'baseline' ? '内置·就绪' : seat.ready ? '已 ready' : open ? '未认领' : '未 ready'}
        </span>
      </span>
      <span className="flex items-center gap-2">
        {mine ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => props.onToggleReady(seat.seat_index, !seat.ready)}
              className="rounded-md border border-border px-2 py-0.5 text-xs hover:bg-accent disabled:opacity-40"
            >
              {seat.ready ? '取消 ready' : 'ready'}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => props.onRelease(seat.seat_index)}
              className="rounded-md border border-border px-2 py-0.5 text-xs text-muted-foreground hover:bg-accent disabled:opacity-40"
            >
              退座
            </button>
          </>
        ) : open && claimable && seat.kind === 'human' ? (
          <button
            type="button"
            disabled={busy}
            onClick={() => props.onClaim(seat.seat_index)}
            className="rounded-md border border-primary/50 px-2 py-0.5 text-xs text-primary hover:bg-primary/10 disabled:opacity-40"
          >
            坐这座
          </button>
        ) : open && claimable ? (
          <span className="text-[11px] text-muted-foreground">需 agent token 认领</span>
        ) : null}
      </span>
    </div>
  )
}
