// 方寸文明 2v2 mini-civ-2v2 沙盘（契约 arena.sandbox@1）
// 2.5D 透视棋盘：18×9 俯斜梯形网格 + 立起来的微缩棋子/城郭/林木，带落地阴影与前后遮挡排序。
// 4 座 2 队：seat0/1 一队（鎏金）、seat2/3 一队（青岚）；同队共享视野、无友伤；资源与据点按座位归属。
// 数据只来自 frame.extra.civ（adapt 归一），不碰平台 store、不调后端接口。
export const contract = 'arena.sandbox@1'

const ASSET = new URL('assets/', import.meta.url).href

const VIEW_W = 1120
const VIEW_H = 660
const BOARD = { topY: 128, botY: 552, topHalf: 290, botHalf: 410 }
const CX = 560
const SEATS = [0, 1, 2, 3]

const DEFAULT_COLS = 18
const DEFAULT_ROWS = 9

// 队伍配色（按队伍序号 0/1；同队两座同色，用 ①②③④ 座位号区分）
const TEAM = {
  0: {
    name: '鎏金', main: '#e2b04f', soft: '#ffe6a3', dark: '#7c531c',
    bg: 'rgba(217,164,65,.14)', border: 'rgba(217,164,65,.5)', glow: 'rgba(255,208,110,.35)',
  },
  1: {
    name: '青岚', main: '#7fb3d5', soft: '#c9edfa', dark: '#36657d',
    bg: 'rgba(127,179,213,.14)', border: 'rgba(127,179,213,.5)', glow: 'rgba(159,228,255,.32)',
  },
}
const NEUTRAL = { name: '中立', main: '#b8b19b', soft: '#e8e2d0', dark: '#6d685b' }
const SEAT_GLYPH = ['①', '②', '③', '④']

let CTX_TEAM_LABELS = []
const teamLabel = (pal) => (CTX_TEAM_LABELS && CTX_TEAM_LABELS[pal]) || TEAM[pal === 1 ? 1 : 0].name

const OBJECTIVE_SHORT = { granary: '粮仓', ore_lord: '矿主', warlord: '战将' }
const EVENT_SHORT = { harvest: '丰年', ore_rush: '矿潮', conscription: '征兵令', armament: '军备热' }
const EVENT_DESC = {
  harvest: '本回合农田收益 +1 粮',
  ore_rush: '本回合矿场收益 +1 矿',
  conscription: '本回合招募费用 -2 粮',
  armament: '本回合锻造与修城防费用 -2 矿',
}
const TERRAIN_LABEL = { plain: '平原', forest: '森林', mountain: '山' }

const objectiveCardUrl = (id) =>
  `${ASSET}cards/${OBJECTIVE_SHORT[id] ? `objective-${id}` : 'objective-back'}.svg`
const eventCardUrl = (id) =>
  `${ASSET}cards/${EVENT_SHORT[id] ? `event-${id}` : 'event-back'}.svg`

const esc = (s) =>
  String(s == null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

/** 座位 → 队伍配色索引（0/1） */
const seatPal = (civ, seat) => {
  const p = civ && Array.isArray(civ.seatPal) ? civ.seatPal[seat] : null
  if (p === 0 || p === 1) return p
  return seat < 2 ? 0 : 1
}
const seatColor = (civ, seat) => TEAM[seatPal(civ, seat)]
const seatTeam = (civ, seat) => (civ && Array.isArray(civ.teams) && civ.teams[seat] != null ? String(civ.teams[seat]) : String(seat % 2))
const teamPalOf = (civ, teamLabelRaw) => {
  const order = civ && Array.isArray(civ.teamOrder) ? civ.teamOrder : ['0', '1']
  const i = order.indexOf(String(teamLabelRaw))
  return i <= 0 ? 0 : 1
}
const clampSeat = (v, fallback) => {
  const n = Number(v)
  return Number.isInteger(n) && n >= 0 && n <= 3 ? n : fallback
}

function hash2(x, y) {
  let h = (Math.imul(x + 11, 374761393) + Math.imul(y + 7, 668265263)) | 0
  h = Math.imul(h ^ (h >>> 13), 1274126177)
  return ((h ^ (h >>> 16)) >>> 0) / 4294967295
}

function makeProj(cols, rows) {
  const W = Math.max(2, cols || DEFAULT_COLS)
  const H = Math.max(2, rows || DEFAULT_ROWS)
  const yAt = (t) => BOARD.topY + (BOARD.botY - BOARD.topY) * (0.68 * t + 0.32 * t * t)
  const halfAt = (t) => BOARD.topHalf + (BOARD.botHalf - BOARD.topHalf) * (0.86 * t + 0.14 * t * t)
  const p = (u, v) => {
    const t = Math.max(0, Math.min(1, v / H))
    const half = halfAt(t)
    return {
      x: CX + ((u / W) * 2 - 1) * half,
      y: yAt(t),
      s: half / BOARD.botHalf,
    }
  }
  const cellW = (x, y) => (halfAt((y + 0.5) / H) * 2) / W
  return { w: W, h: H, p, cellW }
}

// ---------------------------------------------------------------- adapt 归一
function num(v, fallback) {
  const n = Number(v)
  return Number.isFinite(n) ? n : fallback
}
function arr(v) {
  return Array.isArray(v) ? v : []
}
function posOf(v) {
  if (Array.isArray(v)) return [num(v[0], 0), num(v[1], 0)]
  return [0, 0]
}
function normalizeMap(map, cols, rows) {
  const out = []
  for (let y = 0; y < rows; y++) {
    const row = map && map[y]
    out.push(Array.isArray(row) ? row.join('') : String(row == null ? '' : row))
  }
  for (let y = 0; y < rows; y++) {
    out[y] = (out[y] || '').padEnd(cols, '.').slice(0, cols).replace(/[^.f^]/g, '.')
  }
  return out
}
function normalizeNode(n) {
  const kind = n && (n.type === 'mine' || n.kind === 'mine') ? 'mine' : 'farm'
  const ownerRaw = n ? n.owner : null
  const oNum = ownerRaw === null || ownerRaw === undefined || ownerRaw === '' ? NaN : Number(ownerRaw)
  const owner = Number.isInteger(oNum) && oNum >= 0 && oNum <= 3 ? oNum : null
  return { id: String(n && n.id != null ? n.id : ''), type: kind, pos: posOf(n && n.pos), owner }
}
function normalizeUnit(u) {
  return {
    id: String(u && u.id != null ? u.id : ''),
    seat: clampSeat(u && u.seat, 0),
    pos: posOf(u && u.pos),
    hp: num(u && (u.hp != null ? u.hp : u.max_hp), 0),
    maxHp: num(u && (u.max_hp != null ? u.max_hp : u.hp), 6),
    atk: num(u && u.atk, 2),
    moved: !!(u && u.moved),
    attacked: !!(u && u.attacked),
    fresh: !!(u && u.fresh),
    forges: num(u && u.forges, 0),
  }
}
function normalizeCapital(c) {
  return {
    seat: clampSeat(c && c.seat, 0),
    team: c && c.team != null ? String(c.team) : null,
    pos: posOf(c && c.pos),
    hp: num(c && c.hp, 0),
    max_hp: num(c && (c.max_hp != null ? c.max_hp : c.maxHp), 10),
    fortify_count: num(c && c.fortify_count, 0),
    fortify_max: num(c && (c.fortify_max != null ? c.fortify_max : 3), 3),
  }
}
function normalizeObjective(obj) {
  if (!obj || typeof obj !== 'object') return null
  return {
    id: String(obj.id || ''),
    desc: String(obj.desc || ''),
    done: !!obj.done,
  }
}

function normalizeIntents(raw) {
  const list = arr(raw)
  return SEATS.map((seat) => {
    const item = list.find((x) => num(x && x.seat, -1) === seat) || {}
    return { seat, text: String(item.text || '').trim(), tick: num(item.tick, -1) }
  })
}

function makeCivSkeleton(raw, tickFallback) {
  const mapRaw = arr(raw && raw.map)
  const rowsGuess = mapRaw.length || DEFAULT_ROWS
  const colsGuess = mapRaw[0]
    ? (Array.isArray(mapRaw[0]) ? mapRaw[0].length : String(mapRaw[0]).length)
    : DEFAULT_COLS
  const cols = Math.max(2, Math.trunc(num(raw && raw.width, colsGuess) || colsGuess))
  const rows = Math.max(2, Math.trunc(num(raw && raw.height, rowsGuess) || rowsGuess))
  const round = num(raw && raw.round, 1) || 1
  const maxRounds = num(raw && (raw.max_rounds != null ? raw.max_rounds : raw.maxRounds), 20) || 20
  const activeSeat = clampSeat(raw && (raw.active_seat != null ? raw.active_seat : raw.turn), 0)
  const teamsRaw = arr(raw && raw.teams)
  const teams = teamsRaw.length >= 4 ? SEATS.map((s) => String(teamsRaw[s])) : ['0', '0', '1', '1']
  const teamOrder = []
  for (const t of teams) if (!teamOrder.includes(t)) teamOrder.push(t)
  const seatPalArr = teams.map((t) => (teamOrder.indexOf(t) <= 0 ? 0 : 1))
  const wtRaw = raw ? raw.winner_team : null
  const winnerTeam = wtRaw === null || wtRaw === undefined || wtRaw === '' ? null : String(wtRaw)
  const wRaw = raw ? raw.winner : null
  const winnerSeat = wRaw === null || wRaw === undefined || wRaw === '' ? null : (Number(wRaw) === -1 ? -1 : clampSeat(wRaw, null))
  const endReason = raw && raw.end_reason != null ? String(raw.end_reason) : null
  const tick = num(raw && raw.tick != null ? raw.tick : tickFallback, 0)
  const eventRaw = raw && raw.event
  let event = null
  if (eventRaw && typeof eventRaw === 'object') {
    const id = String(eventRaw.id || '')
    event = {
      id,
      name: String(eventRaw.name || EVENT_SHORT[id] || id),
      desc: eventRaw.desc != null ? String(eventRaw.desc) : (EVENT_DESC[id] || ''),
    }
  } else if (typeof eventRaw === 'string' && eventRaw) {
    event = { id: eventRaw, name: EVENT_SHORT[eventRaw] || eventRaw, desc: EVENT_DESC[eventRaw] || '' }
  }
  let scores = null
  if (Array.isArray(raw && raw.scores) && raw.scores.length >= 4) scores = raw.scores.slice(0, 4).map((x) => num(x, 0))
  let winnerSeats = []
  const wsRaw = arr(raw && raw.winner_seats).map((x) => num(x, -1)).filter((x) => x >= 0 && x <= 3)
  if (wsRaw.length) winnerSeats = wsRaw
  else if (winnerTeam !== null) winnerSeats = SEATS.filter((s) => teams[s] === winnerTeam)
  else if (winnerSeat !== null && winnerSeat >= 0) winnerSeats = [winnerSeat]
  const finished = !!(raw && (raw.type === 'end' || raw.finished)) || winnerTeam !== null || winnerSeat !== null || !!endReason
  return {
    cols,
    rows,
    tick,
    round,
    maxRounds,
    activeSeat,
    ap: num(raw && raw.ap, 0),
    maxAp: num(raw && (raw.max_ap != null ? raw.max_ap : raw.maxAp), 3) || 3,
    turnOrder: arr(raw && raw.turn_order).map((x) => clampSeat(x, 0)),
    teams,
    teamOrder,
    seatPal: seatPalArr,
    map: normalizeMap(raw && raw.map, cols, rows),
    nodes: arr(raw && raw.nodes).map(normalizeNode),
    capitals: arr(raw && raw.capitals).map(normalizeCapital),
    units: [],
    players: [],
    event,
    events: arr(raw && raw.events).map(String),
    winnerTeam,
    winnerSeat,
    winnerSeats,
    endReason,
    scores,
    intents: normalizeIntents(raw && raw.intents),
    finished,
    spectator: !!(raw && raw.spectator),
    mySeat: null,
    allySeat: null,
    lastAction: '',
  }
}

function ownedCounts(nodes, seat) {
  let farm = 0
  let mine = 0
  for (const n of nodes) {
    if (n.owner !== seat) continue
    if (n.type === 'mine') mine += 1
    else farm += 1
  }
  return { farm, mine }
}

function buildPlayer(seat, p, nodes, cap, units, civ) {
  const ownNodes = ownedCounts(nodes, seat)
  const team = p && p.team != null ? String(p.team) : seatTeam(civ, seat)
  if (p && typeof p === 'object') {
    const capRaw = p.capital || cap || null
    const capNorm = capRaw ? normalizeCapital({ ...capRaw, seat }) : null
    const pUnits = Array.isArray(p.units) ? p.units.map((u) => normalizeUnit({ ...u, seat })) : null
    return {
      seat,
      team,
      known: p.food != null || p.ore != null || p.objective != null || p.capital != null || Array.isArray(p.units),
      food: p.food != null ? num(p.food, 0) : null,
      ore: p.ore != null ? num(p.ore, 0) : null,
      kills: p.kills != null ? num(p.kills, 0) : null,
      farmCount: p.farm_count != null ? num(p.farm_count, 0) : ownNodes.farm,
      mineCount: p.mine_count != null ? num(p.mine_count, 0) : ownNodes.mine,
      capital: capNorm,
      objective: normalizeObjective(p.objective),
      units: pUnits || units.filter((u) => u.seat === seat),
    }
  }
  return {
    seat,
    team,
    known: false,
    food: null,
    ore: null,
    kills: null,
    farmCount: null,
    mineCount: null,
    capital: cap ? normalizeCapital({ ...cap, seat }) : null,
    objective: null,
    units: units.filter((u) => u.seat === seat),
  }
}

function buildPlayers(playersRaw, nodes, capitals, units, civ) {
  const list = arr(playersRaw)
  return SEATS.map((seat) => {
    const p = list.find((x) => num(x && x.seat, -1) === seat) || list[seat] || null
    const cap = capitals.find((c) => c.seat === seat) || null
    return buildPlayer(seat, p, nodes, cap, units, civ)
  })
}

function normalizeGlobal(raw, tickFallback, opts) {
  const civ = makeCivSkeleton(raw, tickFallback)
  civ.spectator = true
  civ.mySeat = null
  civ.allySeat = null
  const topUnits = arr(raw && raw.units)
  const rawUnits = topUnits.length
    ? topUnits.map((u) => normalizeUnit(u))
    : arr(raw && raw.players).flatMap((p) =>
        arr(p && p.units).map((u) => normalizeUnit({ ...u, seat: num(p.seat, 0) })),
      )
  civ.units = rawUnits
  civ.intents = normalizeIntents(raw && raw.intents)
  civ.players = buildPlayers(raw && raw.players, civ.nodes, civ.capitals, civ.units, civ)
  for (const p of civ.players) {
    p.intent = (civ.intents[p.seat] || {}).text || ''
    if (p.known) p.units = civ.units.filter((u) => u.seat === p.seat)
  }
  if (opts && opts.scores) civ.scores = opts.scores
  return civ
}

function normalizePlayerFrame(raw, tickFallback) {
  const civ = makeCivSkeleton(raw, tickFallback)
  civ.spectator = false
  const priv = raw && raw.private && typeof raw.private === 'object' ? raw.private : null
  let seat = -1
  if (priv && priv.seat != null) seat = clampSeat(priv.seat, -1)
  if (seat < 0 && raw && typeof raw.you === 'number') seat = clampSeat(raw.you, -1)
  if (seat < 0) seat = 0
  civ.mySeat = seat
  const allyRaw = priv && priv.ally && typeof priv.ally === 'object' ? priv.ally : null
  let allySeat = allyRaw ? clampSeat(allyRaw.seat, -1) : -1
  if (allySeat < 0 || allySeat === seat || seatTeam(civ, allySeat) !== seatTeam(civ, seat)) {
    allySeat = SEATS.find((s) => s !== seat && seatTeam(civ, s) === seatTeam(civ, seat))
    if (allySeat === undefined) allySeat = -1
  }
  civ.allySeat = allySeat
  const ownUnits = priv ? arr(priv.units).map((u) => normalizeUnit({ ...u, seat })) : []
  const allyUnits = allyRaw && allySeat >= 0 ? arr(allyRaw.units).map((u) => normalizeUnit({ ...u, seat: allySeat })) : []
  const enemyVisible = arr(raw && raw.enemy_units).map((u) => normalizeUnit(u))
  civ.units = [...ownUnits, ...allyUnits, ...enemyVisible]
  let ownPlayerRaw = null
  if (priv) {
    ownPlayerRaw = {
      seat,
      team: seatTeam(civ, seat),
      food: priv.food,
      ore: priv.ore,
      kills: priv.kills,
      capital: priv.capital || null,
      objective: priv.objective || null,
      units: priv.units || [],
    }
  } else if (raw && raw.you && typeof raw.you === 'object') {
    ownUnits.splice(0, ownUnits.length, ...arr(raw.you.units).map((u) => normalizeUnit({ ...u, seat })))
    ownPlayerRaw = { ...raw.you, seat, team: seatTeam(civ, seat) }
  }
  const allyPlayerRaw = allyRaw && allySeat >= 0
    ? {
        seat: allySeat,
        team: allyRaw.team != null ? String(allyRaw.team) : seatTeam(civ, allySeat),
        food: allyRaw.food,
        ore: allyRaw.ore,
        kills: allyRaw.kills,
        capital: allyRaw.capital || null,
        objective: null, // 队友密令不公开
        units: allyRaw.units || [],
      }
    : null
  civ.players = SEATS.map((s) => {
    const cap = civ.capitals.find((c) => c.seat === s) || null
    if (s === seat && ownPlayerRaw) return buildPlayer(s, ownPlayerRaw, civ.nodes, cap, ownUnits, civ)
    if (s === allySeat && allyPlayerRaw) return buildPlayer(s, allyPlayerRaw, civ.nodes, cap, allyUnits, civ)
    return buildPlayer(s, null, civ.nodes, cap, enemyVisible.filter((u) => u.seat === s), civ)
  })
  return civ
}

function normalizeReplayTurn(turn) {
  const tick = num(turn && turn.t, 0)
  const specVisible = turn && turn.spectator && turn.spectator.visible
  let civ
  if (specVisible && (specVisible.map || specVisible.width != null || specVisible.size != null)) {
    civ = normalizeGlobal(specVisible, tick)
    if (!civ.finished) civ.finished = !!(specVisible.end_reason || specVisible.winner_team != null)
  } else {
    const obs = arr(turn && turn.obs)
    let base = null
    const privBySeat = {}
    const seenBy = {}
    for (const o of obs) {
      const v = o && o.visible && typeof o.visible === 'object' ? o.visible : null
      if (!v) continue
      if (!base && v.map) base = v
      const seat = clampSeat(o.seat, 0)
      if (o.private && typeof o.private === 'object') privBySeat[seat] = o.private
      else if (v.you && typeof v.you === 'object') privBySeat[seat] = v.you
      for (const eu of arr(v.enemy_units)) {
        const es = clampSeat(eu && eu.seat, -1)
        if (es >= 0) {
          if (!seenBy[es]) seenBy[es] = {}
          seenBy[es][String(eu.id != null ? eu.id : `${es}:${posOf(eu.pos).join(',')}`)] = eu
        }
      }
    }
    if (!base) throw new Error('mini-civ-2v2: 回放帧里没有盘面')
    civ = makeCivSkeleton({
      ...base,
      tick,
      capitals: base.capitals || [],
    }, tick)
    civ.spectator = true
    civ.mySeat = null
    civ.allySeat = null
    const units = []
    const unitIds = new Set()
    for (const seat of SEATS) {
      const priv = privBySeat[seat]
      let us = []
      if (priv) us = arr(priv.units).map((u) => normalizeUnit({ ...u, seat }))
      else us = Object.values(seenBy[seat] || {}).map((u) => normalizeUnit({ ...u, seat }))
      for (const u of us) {
        const key = u.id || `${seat}:${u.pos[0]},${u.pos[1]}`
        if (unitIds.has(key)) continue
        unitIds.add(key)
        units.push(u)
      }
    }
    civ.units = units
    civ.players = SEATS.map((seat) => {
      const priv = privBySeat[seat]
      const cap = civ.capitals.find((c) => c.seat === seat) || null
      const seatUnits = civ.units.filter((u) => u.seat === seat)
      if (priv) {
        return buildPlayer(seat, {
          seat,
          team: seatTeam(civ, seat),
          food: priv.food,
          ore: priv.ore,
          kills: priv.kills,
          capital: priv.capital || (cap ? { ...cap, seat } : null),
          objective: priv.objective || null,
          units: priv.units || [],
        }, civ.nodes, cap, seatUnits, civ)
      }
      return buildPlayer(seat, null, civ.nodes, cap, seatUnits, civ)
    })
  }
  const acts = arr(turn && turn.actions)
  const meaningful = acts.filter((r) => r && r.action && typeof r.action === 'object' && r.action.action && !['STAY'].includes(r.action.action))
  if (meaningful.length) {
    const last = meaningful[meaningful.length - 1]
    const s = clampSeat(last.seat, 0)
    civ.lastAction = `${s + 1} 号位：${actionLabel(last.action.action)}`
  }
  return civ
}

// ---------------------------------------------------------------- labels
function actionLabel(raw) {
  if (raw == null) return ''
  const s = String(raw)
  if (s === 'END') return '结束行动'
  if (s === 'STAY') return '待机'
  if (s === 'FORTIFY') return '修筑城防'
  const parts = s.split(':')
  if (parts[0] === 'MOVE' && parts.length >= 3) return `${parts[1]} 移动至 (${parts[2].replace(',', ', ')})`
  if (parts[0] === 'ATTACK' && parts.length >= 3) {
    if (parts[2] === 'CAPITAL') {
      const seatNo = parts.length >= 4 ? clampSeat(parts[3], 0) : 0
      return `${parts[1]} 攻打 ${seatNo + 1} 号位首都`
    }
    return `${parts[1]} 攻击 ${parts[2]}`
  }
  if (parts[0] === 'RECRUIT' && parts.length >= 2) return `在 (${parts[1].replace(',', ', ')}) 招募勇士`
  if (parts[0] === 'FORGE' && parts.length >= 2) return `${parts[1]} 锻造（攻击 +1）`
  return s
}

export const labels = {
  score: '文明分',
  action: actionLabel,
  event: (raw) => raw,
}

export const adapt = {
  live(raw, ctx) {
    const f = raw && typeof raw === 'object' ? raw : {}
    // 观众全局帧（spectator=true，4 座全量 players）否则是各座的遮蔽帧（带 private / you 座位号）
    const looksGlobal =
      f.spectator === true ||
      (Array.isArray(f.players) && f.players.length >= 4 && f.players.some((p) => p && p.seed == null && (p.food != null || p.objective || p.units)))
    const hasBoard = !!f.map || f.width != null || f.height != null || f.size != null
    if (!hasBoard) throw new Error('mini-civ-2v2: 认不出的实时帧')
    const civ = looksGlobal ? normalizeGlobal(f) : normalizePlayerFrame(f)
    return {
      size: civ.cols,
      tick: civ.tick,
      players: [],
      food: [],
      extra: { civ },
    }
  },
  replay(rawTurn, ctx) {
    if (!rawTurn || typeof rawTurn !== 'object') throw new Error('mini-civ-2v2: 空回放帧')
    const civ = normalizeReplayTurn(rawTurn)
    return {
      size: civ.cols,
      tick: civ.tick,
      players: [],
      food: [],
      extra: { civ },
    }
  },
}

// ---------------------------------------------------------------- 帧间差量 → 动作反馈
function emptyFeedback() {
  return { fx: [], banners: [], deltas: [{}, {}, {}, {}], shake: false }
}

function diffFeedback(prev, cur) {
  const out = emptyFeedback()
  if (!prev || !cur) return out
  const pt = num(prev.tick, -1)
  const ct = num(cur.tick, -1)
  if (ct >= 0 && pt >= 0 && ct <= pt) return out // 回放回退或重复帧：不重播特效

  // 资源/击杀变化（用于面板数字脉冲 + 占领飘字）
  for (const seat of SEATS) {
    const a = prev.players && prev.players[seat]
    const b = cur.players && cur.players[seat]
    if (!a || !b || a.known === false || b.known === false) continue
    const d = {}
    if (a.food != null && b.food != null && b.food !== a.food) d.food = b.food - a.food
    if (a.ore != null && b.ore != null && b.ore !== a.ore) d.ore = b.ore - a.ore
    if (a.kills != null && b.kills != null && b.kills !== a.kills) d.kills = b.kills - a.kills
    out.deltas[seat] = d
  }

  // 资源点易手（先算，方便跳过同一格的“移动到占领点”特效叠加）
  const captureCells = new Set()
  for (const nd of cur.nodes || []) {
    const pn =
      (prev.nodes || []).find((n) => n.id && n.id === nd.id) ||
      (prev.nodes || []).find((n) => n.pos[0] === nd.pos[0] && n.pos[1] === nd.pos[1])
    if (!pn || pn.owner === nd.owner || nd.owner == null) continue
    const key = `${nd.pos[0]},${nd.pos[1]}`
    captureCells.add(key)
    const seatDelta = out.deltas[nd.owner] || {}
    const gain = nd.type === 'mine' ? seatDelta.ore : seatDelta.food
    const gainTxt = gain > 0 ? ` +${gain}${nd.type === 'mine' ? '矿' : '粮'}` : ''
    out.fx.push({
      type: 'capture',
      pos: nd.pos,
      seat: nd.owner,
      text: `占领${nd.type === 'mine' ? '矿场' : '农田'}${gainTxt}`,
    })
  }

  // 单位增减、受损、移动、锻造
  const ownSeat = cur.spectator ? -1 : cur.mySeat
  const myTeam = ownSeat != null && ownSeat >= 0 ? seatTeam(cur, ownSeat) : null
  const friendly = (s) => cur.spectator || (myTeam !== null && seatTeam(cur, s) === myTeam)
  const prevUnits = new Map((prev.units || []).map((u) => [u.id, u]))
  const curUnits = new Map((cur.units || []).map((u) => [u.id, u]))
  for (const [id, pu] of prevUnits) {
    const cu = curUnits.get(id)
    if (!cu) {
      // 非观战帧里，敌方单位可能只是离开视野，不当成阵亡
      if (!cur.spectator && !friendly(pu.seat)) continue
      out.fx.push({ type: 'ko', pos: pu.pos, seat: pu.seat })
      continue
    }
    if (cu.hp < pu.hp) {
      out.fx.push({ type: 'hit', pos: cu.pos, seat: cu.seat, dmg: pu.hp - cu.hp })
    }
    if (cu.pos[0] !== pu.pos[0] || cu.pos[1] !== pu.pos[1]) {
      if (!captureCells.has(`${cu.pos[0]},${cu.pos[1]}`)) {
        out.fx.push({ type: 'move', pos: cu.pos, from: pu.pos, seat: cu.seat })
      }
    }
    if (cu.atk > pu.atk || cu.forges > pu.forges) {
      out.fx.push({ type: 'forge', pos: cu.pos, seat: cu.seat, gain: Math.max(1, cu.atk - pu.atk) })
    }
  }
  for (const [id, cu] of curUnits) {
    if (prevUnits.has(id)) continue
    if (!cur.spectator && !friendly(cu.seat)) continue // 敌人进入视野不等于新招募
    out.fx.push({ type: 'recruit', pos: cu.pos, seat: cu.seat })
  }

  // 首都受损 / 城防提升
  for (const cap of cur.capitals || []) {
    const pc = (prev.capitals || []).find((c) => c.seat === cap.seat)
    if (!pc) continue
    if (cap.hp < pc.hp) {
      out.fx.push({
        type: 'capitalHit',
        pos: cap.pos,
        seat: cap.seat,
        dmg: pc.hp - cap.hp,
        fallen: cap.hp <= 0,
      })
      out.shake = true
    }
    if (cap.fortify_count > pc.fortify_count) {
      out.fx.push({
        type: 'fortify',
        pos: cap.pos,
        seat: cap.seat,
        gain: cap.fortify_count - pc.fortify_count,
      })
    }
  }

  // 公共事件翻牌横幅优先，密令达成横幅排队紧随
  const pe = prev.event
  const ce = cur.event
  if (ce && ce.id && (!pe || pe.id !== ce.id)) {
    out.banners.push({
      kind: 'event',
      id: ce.id,
      title: ce.name || EVENT_SHORT[ce.id] || '公共事件',
      desc: ce.desc || EVENT_DESC[ce.id] || '公共事件生效',
      round: cur.round,
    })
  }
  for (const seat of SEATS) {
    const po = prev.players && prev.players[seat] && prev.players[seat].objective
    const co = cur.players && cur.players[seat] && cur.players[seat].objective
    if (co && co.done && (!po || !po.done)) {
      out.banners.push({
        kind: 'objective',
        id: co.id,
        seat,
        title: `${OBJECTIVE_SHORT[co.id] || '密令'}达成`,
        desc: co.desc || '密令目标完成',
      })
    }
  }
  return out
}

// ---------------------------------------------------------------- SVG 2.5D
function spr(href, w, h, x, y, extra) {
  return `<image href="${ASSET}${href}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" preserveAspectRatio="xMidYMid meet" ${extra || ''}/>`
}

function hpBar(x, y, w, h, hp, max, color, bg) {
  const pct = Math.max(0, Math.min(1, max > 0 ? hp / max : 0))
  return (
    `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="${(h / 2).toFixed(1)}" fill="${bg || 'rgba(6,11,9,.86)'}" stroke="rgba(255,255,255,.16)" stroke-width="0.7"/>` +
    (pct > 0
      ? `<rect x="${(x + 0.8).toFixed(1)}" y="${(y + 0.8).toFixed(1)}" width="${Math.max(0.1, (w - 1.6) * pct).toFixed(1)}" height="${Math.max(0.2, h - 1.6).toFixed(1)}" rx="${(h / 2 - 0.8).toFixed(1)}" fill="${color}"/>`
      : '')
  )
}

function buildFxSvg(civ, effects) {
  if (!effects || !effects.length) return ''
  const proj = makeProj(civ.cols, civ.rows)
  const P = proj.p
  const groups = []
  const scaleAt = (p) =>
    0.82 + 0.3 * Math.max(0, Math.min(1, (p.y - BOARD.topY) / (BOARD.botY - BOARD.topY)))
  const wrap = (p, inner, cls) =>
    `<g transform="translate(${p.x.toFixed(1)} ${p.y.toFixed(1)}) scale(${scaleAt(p).toFixed(2)})" class="mc-fx${cls ? ` ${cls}` : ''}" pointer-events="none">${inner}</g>`
  const txt = (x, y, str, cls, fill, size) =>
    `<text x="${x}" y="${y}" text-anchor="middle" font-size="${size || 18}" class="mc-fx-float ${cls || 'danger'}" style="fill:${fill || '#ffe2d4'}">${esc(str)}</text>`

  for (const e of effects) {
    const p = P(e.pos[0] + 0.5, e.pos[1] + 0.62)
    const col = seatColor(civ, e.seat)
    if (e.type === 'hit') {
      let inner = `<g transform="translate(0 -40)">`
      inner += `<image class="mc-fx-slash" href="${ASSET}fx/fx-slash.svg" x="-66" y="-66" width="132" height="132"/>`
      inner += `<image class="mc-fx-impact" href="${ASSET}fx/fx-impact.svg" x="-54" y="-54" width="108" height="108"/>`
      inner += `</g>`
      inner += txt(0, -58, `-${e.dmg}`, 'danger', '#ffe2d4', 22)
      groups.push(wrap(p, inner))
    } else if (e.type === 'capitalHit') {
      let inner = `<g transform="translate(0 -52)">`
      inner += `<image class="mc-fx-slash" href="${ASSET}fx/fx-slash.svg" x="-80" y="-80" width="160" height="160"/>`
      inner += `<image class="mc-fx-impact" href="${ASSET}fx/fx-impact.svg" x="-68" y="-68" width="136" height="136"/>`
      inner += `</g>`
      inner += txt(0, -96, `-${e.dmg}`, 'danger', '#ffe2d4', 24)
      if (e.fallen) inner += txt(0, -122, '首都陷落', 'danger', '#ffd0b8', 15)
      groups.push(wrap(p, inner))
    } else if (e.type === 'ko') {
      let inner = `<image class="mc-fx-smoke" href="${ASSET}fx/fx-smoke.svg" x="-58" y="-92" width="116" height="116"/>`
      inner += txt(0, -58, '阵亡', 'danger', '#ffe0d2', 17)
      groups.push(wrap(p, inner))
    } else if (e.type === 'recruit') {
      let inner = `<ellipse class="mc-fx-base" cx="0" cy="0" rx="26" ry="8.5" fill="none" stroke="${col.main}" stroke-width="2.2"/>`
      inner += `<g transform="translate(0 -40)"><image class="mc-fx-ring" href="${ASSET}fx/fx-ring.svg" x="-44" y="-44" width="88" height="88"/></g>`
      inner += txt(0, -66, '新兵入伍', 'good', col.soft, 15)
      groups.push(wrap(p, inner))
    } else if (e.type === 'forge') {
      let inner = `<g transform="translate(0 -38)"><image class="mc-fx-sparks" href="${ASSET}fx/fx-sparks.svg" x="-56" y="-56" width="112" height="112"/></g>`
      inner += txt(0, -62, `锻造 攻+${e.gain}`, 'good', '#ffe6a3', 16)
      groups.push(wrap(p, inner))
    } else if (e.type === 'fortify') {
      let inner = `<g transform="translate(0 -48)"><image class="mc-fx-shield" href="${ASSET}fx/fx-shield.svg" x="-56" y="-56" width="112" height="112"/></g>`
      inner += txt(0, -74, `城防 +${e.gain}`, 'good', '#c9edfa', 16)
      groups.push(wrap(p, inner))
    } else if (e.type === 'capture') {
      let inner = `<ellipse class="mc-fx-base" cx="0" cy="0" rx="30" ry="10" fill="${col.main}" fill-opacity="0.16" stroke="${col.main}" stroke-width="2.2"/>`
      inner += `<g transform="translate(0 -28)"><image class="mc-fx-ring" href="${ASSET}fx/fx-ring.svg" x="-50" y="-50" width="100" height="100"/></g>`
      inner += txt(0, -58, e.text || '占领', 'good', col.soft, 12.5)
      groups.push(wrap(p, inner))
    } else if (e.type === 'move') {
      const fp = P(e.from[0] + 0.5, e.from[1] + 0.62)
      groups.push(wrap(fp, `<image class="mc-fx-smoke" href="${ASSET}fx/fx-smoke.svg" x="-30" y="-36" width="60" height="60" opacity="0.75"/>`))
      let inner = `<ellipse class="mc-fx-base" cx="0" cy="0" rx="22" ry="7.5" fill="none" stroke="${col.main}" stroke-width="1.8"/>`
      inner += txt(0, -34, '移动', 'subtle', '#efe8d4', 12)
      groups.push(wrap(p, inner))
    }
  }
  return `<g class="mc-fx-layer" pointer-events="none">${groups.join('')}</g>`
}

function buildBoardSvg(civ, selected, effects) {
  const W = civ.cols || DEFAULT_COLS
  const H = civ.rows || DEFAULT_ROWS
  const proj = makeProj(W, H)
  const P = proj.p
  const A = P(0, 0)
  const B = P(W, 0)
  const C = P(W, H)
  const D = P(0, H)
  const poly = (pts) => pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
  const map = civ.map
  const nodesByCell = new Map()
  for (const nd of civ.nodes) nodesByCell.set(`${nd.pos[0]},${nd.pos[1]}`, nd)
  const capByCell = new Map()
  for (const cp of civ.capitals) capByCell.set(`${cp.pos[0]},${cp.pos[1]}`, cp)
  const thick = 19

  const defs =
    `<defs>` +
    `<linearGradient id="mcBoardTop" x1="0" y1="0" x2="0" y2="1">` +
      `<stop offset="0" stop-color="#263f32"/><stop offset="0.5" stop-color="#1a2d24"/><stop offset="1" stop-color="#0f1b15"/>` +
    `</linearGradient>` +
    `<linearGradient id="mcBoardSide" x1="0" y1="0" x2="0" y2="1">` +
      `<stop offset="0" stop-color="#6d552f"/><stop offset="0.45" stop-color="#3c2f1a"/><stop offset="1" stop-color="#17110a"/>` +
    `</linearGradient>` +
    `<linearGradient id="mcRim" x1="0" y1="0" x2="1" y2="0">` +
      `<stop offset="0" stop-color="#8b6a34"/><stop offset="0.5" stop-color="#f0d184"/><stop offset="1" stop-color="#8b6a34"/>` +
    `</linearGradient>` +
    `<radialGradient id="mcShadow" cx="50%" cy="50%" r="50%">` +
      `<stop offset="0" stop-color="#000" stop-opacity="0.62"/><stop offset="0.6" stop-color="#000" stop-opacity="0.35"/><stop offset="1" stop-color="#000" stop-opacity="0"/>` +
    `</radialGradient>` +
    `<radialGradient id="mcAmbient" cx="50%" cy="48%" r="55%">` +
      `<stop offset="0" stop-color="#d9a441" stop-opacity="0.12"/><stop offset="0.6" stop-color="#3f7a5b" stop-opacity="0.08"/><stop offset="1" stop-color="#000" stop-opacity="0"/>` +
    `</radialGradient>` +
    `<filter id="mcBlurBig" x="-30%" y="-50%" width="160%" height="200%"><feGaussianBlur stdDeviation="16"/></filter>` +
    `<filter id="mcGlow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3"/></filter>` +
    `<pattern id="mcPlain" patternUnits="userSpaceOnUse" width="96" height="96">` +
      spr('tiles/tile-plain.svg', 96, 96, 0, 0, 'preserveAspectRatio="none"') +
    `</pattern>` +
    `</defs>`

  const parts = []
  parts.push(defs)
  // ambient glow behind the board
  parts.push(`<ellipse cx="${CX}" cy="${(A.y + C.y) / 2 + 18}" rx="520" ry="250" fill="url(#mcAmbient)" pointer-events="none"/>`)
  // drop shadow
  parts.push(`<polygon points="${poly([D, C, { x: C.x + 8, y: C.y + 38 }, { x: D.x - 8, y: D.y + 38 }])}" fill="#000" opacity="0.6" filter="url(#mcBlurBig)" pointer-events="none"/>`)

  // board slab thickness
  parts.push(`<g pointer-events="none">`)
  parts.push(`<polygon points="${poly([A, D, { x: D.x, y: D.y + thick }, { x: A.x, y: A.y + thick }])}" fill="#1e160d"/>`)
  parts.push(`<polygon points="${poly([B, C, { x: C.x, y: C.y + thick }, { x: B.x, y: B.y + thick }])}" fill="#241a0e"/>`)
  parts.push(`<polygon points="${poly([D, C, { x: C.x, y: C.y + thick }, { x: D.x, y: D.y + thick }])}" fill="url(#mcBoardSide)"/>`)
  parts.push(`<line x1="${D.x.toFixed(1)}" y1="${(D.y + thick).toFixed(1)}" x2="${C.x.toFixed(1)}" y2="${(C.y + thick).toFixed(1)}" stroke="#0b0905" stroke-width="2"/>`)
  parts.push(`<line x1="${D.x.toFixed(1)}" y1="${(D.y + 1).toFixed(1)}" x2="${C.x.toFixed(1)}" y2="${(C.y + 1).toFixed(1)}" stroke="#e2be6c" stroke-opacity="0.55" stroke-width="1.2"/>`)
  // side gold studs
  for (let i = 1; i < W; i++) {
    const x = D.x + ((C.x - D.x) * i) / W
    const y = D.y + 9
    parts.push(`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="1.8" fill="#d9a441" opacity="0.55"/>`)
  }
  parts.push(`</g>`)

  // top surface
  parts.push(`<polygon points="${poly([A, B, C, D])}" fill="url(#mcBoardTop)" stroke="url(#mcRim)" stroke-width="2.4"/>`)

  // cells
  const cellParts = []
  const hits = []
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const p00 = P(x, y)
      const p10 = P(x + 1, y)
      const p11 = P(x + 1, y + 1)
      const p01 = P(x, y + 1)
      const pts = poly([p00, p10, p11, p01])
      const ch = (map[y] && map[y][x]) || '.'
      const terrain = ch === 'f' ? 'forest' : ch === '^' ? 'mountain' : 'plain'
      let fill = 'url(#mcPlain)'
      if (terrain === 'forest') fill = '#13251c'
      else if (terrain === 'mountain') fill = '#1e2826'
      cellParts.push(`<polygon points="${pts}" fill="${fill}" stroke="#345644" stroke-opacity="0.55" stroke-width="0.8"/>`)
      if ((x + y) % 2 === 1) cellParts.push(`<polygon points="${pts}" fill="#000" fill-opacity="0.045"/>`)
      const nd = nodesByCell.get(`${x},${y}`)
      if (nd && nd.owner !== null) {
        const col = seatColor(civ, nd.owner)
        cellParts.push(`<polygon points="${pts}" fill="${col.main}" fill-opacity="0.13" stroke="${col.main}" stroke-opacity="0.5" stroke-width="1"/>`)
      }
    }
  }
  parts.push(`<g pointer-events="none">${cellParts.join('')}</g>`)

  // selected + hover cell highlight (drawn under objects)
  if (selected && selected[0] >= 0 && selected[0] < W && selected[1] >= 0 && selected[1] < H) {
    const sx = selected[0]
    const sy = selected[1]
    const spts = poly([P(sx, sy), P(sx + 1, sy), P(sx + 1, sy + 1), P(sx, sy + 1)])
    parts.push(`<polygon points="${spts}" fill="#ffd978" fill-opacity="0.16" stroke="#ffe3a1" stroke-width="2.6" stroke-linejoin="round" pointer-events="none" filter="url(#mcGlow)" opacity="0.9"/>`)
    parts.push(`<polygon points="${spts}" fill="none" stroke="#ffe9b8" stroke-width="1.6" stroke-linejoin="round" pointer-events="none"/>`)
  }
  parts.push(`<polygon class="mc-hover" points="" fill="#ffe2a0" fill-opacity="0.12" stroke="#ffe6ad" stroke-width="2" stroke-linejoin="round" opacity="0" pointer-events="none"/>`)

  // 棋盘舆图装饰：角饰、坐标刻度、台面铭文与罗盘（纯程序化 SVG）
  const botY = D.y + thick
  const deco = []
  const bracket = (d1, d2, ex, ey) => {
    deco.push(`<path d="${d1}" fill="none" stroke="#e2be6c" stroke-opacity=".62" stroke-width="1.35" stroke-linecap="square"/>`)
    deco.push(`<path d="${d2}" fill="none" stroke="#e2be6c" stroke-opacity=".3" stroke-width=".8" stroke-linecap="square"/>`)
    deco.push(`<rect x="${(ex - 2.2).toFixed(1)}" y="${(ey - 2.2).toFixed(1)}" width="4.4" height="4.4" transform="rotate(45 ${ex.toFixed(1)} ${ey.toFixed(1)})" fill="#f2d48a" fill-opacity=".72" stroke="#6f501e" stroke-width=".6"/>`)
  }
  bracket(
    `M${(A.x - 13).toFixed(1)} ${(A.y + 6).toFixed(1)} V${(A.y - 13).toFixed(1)} H${(A.x + 18).toFixed(1)}`,
    `M${(A.x - 8).toFixed(1)} ${(A.y + 2).toFixed(1)} V${(A.y - 8).toFixed(1)} H${(A.x + 11).toFixed(1)}`,
    A.x - 13, A.y - 13,
  )
  bracket(
    `M${(B.x + 13).toFixed(1)} ${(B.y + 6).toFixed(1)} V${(B.y - 13).toFixed(1)} H${(B.x - 18).toFixed(1)}`,
    `M${(B.x + 8).toFixed(1)} ${(B.y + 2).toFixed(1)} V${(B.y - 8).toFixed(1)} H${(B.x - 11).toFixed(1)}`,
    B.x + 13, B.y - 13,
  )
  bracket(
    `M${(D.x - 13).toFixed(1)} ${(botY - 5).toFixed(1)} V${(botY + 13).toFixed(1)} H${(D.x + 22).toFixed(1)}`,
    `M${(D.x - 8).toFixed(1)} ${(botY - 2).toFixed(1)} V${(botY + 8).toFixed(1)} H${(D.x + 14).toFixed(1)}`,
    D.x - 13, botY + 13,
  )
  bracket(
    `M${(C.x + 13).toFixed(1)} ${(botY - 5).toFixed(1)} V${(botY + 13).toFixed(1)} H${(C.x - 22).toFixed(1)}`,
    `M${(C.x + 8).toFixed(1)} ${(botY - 2).toFixed(1)} V${(botY + 8).toFixed(1)} H${(C.x - 14).toFixed(1)}`,
    C.x + 13, botY + 13,
  )
  // 坐标刻度：底边字母、左边数字
  const coords = []
  const letters = 'ABCDEFGHIJKLMNOPQRST'
  for (let i = 0; i < W; i++) {
    const lx = CX + (((i + 0.5) / W) * 2 - 1) * BOARD.botHalf
    coords.push(`<text x="${lx.toFixed(1)}" y="${(botY + 15).toFixed(1)}" text-anchor="middle" font-size="6.6" font-family="'MC Mono',ui-monospace,Consolas,monospace" letter-spacing=".4" fill="#d9a441" fill-opacity=".46">${letters[i] || ''}</text>`)
  }
  for (let i = 0; i <= W; i++) {
    const tx = CX + ((i / W) * 2 - 1) * BOARD.botHalf
    coords.push(`<line x1="${tx.toFixed(1)}" y1="${(botY + 2).toFixed(1)}" x2="${tx.toFixed(1)}" y2="${(botY + 6).toFixed(1)}" stroke="#d9a441" stroke-opacity=".34" stroke-width=".8"/>`)
  }
  for (let j = 0; j < H; j++) {
    const lp = P(0, j + 0.5)
    coords.push(`<text x="${(lp.x - 14).toFixed(1)}" y="${(lp.y + 2.7).toFixed(1)}" text-anchor="middle" font-size="7.3" font-family="'MC Mono',ui-monospace,Consolas,monospace" fill="#d9a441" fill-opacity=".46">${j + 1}</text>`)
  }
  deco.push(`<g class="mc-coords">${coords.join('')}</g>`)
  // 台面侧面铭文
  deco.push(`<text x="${CX}" y="${(botY - 6.4).toFixed(1)}" text-anchor="middle" font-size="7.8" font-family="'MC Serif','Noto Serif SC','Songti SC',serif" font-weight="800" letter-spacing="4" fill="#e8c987" fill-opacity=".6">方寸舆图 · 2V2</text>`)
  // 底部罗盘
  deco.push(
    `<g class="mc-compass" transform="translate(${CX} 621)" pointer-events="none">` +
      `<circle r="15" fill="none" stroke="#d9a441" stroke-opacity=".3" stroke-width=".8"/>` +
      `<circle r="11" fill="none" stroke="#d9a441" stroke-opacity=".2" stroke-width=".5" stroke-dasharray="1.5 2.6"/>` +
      `<path d="M0 -13.5 L2.9 0 L0 13.5 L-2.9 0 Z" fill="#d9a441" fill-opacity=".45"/>` +
      `<path d="M-12 0 L0 2.7 L12 0 L0 -2.7 Z" fill="#d9a441" fill-opacity=".24"/>` +
      `<path d="M0 -13.5 L2.9 0 L0 0 Z" fill="#ffe7ad" fill-opacity=".85"/>` +
      `<path d="M0 13.5 L-2.9 0 L0 0 Z" fill="#0b120e" fill-opacity=".6"/>` +
      `<text x="0" y="-18.8" text-anchor="middle" font-size="6" font-family="'MC Mono',ui-monospace,Consolas,monospace" letter-spacing="1" fill="#e8c987" fill-opacity=".7">N</text>` +
    `</g>`,
  )
  parts.push(`<g class="mc-board-deco" pointer-events="none">${deco.join('')}</g>`)

  // standing objects, painter's sorted by base Y
  const objs = []
  const pushObj = (sortY, html) => objs.push({ sortY, html })

  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const ch = (map[y] && map[y][x]) || '.'
      const cw = proj.cellW(x, y)
      const base = P(x + 0.5, y + 0.68)
      if (ch === 'f') {
        const w = cw * 0.9
        const h = w * (78 / 96)
        const flip = hash2(x, y) > 0.5
        const sway = (hash2(x + 3, y + 1) - 0.5) * 3
        pushObj(
          base.y,
          `<g transform="translate(${base.x.toFixed(1)} ${base.y.toFixed(1)})" pointer-events="none">` +
            `<ellipse cx="3" cy="1.5" rx="${(w * 0.38).toFixed(1)}" ry="${(w * 0.12).toFixed(1)}" fill="url(#mcShadow)"/>` +
            `<g transform="translate(${sway.toFixed(1)} 0) scale(${flip ? -1 : 1} 1)" opacity="0.97">${spr('tiles/tile-forest.svg', w, h, -w / 2, -h)}</g>` +
          `</g>`,
        )
      } else if (ch === '^') {
        const w = cw * 1.02
        const h = w * (86 / 112)
        const flip = hash2(x + 5, y) > 0.5
        pushObj(
          base.y,
          `<g transform="translate(${base.x.toFixed(1)} ${base.y.toFixed(1)})" pointer-events="none">` +
            `<ellipse cx="4" cy="1" rx="${(w * 0.42).toFixed(1)}" ry="${(w * 0.13).toFixed(1)}" fill="url(#mcShadow)"/>` +
            `<g transform="scale(${flip ? -1 : 1} 1)">${spr('tiles/tile-mountain.svg', w, h, -w / 2, -h)}</g>` +
          `</g>`,
        )
      }
      const nd = nodesByCell.get(`${x},${y}`)
      if (nd) {
        const isMine = nd.type === 'mine'
        const w = cw * (isMine ? 0.78 : 0.74)
        const h = isMine ? w * (80 / 96) : w * (76 / 96)
        const col = nd.owner !== null ? seatColor(civ, nd.owner) : NEUTRAL
        const flag =
          nd.owner !== null
            ? spr(`nodes/node-flag-${seatPal(civ, nd.owner)}.svg`, w * 0.42, w * 0.42 * (44 / 28), w * 0.24, -h * 0.82)
            : ''
        const ownerTxt = nd.owner !== null ? `${col.name}${SEAT_GLYPH[nd.owner] || nd.owner + 1}` : '中立'
        pushObj(
          base.y + 1.5,
          `<g transform="translate(${base.x.toFixed(1)} ${base.y.toFixed(1)})" pointer-events="none">` +
            `<ellipse cx="3" cy="1.5" rx="${(w * 0.44).toFixed(1)}" ry="${(w * 0.14).toFixed(1)}" fill="url(#mcShadow)"/>` +
            spr(isMine ? 'nodes/node-mine.svg' : 'nodes/node-farm.svg', w, h, -w / 2, -h) +
            flag +
            `<title>${isMine ? '矿场' : '农田'} · ${ownerTxt}</title>` +
          `</g>`,
        )
      }
    }
  }

  // capitals（4 座；城郭按队伍配色，座位号章区分同队两座）
  for (const cap of civ.capitals) {
    const cw = proj.cellW(cap.pos[0], cap.pos[1])
    const base = P(cap.pos[0] + 0.5, cap.pos[1] + 0.68)
    const w = cw * 1.12
    const h = w * (132 / 120)
    const pal = seatPal(civ, cap.seat)
    const col = TEAM[pal]
    const ratio = cap.max_hp > 0 ? Math.max(0, Math.min(1, cap.hp / cap.max_hp)) : 0
    const ruined = cap.hp <= 0
    const crit = !ruined && ratio <= 0.34
    const hurt = !ruined && ratio <= 0.67
    const hpCol = ruined ? '#62665d' : crit ? '#e26a4d' : hurt ? '#eda24e' : col.main
    const bw = Math.max(56, w * 0.86)
    const by = -h - 15
    let g = `<g transform="translate(${base.x.toFixed(1)} ${base.y.toFixed(1)})" pointer-events="none">`
    g += `<ellipse cx="4" cy="3" rx="${(w * 0.5).toFixed(1)}" ry="${(w * 0.15).toFixed(1)}" fill="url(#mcShadow)"/>`
    if (ruined) {
      g += spr('capitals/capital-ruin.svg', w, h, -w / 2, -h)
    } else {
      if (cap.fortify_count > 0) {
        const fw = w * 1.08
        const fh = fw * (96 / 140)
        g += `<g opacity="0.95">${spr('capitals/capital-fort.svg', fw, fh, -fw / 2, -fh * 0.6875 + 2)}</g>`
      }
      g += spr(`capitals/capital-${pal}.svg`, w, h, -w / 2, -h, `class="mc-cap-img${crit ? ' is-crit' : hurt ? ' is-hurt' : ''}"`)
      if (hurt) g += spr(`capitals/capital-damage-${crit ? 2 : 1}.svg`, w, h, -w / 2, -h, 'class="mc-cap-dmg"')
    }
    g += hpBar(-bw / 2, by, bw, 5.2, cap.hp, cap.max_hp, hpCol)
    g += `<rect x="${(-bw / 2 - 1).toFixed(1)}" y="${(by - 14).toFixed(1)}" width="${(bw + 2).toFixed(1)}" height="12.5" rx="4" fill="rgba(8,13,11,.88)" stroke="${ruined ? 'rgba(160,160,148,.4)' : col.border}" stroke-width="0.7"/>`
    const tag = SEAT_GLYPH[cap.seat] || `${cap.seat + 1}`
    const capLabel = ruined
      ? `${tag}首都陷落`
      : `${tag}首都 ${cap.hp}/${cap.max_hp}${cap.fortify_count > 0 ? ` 防${cap.fortify_count}` : ''}`
    g += `<text x="0" y="${(by - 4.5).toFixed(1)}" text-anchor="middle" font-size="8.6" font-weight="700" font-family="'MC Mono',ui-monospace,Consolas,monospace" fill="${ruined ? '#c9c3b2' : col.soft}">${esc(capLabel)}</text>`
    g += `</g>`
    pushObj(base.y + 2, g)
  }

  // units
  for (const u of civ.units) {
    const cw = proj.cellW(u.pos[0], u.pos[1])
    const base = P(u.pos[0] + 0.5, u.pos[1] + 0.66)
    const w = cw * 0.56
    const h = w * (108 / 72)
    const pal = seatPal(civ, u.seat)
    const col = TEAM[pal]
    const spent = u.moved || u.attacked
    const bw = Math.max(26, w * 0.92)
    const by = -h - 8
    let g = `<g transform="translate(${base.x.toFixed(1)} ${base.y.toFixed(1)})" pointer-events="none" opacity="${spent ? 0.78 : 1}">`
    g += `<ellipse cx="2" cy="1.5" rx="${(w * 0.42).toFixed(1)}" ry="${(w * 0.14).toFixed(1)}" fill="url(#mcShadow)"/>`
    if (u.fresh) {
      g += `<ellipse cx="0" cy="0" rx="${(w * 0.36).toFixed(1)}" ry="${(w * 0.125).toFixed(1)}" fill="none" stroke="${col.soft}" stroke-width="1.1" stroke-dasharray="3 2.6" opacity="0.85"/>`
    }
    g += spr(`units/unit-warrior-${pal}.svg`, w, h, -w / 2, -h)
    // seat chip（同队两座靠座位号区分）
    g += `<g transform="translate(${(-bw / 2 - 3).toFixed(1)} ${(by - 1).toFixed(1)})"><circle r="6.4" fill="rgba(9,15,12,.94)" stroke="${col.main}" stroke-width="0.9"/><text x="0" y="2.6" text-anchor="middle" font-size="7.6" font-weight="800" font-family="'MC Mono',ui-monospace,Consolas,monospace" fill="${col.soft}">${u.seat + 1}</text></g>`
    g += hpBar(-bw / 2, by, bw, 4.4, u.hp, u.maxHp, col.main)
    // attack badge
    g += `<circle cx="${(bw / 2 + 3).toFixed(1)}" cy="${(by - 1).toFixed(1)}" r="7" fill="rgba(9,15,12,.94)" stroke="${col.main}" stroke-width="1"/>`
    g += `<text x="${(bw / 2 + 3).toFixed(1)}" y="${(by + 2).toFixed(1)}" text-anchor="middle" font-size="8.2" font-weight="800" font-family="'MC Mono',ui-monospace,Consolas,monospace" fill="${col.soft}">${u.atk}</text>`
    // forge pips
    if (u.forges > 0) {
      for (let i = 0; i < u.forges; i++) {
        const px = -bw / 2 + 3 + i * 6
        g += `<path d="M${px.toFixed(1)} ${(by - 4.5).toFixed(1)}l2.6 2.6-2.6 2.6-2.6-2.6z" fill="#ffd978" stroke="#5b3b15" stroke-width="0.5"/>`
      }
    }
    g += `</g>`
    pushObj(base.y + 3, g)
  }

  // 队长旗标：每座首都上方标出「同队」小旗？保持简洁，不加。
  objs.sort((a, b) => a.sortY - b.sortY)
  parts.push(`<g class="mc-objects">${objs.map((o) => o.html).join('')}</g>`)

  // transparent hit layer on top, so every cell is clickable
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const pts = poly([P(x, y), P(x + 1, y), P(x + 1, y + 1), P(x, y + 1)])
      hits.push(`<polygon points="${pts}" fill="rgba(0,0,0,0)" data-cell="${x},${y}" style="cursor:pointer"><title>(${x}, ${y})</title></polygon>`)
    }
  }
  parts.push(`<g class="mc-hit">${hits.join('')}</g>`)
  parts.push(buildFxSvg(civ, effects))
  return parts.join('')
}

// ---------------------------------------------------------------- HTML fragments
function ico(name, size) {
  const s = size || 13
  return `<span class="mc-ico" style="width:${s}px;height:${s}px;-webkit-mask-image:url('${ASSET}icons/${name}.svg');mask-image:url('${ASSET}icons/${name}.svg')"></span>`
}
function fmtVal(v) {
  return v == null ? '—' : String(v)
}
function htmlBar(hp, max, color) {
  const pct = Math.max(0, Math.min(100, max > 0 ? (hp / max) * 100 : 0))
  return `<div class="mc-bar"><i style="width:${pct.toFixed(1)}%;background:${color}"></i></div>`
}

function playerPanelHtml(civ, seat, ctx, delta) {
  const p = civ.players[seat] || { seat, known: false, food: null, ore: null, kills: null, units: [], objective: null, capital: null, farmCount: null, mineCount: null }
  const d = delta || {}
  const pal = seatPal(civ, seat)
  const col = TEAM[pal]
  const tName = teamLabel(pal)
  const active = civ.activeSeat === seat && !civ.finished
  const seatName = ctx && ctx.seatNames && ctx.seatNames[seat] ? ctx.seatNames[seat] : `${SEAT_GLYPH[seat]} ${seat + 1} 号位`
  const cap = p.capital || (civ.capitals.find((c) => c.seat === seat)) || null
  const hp = cap ? cap.hp : 0
  const maxHp = cap ? cap.max_hp : 10
  const fort = cap ? cap.fortify_count : 0
  const fortMax = cap ? cap.fortify_max : 3
  const obj = p.objective
  const isAlly = !civ.spectator && civ.allySeat === seat
  const isMe = !civ.spectator && civ.mySeat === seat
  const relation = civ.spectator ? '' : isMe ? '我方' : isAlly ? '队友' : '对手'
  const hiddenObj = !obj
  const objTitle = obj ? OBJECTIVE_SHORT[obj.id] || '密令' : '密令'
  const objLine = obj
    ? `${obj.done ? '已达成' : '进行中'} · ${esc(obj.desc || obj.id)}`
    : p.known === false
      ? '对手密令未公开'
      : isAlly
        ? '队友密令未公开'
        : '密令未知'
  const unitsN = (p.units || []).length
  const farms = p.farmCount != null ? p.farmCount : null
  const mines = p.mineCount != null ? p.mineCount : null
  const crest = `${ASSET}crests/crest-${pal}.svg`
  const statCls = (k) => (d[k] > 0 ? ' is-up' : d[k] < 0 ? ' is-down' : '')
  const statDelta = (k) =>
    d[k] ? `<span class="mc-stat-delta">${d[k] > 0 ? '+' : ''}${d[k]}</span>` : ''

  const intentText = p.intent || ''
  const intentBox = civ.spectator
    ? `<div class="mc-intent-box" title="${esc(intentText || '尚未透露意图')}">` +
        `<span class="mc-intent-k">意图</span>` +
        `<span class="mc-intent-v${intentText ? '' : ' is-empty'}">${esc(intentText || '尚未透露')}</span>` +
      `</div>`
    : ''
  const capText = cap ? (hp <= 0 ? '已陷落' : `${hp}/${maxHp}`) : '—/—'
  const subParts = [`${tName}队`]
  if (relation) subParts.push(relation)
  if (active) subParts.push('行动中')
  return (
    `<div class="mc-panel mc-panel-${seat} mc-team-${pal}${active ? ' is-active' : ''}${p.known === false ? ' is-hidden-info' : ''}${isAlly ? ' is-ally' : ''}" style="--seat:${col.main};--seat-soft:${col.soft};--seat-border:${col.border}">` +
      `<div class="mc-panel-head">` +
        `<span class="mc-crest-wrap"><img class="mc-crest" src="${crest}" alt="" draggable="false"/><i class="mc-seat-chip">${seat + 1}</i></span>` +
        `<div class="mc-panel-name"><strong>${esc(seatName)}</strong><span>${esc(subParts.join(' · '))}</span></div>` +
        (active ? `<span class="mc-turn-dot" title="当前行动方"></span>` : '') +
      `</div>` +
      `<div class="mc-stats">` +
        `<div class="mc-stat${statCls('food')}"><span class="mc-stat-k">${ico('icon-food', 13)}粮</span><b>${fmtVal(p.food)}</b>${statDelta('food')}</div>` +
        `<div class="mc-stat${statCls('ore')}"><span class="mc-stat-k">${ico('icon-ore', 13)}矿</span><b>${fmtVal(p.ore)}</b>${statDelta('ore')}</div>` +
        `<div class="mc-stat${statCls('kills')}"><span class="mc-stat-k">${ico('icon-kill', 13)}击杀</span><b>${fmtVal(p.kills)}</b>${statDelta('kills')}</div>` +
      `</div>` +
      `<div class="mc-cap-box">` +
        `<div class="mc-row"><span class="mc-row-k">首都 ${SEAT_GLYPH[seat]}</span><span class="mc-row-v${hp <= 0 ? ' is-fallen' : ''}">${capText}</span></div>` +
        htmlBar(hp, maxHp, col.main) +
        `<div class="mc-fort-row">${ico('icon-fortify', 12)}<span>城防</span><div class="mc-pips">${Array.from({ length: Math.max(fortMax, fort) }, (_, i) => `<i class="${i < fort ? 'on' : ''}"></i>`).join('')}</div><span class="mc-fort-n">${fort}/${fortMax}</span></div>` +
      `</div>` +
      `<div class="mc-obj-box${obj && obj.done ? ' is-done' : ''}">` +
        `<img class="mc-obj-card${hiddenObj ? ' is-back' : ''}${obj && obj.done ? ' is-done' : ''}" src="${objectiveCardUrl(obj && obj.id)}" alt="" draggable="false"/>` +
        `<div class="mc-obj-main">` +
          `<div class="mc-row"><span class="mc-row-k">${ico('icon-objective', 12)}${objTitle}</span>${obj ? `<span class="mc-badge${obj.done ? ' done' : ''}">${obj.done ? '达成' : '密令'}</span>` : `<span class="mc-badge">未公开</span>`}</div>` +
          `<div class="mc-obj-desc">${esc(objLine)}</div>` +
        `</div>` +
      `</div>` +
      intentBox +
      `<div class="mc-mini-row">` +
        `<span>${ico('icon-recruit', 12)}勇士 ${unitsN}</span>` +
        `<span>${ico('icon-food', 12)}农田 ${fmtVal(farms)}</span>` +
        `<span>${ico('icon-ore', 12)}矿场 ${fmtVal(mines)}</span>` +
      `</div>` +
    `</div>`
  )
}

function topbarHtml(civ, ctx) {
  const segs = []
  for (let i = 1; i <= civ.maxRounds; i++) {
    const cls = i < civ.round ? 'past' : i === civ.round ? 'now' : ''
    segs.push(`<i class="${cls}" title="第 ${i} 回合"></i>`)
  }
  const activePal = seatPal(civ, civ.activeSeat)
  const activeCol = TEAM[activePal]
  const apPips = Array.from({ length: civ.maxAp }, (_, i) => `<i class="${i < civ.ap ? 'on' : ''}"></i>`).join('')
  const eventPill = civ.event
    ? `<span class="mc-event-pill" title="${esc(civ.event.desc || '本回合公共事件')}"><img src="${eventCardUrl(civ.event.id)}" alt="" draggable="false"/>${esc(civ.event.name)}</span>`
    : `<span class="mc-event-pill muted">常局</span>`
  const activeName = (ctx && ctx.seatNames && ctx.seatNames[civ.activeSeat]) || `${SEAT_GLYPH[civ.activeSeat]} ${civ.activeSeat + 1} 号位`
  const status = civ.finished
    ? `<span class="mc-status done">已终局</span>`
    : `<span class="mc-status" style="--seat:${activeCol.main}"><i></i>${esc(activeName)}行动</span>`
  return (
    `<div class="mc-brand">` +
      `<div class="mc-brand-mark">方</div>` +
      `<div class="mc-brand-text"><strong>方寸文明</strong><span>MINI-CIV · 2V2</span></div>` +
    `</div>` +
    `<div class="mc-round-wrap">` +
      `<div class="mc-round-title"><span>第 <b>${civ.round}</b> / ${civ.maxRounds} 回合</span><span class="mc-ap">${ico('icon-ap', 12)}<em>AP</em>${apPips}</span></div>` +
      `<div class="mc-round-track">${segs.join('')}</div>` +
    `</div>` +
    `<div class="mc-top-right">${status}${eventPill}</div>`
  )
}

function cellInfoHtml(civ, selected) {
  if (!selected) {
    return (
      `<div class="mc-inspect-title">${ico('icon-vision', 13)}盘面图例</div>` +
      `<div class="mc-legend"><span><i class="lg f"></i>森林 · 受击 -1</span><span><i class="lg m"></i>山 · 不可通行</span><span><i class="lg n"></i>农田 / 矿场</span><span><i class="lg c"></i>首都 · 拆即胜</span></div>` +
      `<div class="mc-inspect-hint">18×9 双路镜像：左右各一张 9×9，①② 鎏金 / ③④ 青岚；点击任意格子查看单位、资源与归属</div>`
    )
  }
  const [x, y] = selected
  const C = civ.cols || DEFAULT_COLS
  const R = civ.rows || DEFAULT_ROWS
  if (x < 0 || y < 0 || x >= C || y >= R) return ''
  const ch = (civ.map[y] && civ.map[y][x]) || '.'
  const terrain = ch === 'f' ? 'forest' : ch === '^' ? 'mountain' : 'plain'
  const node = civ.nodes.find((nd) => nd.pos[0] === x && nd.pos[1] === y)
  const cap = civ.capitals.find((cp) => cp.pos[0] === x && cp.pos[1] === y)
  const units = civ.units.filter((u) => u.pos[0] === x && u.pos[1] === y)
  let html = `<div class="mc-inspect-title">${ico('icon-round', 13)}格 (${x}, ${y}) <span class="mc-terrain-tag">${TERRAIN_LABEL[terrain]}</span></div>`
  if (node) {
    const owner = node.owner !== null ? seatColor(civ, node.owner) : NEUTRAL
    const ownerName = node.owner !== null ? `${owner.name}${SEAT_GLYPH[node.owner] || node.owner + 1}` : '中立'
    html += `<div class="mc-kv"><span>${node.type === 'mine' ? '矿场' : '农田'}</span><b style="color:${owner.soft}">${esc(ownerName)}</b></div>`
  }
  if (cap) {
    const pal = seatPal(civ, cap.seat)
    const col = TEAM[pal]
    html += `<div class="mc-kv"><span>${col.name}${SEAT_GLYPH[cap.seat] || cap.seat + 1} 首都</span><b style="color:${col.soft}">${cap.hp <= 0 ? '已陷落' : `${cap.hp}/${cap.max_hp} · 城防 ${cap.fortify_count}/${cap.fortify_max}`}</b></div>`
  }
  if (units.length) {
    for (const u of units) {
      const pal = seatPal(civ, u.seat)
      const col = TEAM[pal]
      const states = []
      if (u.fresh) states.push('新兵')
      if (u.moved) states.push('已移动')
      if (u.attacked) states.push('已攻击')
      if (!states.length) states.push('可行动')
      html +=
        `<div class="mc-unit-row" style="--seat:${col.main}">` +
          `<span class="mc-unit-chip">${esc(u.id || '勇士')}</span>` +
          `<span style="color:${col.soft}">${col.name}${SEAT_GLYPH[u.seat] || u.seat + 1}</span>` +
          `<span>血 ${u.hp}/${u.maxHp}</span><span>攻 ${u.atk}${u.forges ? `（锻${u.forges}）` : ''}</span>` +
          `<span class="mc-unit-state">${states.join('·')}</span>` +
        `</div>`
    }
  } else if (!node && !cap) {
    html += `<div class="mc-inspect-hint">${terrain === 'mountain' ? '山体阻挡，勇士不可进入。' : terrain === 'forest' ? '森林提供受击 -1 掩护。' : '空旷平原。'}</div>`
  }
  return html
}

function feedHtml(civ) {
  const ev = civ.events.length ? civ.events : []
  const line = ev.length ? ev[ev.length - 1] : civ.lastAction || (civ.finished ? '对局结束' : '等待四座落子…')
  const prev = ev.length > 1 ? ev[ev.length - 2] : ''
  return (
    `<span class="mc-feed-dot"></span>` +
    `<div class="mc-feed-text"><div class="mc-feed-main">${esc(line)}</div>${prev ? `<div class="mc-feed-sub">${esc(prev)}</div>` : ''}</div>`
  )
}

function endHtml(civ, ctx) {
  if (!civ.finished) return ''
  const wt = civ.winnerTeam
  const isDraw = wt === null || wt === undefined
  const winSeats = isDraw ? [] : SEATS.filter((s) => seatTeam(civ, s) === wt)
  const winPal = isDraw ? 0 : winSeats.length ? seatPal(civ, winSeats[0]) : teamPalOf(civ, wt)
  const winCol = isDraw ? NEUTRAL : TEAM[winPal]
  let title = '对局结束'
  let sub =
    civ.endReason === 'capital'
      ? '敌方首都陷落 · 斩首制胜'
      : civ.endReason === 'rounds'
        ? `${civ.maxRounds} 回合结算 · 队伍文明分定胜负`
        : '终局结算'
  let crests = ''
  if (!isDraw) {
    title = `${teamLabel(winPal)}队 胜`
    sub = `${sub} · ${winSeats.length === 2 ? `${SEAT_GLYPH[winSeats[0]]}${SEAT_GLYPH[winSeats[1]]}` : ''}${teamLabel(winPal)}阵营`
    crests = `<img src="${ASSET}crests/crest-${winPal}.svg" alt=""/>`
  } else {
    title = '平局'
    sub = civ.endReason === 'rounds' ? `${civ.maxRounds} 回合终了 · 两队文明分持平` : '双方未分胜负'
    crests = `<img src="${ASSET}crests/crest-0.svg" alt=""/><img src="${ASSET}crests/crest-1.svg" alt=""/>`
  }
  const ps = civ.players || []
  const fullInfo = civ.spectator && ps.length === 4 && SEATS.every((s) => ps[s] && ps[s].known !== false)
  const seatCalc = SEATS.map((seat) => {
    const p = ps[seat] || {}
    const owned = (Number(p.farmCount) || 0) + (Number(p.mineCount) || 0)
    const alive = (p.units || []).length
    const objDone = !!(p.objective && p.objective.done)
    return { seat, owned, alive, objDone, total: owned * 3 + alive * 2 + (objDone ? 6 : 0) }
  })
  const scoresSeat = Array.isArray(civ.scores) && civ.scores.length >= 4 ? civ.scores : fullInfo ? seatCalc.map((c) => c.total) : null
  let teamTotals = null
  if (scoresSeat) {
    teamTotals = [0, 1].map((pal) =>
      SEATS.filter((s) => seatPal(civ, s) === pal).reduce((acc, s) => acc + (Number(scoresSeat[s]) || 0), 0),
    )
  }
  const scoreLine = teamTotals
    ? `<div class="mc-end-scores"><span style="color:${TEAM[0].soft}">${esc(teamLabel(0))} <b>${teamTotals[0]}</b></span><i>:</i><span style="color:${TEAM[1].soft}"><b>${teamTotals[1]}</b> ${esc(teamLabel(1))}</span></div>`
    : ''
  let breakHtml = ''
  if (fullInfo && scoresSeat) {
    const cols = [0, 1].map((pal) => {
      const seats = SEATS.filter((s) => seatPal(civ, s) === pal)
      const col = TEAM[pal]
      const rows = seats
        .map((s) => {
          const c = seatCalc[s]
          return (
            `<div class="mc-end-row"><span>${SEAT_GLYPH[s]} 领地${c.owned}×3 · 兵${c.alive}×2${c.objDone ? ' · 密令+6' : ''}</span><b>${scoresSeat[s]}</b></div>`
          )
        })
        .join('')
      return (
        `<div class="mc-end-col" style="--seat:${col.main};--seat-soft:${col.soft}">` +
          `<div class="mc-end-col-h"><i></i><span>${esc(teamLabel(pal))}队</span><b>${teamTotals ? teamTotals[pal] : ''}</b></div>` +
          `<div class="mc-end-formula">${rows}</div>` +
        `</div>`
      )
    })
    breakHtml = `<div class="mc-end-break">${cols.join('')}</div>`
  }
  return (
    `<div class="mc-end-card" style="--winner:${winCol.main};--winner-soft:${winCol.soft}">` +
      `<div class="mc-end-seal${isDraw ? ' is-draw' : ''}" aria-hidden="true"><span>${isDraw ? '和' : '胜'}</span></div>` +
      `<div class="mc-end-main">` +
        `<div class="mc-end-kicker">终局结算 · 第 ${civ.round} 回合</div>` +
        `<div class="mc-end-title-row"><div class="mc-end-crests${isDraw ? ' is-draw' : ''}">${crests}</div><div class="mc-end-title">${esc(title)}</div></div>` +
        `<div class="mc-end-sub">${esc(sub)}</div>` +
        scoreLine +
      `</div>` +
      breakHtml +
    `</div>`
  )
}

function bannerHtml(b, ctx) {
  if (b.kind === 'event') {
    return (
      `<div class="mc-banner mc-banner-event">` +
        `<div class="mc-banner-glow"></div>` +
        `<img class="mc-banner-card" src="${eventCardUrl(b.id)}" alt="" draggable="false"/>` +
        `<div class="mc-banner-copy">` +
          `<div class="mc-banner-kicker">第 ${b.round || ''} 回合 · 公共事件</div>` +
          `<div class="mc-banner-title">${esc(b.title)}</div>` +
          `<div class="mc-banner-desc">${esc(b.desc || EVENT_DESC[b.id] || '')}</div>` +
        `</div>` +
      `</div>`
    )
  }
  const col = seatColor(ctx && ctx.civ ? ctx.civ : null, b.seat)
  const name = ctx && ctx.seatNames && ctx.seatNames[b.seat] ? ctx.seatNames[b.seat] : `${SEAT_GLYPH[b.seat] || b.seat + 1} ${b.seat + 1} 号位`
  return (
    `<div class="mc-banner mc-banner-obj" style="--seat:${col.main};--seat-soft:${col.soft}">` +
      `<div class="mc-banner-glow"></div>` +
      `<img class="mc-banner-card" src="${objectiveCardUrl(b.id)}" alt="" draggable="false"/>` +
      `<div class="mc-banner-copy">` +
        `<div class="mc-banner-kicker">密令达成 · ${esc(name)}</div>` +
        `<div class="mc-banner-title">${esc(b.title)}</div>` +
        `<div class="mc-banner-desc">${esc(b.desc || '目标完成')}</div>` +
      `</div>` +
    `</div>`
  )
}

// ---------------------------------------------------------------- sandbox lifecycle
const CSS = `
@font-face{font-family:"MC Serif";src:url("${ASSET}ui/fonts/mini-civ-serif.woff2") format("woff2");font-weight:800;font-style:normal;font-display:swap}
@font-face{font-family:"MC Mono";src:url("${ASSET}ui/fonts/mini-civ-mono.woff2") format("woff2");font-weight:100 800;font-style:normal;font-display:swap}
.mc-root{position:relative;display:flex;flex-direction:column;height:100%;width:100%;min-height:420px;overflow:hidden;color:#e9e2cf;background:radial-gradient(1100px 520px at 50% 42%,#1b2e24 0%,#0f1914 58%,#070c0a 100%);font-family:system-ui,"Microsoft YaHei","PingFang SC",sans-serif;box-sizing:border-box;-webkit-font-smoothing:antialiased}
.mc-root *{box-sizing:border-box}
.mc-root::before{content:"";position:absolute;inset:0;pointer-events:none;background:radial-gradient(900px 320px at 50% 100%,rgba(0,0,0,.35),transparent 70%),linear-gradient(180deg,rgba(255,255,255,.03),transparent 30%);mix-blend-mode:normal}
.mc-root::after{content:"";position:absolute;inset:0;z-index:2;pointer-events:none;background-image:url("${ASSET}ui/paper-grain.svg");background-size:160px 160px;opacity:.2;mix-blend-mode:soft-light}
.mc-stage::after{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;opacity:0;transition:opacity .55s ease;background:radial-gradient(ellipse at 50% 52%,transparent 32%,rgba(3,7,5,.34) 72%,rgba(2,5,4,.62) 100%)}
.mc-root.is-finished .mc-stage::after{opacity:1}
.mc-cap-img.is-hurt{filter:saturate(.8) brightness(.94)}
.mc-cap-img.is-crit{filter:saturate(.52) brightness(.8) contrast(1.04)}
.mc-cap-dmg{animation:mcCapDmgIn .5s ease-out both}
@keyframes mcCapDmgIn{0%{opacity:0}100%{opacity:1}}
.mc-top{position:relative;z-index:4;display:flex;align-items:center;gap:16px;padding:10px 16px;border-bottom:1px solid rgba(217,164,65,.16);background:linear-gradient(180deg,rgba(8,14,11,.72),rgba(8,14,11,.25))}
.mc-brand{display:flex;align-items:center;gap:9px;flex:none}
.mc-brand-mark{width:30px;height:30px;border-radius:7px;display:grid;place-items:center;font-family:"MC Serif","Noto Serif SC","Songti SC",serif;font-weight:800;font-size:17px;color:#1b1409;background:linear-gradient(135deg,#ffe6a2,#d9a441 55%,#9b6a24);box-shadow:0 0 18px rgba(217,164,65,.25),inset 0 0 0 1px rgba(255,242,204,.55)}
.mc-brand-text{display:flex;flex-direction:column;line-height:1.12}
.mc-brand-text strong{font-family:"MC Serif","Noto Serif SC","Songti SC",serif;font-size:16px;letter-spacing:2px;color:#f4ead1;font-weight:800}
.mc-brand-text span{font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:8.5px;letter-spacing:1.6px;color:#9a8f75;margin-top:2px}
.mc-round-wrap{flex:1;min-width:0;display:flex;flex-direction:column;gap:5px;max-width:560px;margin:0 auto}
.mc-round-title{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:11px;color:#b9b19d}
.mc-round-title b{color:#f0d28a;font-size:12px}
.mc-ap{display:inline-flex;align-items:center;gap:4px;color:#d9c8a2}
.mc-ap em{font-style:normal;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:9.5px;letter-spacing:1px;color:#a59a82;margin-right:2px}
.mc-ap i{display:inline-block;width:7px;height:7px;transform:rotate(45deg);border:1px solid rgba(217,164,65,.45);background:rgba(255,255,255,.04)}
.mc-ap i.on{background:#f0cc7d;border-color:#ffe9b8;box-shadow:0 0 6px rgba(240,204,125,.55)}
.mc-round-track{display:flex;align-items:flex-end;gap:2px;height:11px}
.mc-round-track i{flex:1;height:7px;border-radius:2px;background:rgba(255,255,255,.07);border:1px solid rgba(217,164,65,.1);min-width:2px}
.mc-round-track i.past{background:rgba(217,164,65,.42);border-color:rgba(217,164,65,.35)}
.mc-round-track i.now{height:11px;background:linear-gradient(180deg,#ffe9ae,#d9a441);border-color:#ffe9ae;box-shadow:0 0 9px rgba(255,214,120,.6)}
.mc-top-right{display:flex;align-items:center;gap:8px;flex:none}
.mc-status{display:inline-flex;align-items:center;gap:5px;padding:4px 9px;border-radius:999px;border:1px solid rgba(255,255,255,.12);background:rgba(10,16,13,.65);font-size:10.5px;color:#e8e2d0;white-space:nowrap}
.mc-status i{width:6px;height:6px;border-radius:50%;background:var(--seat,#d9a441);box-shadow:0 0 8px var(--seat,#d9a441)}
.mc-status.done{color:#cdbf9f;border-color:rgba(217,164,65,.4)}
.mc-event-pill{display:inline-flex;align-items:center;gap:5px;padding:3px 9px 3px 5px;border-radius:999px;border:1px solid rgba(127,179,213,.4);background:rgba(31,60,52,.6);color:#c9edfa;font-size:10.5px;white-space:nowrap}
.mc-event-pill img{width:14px;height:19px;border-radius:2.5px;object-fit:cover;border:1px solid rgba(255,222,150,.55);box-shadow:0 1px 4px rgba(0,0,0,.45);background:#0b120e}
.mc-event-pill.muted{color:#8e958c;border-color:rgba(255,255,255,.1);background:rgba(10,16,13,.4)}
.mc-stage{position:relative;flex:1;min-height:0;overflow:hidden}
.mc-board-wrap{position:absolute;inset:0;display:flex;align-items:center;justify-content:center}
.mc-svg{width:100%;height:100%;display:block;max-height:100%;user-select:none;-webkit-user-select:none}
.mc-ico{display:inline-block;flex:none;vertical-align:-2px;background-color:currentColor;-webkit-mask-repeat:no-repeat;mask-repeat:no-repeat;-webkit-mask-position:center;mask-position:center;-webkit-mask-size:contain;mask-size:contain;opacity:.9}
.mc-col{position:absolute;top:10px;z-index:5;width:min(204px,18.4%);display:flex;flex-direction:column;gap:8px;pointer-events:auto}
.mc-col-left{left:10px}
.mc-col-right{right:10px}
.mc-panel-slot{position:relative;width:100%;pointer-events:auto}
.mc-panel{position:relative;border-radius:12px;padding:8px 9px 7px;background:linear-gradient(155deg,rgba(16,27,22,.94),rgba(8,14,11,.9));border:1px solid rgba(255,255,255,.09);border-left:3px solid var(--seat);box-shadow:0 12px 32px rgba(0,0,0,.38),inset 0 1px 0 rgba(255,255,255,.05);backdrop-filter:blur(8px);font-size:10.5px;color:#d9d2bf}
.mc-panel.is-active{box-shadow:0 0 0 1px var(--seat-border),0 12px 32px rgba(0,0,0,.4),0 0 24px color-mix(in srgb,var(--seat) 22%,transparent)}
.mc-panel.is-ally{background:linear-gradient(155deg,rgba(18,32,27,.94),rgba(8,14,11,.9))}
.mc-panel-head{display:flex;align-items:center;gap:8px;margin-bottom:6px}
.mc-crest-wrap{position:relative;width:26px;height:26px;flex:none}
.mc-crest{width:100%;height:100%;display:block;filter:drop-shadow(0 2px 4px rgba(0,0,0,.5))}
.mc-seat-chip{position:absolute;right:-5px;bottom:-3px;min-width:13px;height:13px;padding:0 2px;border-radius:4px;display:grid;place-items:center;font-style:normal;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:8px;font-weight:800;line-height:1;color:#0d120f;background:var(--seat);box-shadow:0 0 0 1px var(--seat-soft),0 1px 3px rgba(0,0,0,.5)}
.mc-panel-name{display:flex;flex-direction:column;line-height:1.2;min-width:0;flex:1}
.mc-panel-name strong{font-size:11.5px;color:#f3ead4;font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mc-panel-name span{font-size:9px;color:#948c79;margin-top:1px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mc-turn-dot{width:8px;height:8px;border-radius:50%;background:var(--seat);box-shadow:0 0 0 0 var(--seat);animation:mcPulse 1.8s infinite;flex:none}
@keyframes mcPulse{0%{box-shadow:0 0 0 0 color-mix(in srgb,var(--seat) 65%,transparent)}70%{box-shadow:0 0 0 7px transparent}100%{box-shadow:0 0 0 0 transparent}}
.mc-stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px;margin-bottom:5px}
.mc-stat{position:relative;border-radius:7px;background:rgba(255,255,255,.045);padding:4px 5px 4px;border:1px solid rgba(255,255,255,.05);min-width:0;transition:border-color .2s,background .2s}
.mc-stat-k{display:flex;align-items:center;gap:3px;font-size:9px;color:#9b9584;line-height:1}
.mc-stat b{display:block;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:14px;color:#f5eddb;margin-top:2px;line-height:1}
.mc-stat-delta{position:absolute;right:5px;top:4px;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:8px;font-weight:800;line-height:1;animation:mcDeltaPop .9s ease-out both}
.mc-stat.is-up{border-color:rgba(127,206,160,.45);background:rgba(74,150,108,.15)}
.mc-stat.is-up .mc-stat-delta{color:#a9ebc0}
.mc-stat.is-down{border-color:rgba(226,104,79,.4);background:rgba(160,66,48,.13)}
.mc-stat.is-down .mc-stat-delta{color:#f4b09c}
@keyframes mcDeltaPop{0%{transform:translateY(4px);opacity:0}25%{opacity:1;transform:translateY(0)}75%{opacity:1}100%{opacity:.55}}
.mc-cap-box{margin-bottom:5px}
.mc-row{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:9.5px;color:#a39b87;margin-bottom:3px}
.mc-row-k{display:inline-flex;align-items:center;gap:4px}
.mc-row-v{font-family:'MC Mono',ui-monospace,Consolas,monospace;color:#e9dfc7}
.mc-row-v.is-fallen{color:#f2a48d;font-weight:700}
.mc-bar{width:100%;height:5px;border-radius:999px;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.08);overflow:hidden}
.mc-bar i{display:block;height:100%;border-radius:999px;transition:width .25s ease}
.mc-fort-row{display:flex;align-items:center;gap:4px;font-size:9.5px;color:#a39b87;margin-top:4px}
.mc-pips{display:inline-flex;gap:2px;margin-left:2px}
.mc-pips i{width:10px;height:4px;border-radius:1px;background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.08)}
.mc-pips i.on{background:var(--seat);border-color:var(--seat-soft);box-shadow:0 0 5px color-mix(in srgb,var(--seat) 55%,transparent)}
.mc-fort-n{margin-left:auto;font-family:'MC Mono',ui-monospace,Consolas,monospace;color:#d8cfb6}
.mc-obj-box{display:flex;align-items:stretch;gap:6px;border-radius:8px;padding:5px 6px 5px 5px;background:linear-gradient(135deg,rgba(217,164,65,.09),rgba(255,255,255,.025));border:1px solid rgba(217,164,65,.22);margin-bottom:5px}
.mc-obj-box.is-done{border-color:rgba(127,206,160,.45);background:rgba(74,150,108,.12)}
.mc-obj-card{width:36px;height:48px;flex:none;border-radius:5px;object-fit:cover;border:1px solid rgba(255,222,150,.48);box-shadow:0 3px 9px rgba(0,0,0,.5);background:#0b120e;transform:rotate(-1.5deg)}
.mc-obj-card.is-back{filter:saturate(.55) brightness(.85);opacity:.88;border-color:rgba(217,164,65,.28)}
.mc-obj-card.is-done{border-color:rgba(127,206,160,.7);box-shadow:0 0 12px rgba(110,205,150,.28),0 3px 9px rgba(0,0,0,.5)}
.mc-obj-main{min-width:0;flex:1;display:flex;flex-direction:column;justify-content:center}
.mc-badge{font-size:8.5px;padding:1px 6px;border-radius:999px;border:1px solid rgba(217,164,65,.45);color:#f0d493;background:rgba(217,164,65,.1);white-space:nowrap}
.mc-badge.done{border-color:rgba(127,206,160,.55);color:#b7edc8;background:rgba(74,150,108,.18)}
.mc-obj-desc{font-size:9px;line-height:1.4;color:#b9b29f;margin-top:2px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.mc-mini-row{display:flex;flex-wrap:wrap;gap:3px 6px;font-size:9px;color:#9a9482}
.mc-mini-row span{display:inline-flex;align-items:center;gap:3px;white-space:nowrap}
.mc-intent-box{display:flex;align-items:flex-start;gap:6px;margin-bottom:5px;padding:4px 6px;border-radius:7px;background:rgba(127,179,213,.07);border:1px solid rgba(127,179,213,.22);border-left:2px solid var(--seat);font-size:9.5px;line-height:1.4;color:#d6e7e2}
.mc-intent-k{flex:none;font-size:8.5px;letter-spacing:1px;padding:1px 5px;border-radius:999px;background:rgba(127,179,213,.16);color:#b8dbe8;border:1px solid rgba(127,179,213,.32);line-height:1.5}
.mc-intent-v{min-width:0;flex:1;word-break:break-word;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;color:#e3efe9}
.mc-intent-v.is-empty{color:#7f8b84}
.mc-feed{position:absolute;left:14px;bottom:12px;z-index:5;display:flex;align-items:flex-start;gap:7px;max-width:min(420px,40%);padding:7px 11px;border-radius:10px;background:rgba(8,14,11,.78);border:1px solid rgba(217,164,65,.2);backdrop-filter:blur(8px);font-size:11px;color:#e3dbc7;box-shadow:0 8px 22px rgba(0,0,0,.28)}
.mc-feed.mc-flash{animation:mcFeedIn .32s ease-out}
@keyframes mcFeedIn{from{transform:translateY(5px);opacity:.35}to{transform:translateY(0);opacity:1}}
.mc-feed-dot{width:6px;height:6px;margin-top:5px;border-radius:50%;background:#d9a441;box-shadow:0 0 8px rgba(217,164,65,.7);flex:none}
.mc-feed-text{min-width:0}
.mc-feed-main{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.35}
.mc-feed-sub{font-size:9.5px;color:#8e8878;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:1px}
.mc-inspect{position:absolute;right:14px;bottom:12px;z-index:5;width:min(256px,32%);padding:8px 10px;border-radius:10px;background:rgba(8,14,11,.82);border:1px solid rgba(217,164,65,.2);backdrop-filter:blur(8px);font-size:10.5px;color:#d8d0bc;box-shadow:0 8px 22px rgba(0,0,0,.28)}
.mc-inspect-title{display:flex;align-items:center;gap:5px;color:#f0d596;font-weight:700;font-size:11px;margin-bottom:4px;letter-spacing:.3px}
.mc-terrain-tag{margin-left:auto;font-weight:500;font-size:9px;color:#a8b5a5;border:1px solid rgba(255,255,255,.14);border-radius:999px;padding:1px 6px}
.mc-legend{display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;font-size:9.5px;color:#b1ab99}
.mc-legend span{display:flex;align-items:center;gap:4px;white-space:nowrap}
.mc-legend .lg{width:8px;height:8px;border-radius:2px;display:inline-block;flex:none;border:1px solid rgba(255,255,255,.2)}
.mc-legend .lg.f{background:#1d4632}.mc-legend .lg.m{background:#525f5a}.mc-legend .lg.n{background:#a57e37}.mc-legend .lg.c{background:#d9a441;transform:rotate(45deg)}
.mc-inspect-hint{font-size:9.5px;color:#8f978b;margin-top:5px;line-height:1.45}
.mc-kv{display:flex;justify-content:space-between;gap:8px;padding:2px 0;font-size:10px;color:#b7b09d}
.mc-kv b{font-weight:600}
.mc-unit-row{display:flex;flex-wrap:wrap;align-items:center;gap:4px 6px;margin-top:4px;padding:4px 6px;border-radius:6px;background:rgba(255,255,255,.04);border-left:2px solid var(--seat);font-size:9.5px;color:#c7c0ad}
.mc-unit-chip{font-family:'MC Mono',ui-monospace,Consolas,monospace;color:#efe5cc;font-weight:700}
.mc-unit-state{margin-left:auto;color:#8f978b}
.mc-end{position:absolute;left:50%;bottom:52px;transform:translateX(-50%);z-index:6;pointer-events:none;max-width:min(860px,92%)}
.mc-end-card{position:relative;display:flex;align-items:center;gap:14px;padding:11px 20px 11px 16px;border-radius:14px;background:linear-gradient(155deg,rgba(24,38,30,.97),rgba(8,13,11,.96));border:1px solid color-mix(in srgb,var(--winner,#d9a441) 62%,#5b4a2e);box-shadow:0 0 38px color-mix(in srgb,var(--winner,#d9a441) 20%,transparent),0 16px 38px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.06);backdrop-filter:blur(10px);animation:mcEndIn .48s cubic-bezier(.2,.8,.25,1) both}
@keyframes mcEndIn{0%{transform:translateY(14px) scale(.96);opacity:0}100%{transform:translateY(0) scale(1);opacity:1}}
.mc-end-seal{position:relative;width:50px;height:50px;flex:none;display:grid;place-items:center;border-radius:6px;border:2px solid #d46348;background:linear-gradient(145deg,rgba(188,62,42,.94),rgba(108,28,18,.95));box-shadow:inset 0 0 0 2px rgba(255,214,180,.22),inset 0 0 0 4px rgba(90,20,12,.55),0 6px 16px rgba(0,0,0,.45);transform:rotate(-8deg);animation:mcSealDrop .55s cubic-bezier(.2,.9,.3,1.18) .1s both}
.mc-end-seal span{font-family:"MC Serif","Noto Serif SC","Songti SC",serif;font-size:27px;font-weight:800;line-height:1;color:#ffe1d0;text-shadow:0 1px 0 rgba(70,14,8,.8)}
.mc-end-seal.is-draw{border-color:#a79978;background:linear-gradient(145deg,rgba(96,86,64,.94),rgba(46,40,30,.95));box-shadow:inset 0 0 0 2px rgba(244,230,200,.18),inset 0 0 0 4px rgba(40,34,24,.55),0 6px 16px rgba(0,0,0,.45)}
.mc-end-seal.is-draw span{color:#f4e7c8}
@keyframes mcSealDrop{0%{opacity:0;transform:scale(1.7) rotate(-16deg)}60%{opacity:1;transform:scale(.94) rotate(-6deg)}100%{opacity:1;transform:scale(1) rotate(-8deg)}}
.mc-end-main{min-width:0}
.mc-end-kicker{font-size:8.8px;letter-spacing:2.2px;color:#b5a98f;white-space:nowrap}
.mc-end-title-row{display:flex;align-items:center;gap:8px;margin-top:1px}
.mc-end-crests{display:flex;align-items:center;gap:3px;flex:none}
.mc-end-crests img{width:27px;height:27px;flex:none;filter:drop-shadow(0 2px 4px rgba(0,0,0,.6))}
.mc-end-crests.is-draw img{width:22px;height:22px}
.mc-end-title{font-family:"MC Serif","Noto Serif SC","Songti SC",serif;font-size:18px;font-weight:800;color:#f9edcf;letter-spacing:1.2px;line-height:1.2;white-space:nowrap;text-shadow:0 0 16px color-mix(in srgb,var(--winner,#d9a441) 35%,transparent)}
.mc-end-sub{font-size:9.5px;color:#aaa28e;margin-top:2px;white-space:nowrap}
.mc-end-scores{display:flex;align-items:center;gap:6px;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:10.5px;margin-top:4px;white-space:nowrap}
.mc-end-scores b{font-size:13px;font-weight:800}
.mc-end-scores i{font-style:normal;color:#77705f}
.mc-end-break{display:flex;gap:14px;margin-left:2px;padding-left:14px;border-left:1px solid rgba(255,255,255,.09)}
.mc-end-col{min-width:148px}
.mc-end-col-h{display:flex;align-items:center;gap:5px;font-size:9.5px;color:var(--seat-soft);white-space:nowrap}
.mc-end-col-h i{width:6px;height:6px;border-radius:50%;background:var(--seat);box-shadow:0 0 6px var(--seat);flex:none}
.mc-end-col-h b{margin-left:auto;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:16px;color:#f7edda;line-height:1}
.mc-end-formula{font-size:8.4px;color:#8f8a7a;margin-top:3px;white-space:nowrap;letter-spacing:.2px}
.mc-end-row{display:flex;justify-content:space-between;gap:8px;font-size:8.4px;color:#8f8a7a;margin-top:2px;white-space:nowrap}
.mc-end-row b{color:#e6dcc4;font-family:'MC Mono',ui-monospace,Consolas,monospace;font-size:10px}
.mc-empty{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;color:#8f9689;font-size:12px}
.mc-empty b{font-family:"MC Serif","Noto Serif SC","Songti SC",serif;font-weight:800;color:#d9c79f;font-size:16px;letter-spacing:2px}
.mc-svg.mc-shake{animation:mcShake .4s cubic-bezier(.36,.07,.19,.97) both}
@keyframes mcShake{0%,100%{transform:translate(0,0)}18%{transform:translate(-5px,2px)}36%{transform:translate(4px,-2px)}54%{transform:translate(-3px,1px)}72%{transform:translate(2px,0)}88%{transform:translate(-1px,0)}}
.mc-fx-layer{pointer-events:none}
.mc-fx{pointer-events:none}
.mc-fx image,.mc-fx .mc-fx-base{transform-box:fill-box;transform-origin:center}
.mc-fx-slash{animation:mcFxSlash .46s ease-out both}
@keyframes mcFxSlash{0%{transform:scale(.5) rotate(-22deg);opacity:0}22%{opacity:1}100%{transform:scale(1.2) rotate(10deg);opacity:0}}
.mc-fx-impact{animation:mcFxImpact .48s ease-out both}
@keyframes mcFxImpact{0%{transform:scale(.2);opacity:0}22%{opacity:1}62%{transform:scale(1.04);opacity:.95}100%{transform:scale(1.38);opacity:0}}
.mc-fx-ring{animation:mcFxRing .85s cubic-bezier(.2,.7,.3,1) both}
@keyframes mcFxRing{0%{transform:scale(.25) rotate(-30deg);opacity:0}20%{opacity:1}100%{transform:scale(1.28) rotate(14deg);opacity:0}}
.mc-fx-sparks{animation:mcFxSparks .72s ease-out both}
@keyframes mcFxSparks{0%{transform:scale(.35) rotate(-18deg);opacity:0}25%{opacity:1}100%{transform:scale(1.25) rotate(10deg);opacity:0}}
.mc-fx-shield{animation:mcFxShield .85s ease-out both}
@keyframes mcFxShield{0%{transform:scale(.4);opacity:0}25%{opacity:1;transform:scale(1.03)}100%{transform:scale(1.3);opacity:0}}
.mc-fx-smoke{animation:mcFxSmoke .78s ease-out both}
@keyframes mcFxSmoke{0%{transform:scale(.45) translateY(8px);opacity:0}25%{opacity:1}100%{transform:scale(1.35) translateY(-12px);opacity:0}}
.mc-fx-base{animation:mcFxBase .85s ease-out both}
@keyframes mcFxBase{0%{transform:scale(.45);opacity:0}22%{opacity:1}100%{transform:scale(1.4);opacity:0}}
.mc-fx-float{font-family:"MC Serif","Noto Serif SC","Songti SC","Microsoft YaHei",serif;font-weight:800;letter-spacing:.5px;stroke-linejoin:round;paint-order:stroke;transform-box:fill-box;transform-origin:center;animation:mcFxFloat 1.1s cubic-bezier(.2,.75,.3,1) both}
.mc-fx-float.danger{stroke:#4a150d;stroke-width:4}
.mc-fx-float.good{stroke:#13251c;stroke-width:4}
.mc-fx-float.subtle{font-weight:700;letter-spacing:1px;stroke:#0b120e;stroke-width:3}
@keyframes mcFxFloat{0%{transform:translateY(14px) scale(.82);opacity:0}18%{opacity:1;transform:translateY(0) scale(1.05)}32%{transform:translateY(-4px) scale(1)}72%{opacity:1}100%{transform:translateY(-36px) scale(1);opacity:0}}
.mc-fx-dom{position:absolute;inset:0;z-index:8;pointer-events:none}
.mc-banner{position:absolute;left:50%;top:12px;transform:translateX(-50%);display:flex;align-items:center;gap:11px;padding:8px 15px 8px 9px;border-radius:12px;background:linear-gradient(160deg,rgba(18,31,25,.96),rgba(7,12,10,.95));border:1px solid rgba(255,222,150,.55);box-shadow:0 0 32px rgba(217,164,65,.2),0 14px 34px rgba(0,0,0,.48);backdrop-filter:blur(10px);animation:mcBannerIn 2.15s cubic-bezier(.2,.8,.25,1) both;overflow:hidden;max-width:min(92%,460px)}
.mc-banner-event{border-color:rgba(159,212,238,.55);box-shadow:0 0 32px rgba(127,179,213,.22),0 14px 34px rgba(0,0,0,.48)}
.mc-banner-obj{border-color:var(--seat, rgba(255,222,150,.6));box-shadow:0 0 32px color-mix(in srgb,var(--seat,#d9a441) 28%,transparent),0 14px 34px rgba(0,0,0,.48)}
.mc-banner-glow{position:absolute;inset:-40% -20%;background:radial-gradient(closest-side,rgba(255,231,168,.16),transparent 70%);pointer-events:none}
.mc-banner-event .mc-banner-glow{background:radial-gradient(closest-side,rgba(159,212,238,.18),transparent 70%)}
.mc-banner-card{position:relative;width:58px;height:76px;flex:none;border-radius:6px;object-fit:cover;border:1px solid rgba(255,222,150,.55);box-shadow:0 4px 12px rgba(0,0,0,.55);transform:rotate(-2deg)}
.mc-banner-copy{position:relative;min-width:0}
.mc-banner-kicker{font-size:9px;letter-spacing:2px;color:#b8a98b;white-space:nowrap}
.mc-banner-title{font-family:"MC Serif","Noto Serif SC","Songti SC",serif;font-size:17px;font-weight:800;letter-spacing:2px;color:#f8ecd2;line-height:1.25;margin-top:2px;white-space:nowrap}
.mc-banner-desc{font-size:10px;color:#b9b5a4;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:270px}
@keyframes mcBannerIn{0%{transform:translate(-50%,-16px) scale(.92);opacity:0}10%{transform:translate(-50%,0) scale(1.02);opacity:1}16%{transform:translate(-50%,0) scale(1)}82%{transform:translate(-50%,0) scale(1);opacity:1}100%{transform:translate(-50%,-8px) scale(.97);opacity:0}}
@media (max-width:900px){
  .mc-obj-box{display:none}
  .mc-mini-row{font-size:8.5px;gap:2px 5px}
  .mc-panel{padding:6px 7px 5px;font-size:9.5px;border-radius:10px}
  .mc-crest-wrap{width:22px;height:22px}
  .mc-col{width:min(170px,24%);gap:5px;top:6px}
  .mc-col-left{left:6px}.mc-col-right{right:6px}
  .mc-banner{top:auto;bottom:150px;padding:6px 11px 6px 7px;gap:8px}
  .mc-banner-card{width:42px;height:56px}
  .mc-banner-title{font-size:14px}
  .mc-banner-desc{display:none}
  .mc-banner-copy{max-width:190px}
  .mc-inspect{width:calc(50% - 12px);right:8px;bottom:8px;padding:6px 8px}
  .mc-legend{grid-template-columns:1fr}
  .mc-feed{left:8px;bottom:8px;max-width:calc(50% - 12px);padding:6px 8px;font-size:10px}
  .mc-board-deco .mc-coords,.mc-board-deco .mc-compass{display:none}
  .mc-end{left:8px;right:8px;bottom:100px;transform:none;max-width:none}
  .mc-end-card{padding:9px 12px;gap:10px}
  .mc-end-seal{width:42px;height:42px}
  .mc-end-seal span{font-size:22px}
  .mc-end-title{font-size:15px}
  .mc-end-break{display:none}
  .mc-end-sub{white-space:normal}
}
@media (max-width:760px){
  .mc-top{padding:8px 10px;gap:8px}
  .mc-brand-text span{display:none}
  .mc-brand-text strong{font-size:14px}
  .mc-round-wrap{max-width:none}
  .mc-top-right .mc-status{display:none}
}
@media (max-width:520px){
  .mc-legend,.mc-inspect-hint{display:none}
  .mc-top-right{display:none}
  .mc-end{bottom:92px}
}
@media (prefers-reduced-motion:reduce){
  .mc-fx image,.mc-fx text,.mc-fx .mc-fx-base,.mc-svg.mc-shake,.mc-banner,.mc-turn-dot,.mc-stat-delta,.mc-end-card,.mc-end-seal,.mc-cap-dmg{animation-duration:.01ms!important;animation-delay:0s!important}
}
`

let UID = 0

export function create() {
  let hostEl = null
  let root = null
  let ctx = {}
  let svg = null
  let slots = []
  let topEl = null
  let feedEl = null
  let inspectEl = null
  let endEl = null
  let fxDom = null
  let lastCiv = null
  let selected = null
  let lastFeedKey = ''
  let currentEffects = []
  let currentDeltas = [{}, {}, {}, {}]
  let bannerQueue = []
  let bannerTimer = null
  let shakeTimer = null
  let bannerSeq = 0
  const mounted = true

  function triggerShake() {
    if (!svg) return
    svg.classList.remove('mc-shake')
    void svg.getBoundingClientRect()
    svg.classList.add('mc-shake')
    if (shakeTimer) clearTimeout(shakeTimer)
    shakeTimer = setTimeout(() => {
      if (svg) svg.classList.remove('mc-shake')
      shakeTimer = null
    }, 440)
  }

  function clearBanners() {
    bannerSeq += 1
    bannerQueue = []
    if (bannerTimer) {
      clearTimeout(bannerTimer)
      bannerTimer = null
    }
    if (fxDom) fxDom.innerHTML = ''
  }

  function showNextBanner(seq) {
    if (seq !== bannerSeq || !fxDom) return
    if (!bannerQueue.length) {
      bannerTimer = null
      fxDom.innerHTML = ''
      return
    }
    const b = bannerQueue.shift()
    fxDom.innerHTML = bannerHtml(b, ctx)
    bannerTimer = setTimeout(() => showNextBanner(seq), 2180)
  }

  function queueBanners(list) {
    if (!fxDom || !list || !list.length) return
    bannerQueue.push(...list)
    if (!bannerTimer) {
      bannerSeq += 1
      showNextBanner(bannerSeq)
    }
  }

  function assetHoverPoints(cellKey) {
    if (!svg || !lastCiv) return ''
    const [x, y] = cellKey.split(',').map(Number)
    const proj = makeProj(lastCiv.cols, lastCiv.rows)
    const P = proj.p
    return [P(x, y), P(x + 1, y), P(x + 1, y + 1), P(x, y + 1)]
      .map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`)
      .join(' ')
  }

  function onMove(e) {
    if (!svg || !lastCiv) return
    const t = e.target && e.target.closest ? e.target.closest('[data-cell]') : null
    const hp = svg.querySelector('.mc-hover')
    if (!hp) return
    if (!t) {
      hp.setAttribute('opacity', '0')
      return
    }
    const key = t.getAttribute('data-cell')
    hp.setAttribute('points', assetHoverPoints(key))
    hp.setAttribute('opacity', '1')
  }
  function onClick(e) {
    const t = e.target && e.target.closest ? e.target.closest('[data-cell]') : null
    if (!t) return
    const [x, y] = t.getAttribute('data-cell').split(',').map(Number)
    if (selected && selected[0] === x && selected[1] === y) selected = null
    else selected = [x, y]
    render(true)
  }
  function onLeave() {
    if (!svg) return
    const hp = svg.querySelector('.mc-hover')
    if (hp) hp.setAttribute('opacity', '0')
  }

  function render(onlyBoard) {
    if (!root) return
    const civ = lastCiv
    if (!civ) {
      root.classList.remove('is-finished')
      svg.innerHTML = ''
      topEl.innerHTML = ''
      for (const s of slots) s.innerHTML = ''
      feedEl.innerHTML = ''
      inspectEl.innerHTML = ''
      endEl.innerHTML = ''
      return
    }
    ctx = { ...ctx, civ }
    root.classList.toggle('is-finished', !!civ.finished)
    if (!onlyBoard) {
      topEl.innerHTML = topbarHtml(civ, ctx)
      for (const seat of SEATS) slots[seat].innerHTML = playerPanelHtml(civ, seat, ctx, currentDeltas[seat])
      endEl.innerHTML = endHtml(civ, ctx)
      const feedKey = `${civ.tick}|${civ.events.join('|')}|${civ.lastAction}`
      const shouldFlash = feedKey !== lastFeedKey
      lastFeedKey = feedKey
      feedEl.innerHTML = feedHtml(civ)
      if (shouldFlash) {
        feedEl.classList.remove('mc-flash')
        void feedEl.offsetWidth
        feedEl.classList.add('mc-flash')
      }
    }
    if (selected && (selected[0] < 0 || selected[1] < 0 || selected[0] >= (civ.cols || DEFAULT_COLS) || selected[1] >= (civ.rows || DEFAULT_ROWS))) {
      selected = null
    }
    svg.innerHTML = buildBoardSvg(civ, selected, onlyBoard ? [] : currentEffects)
    inspectEl.innerHTML = cellInfoHtml(civ, selected)
  }

  return {
    mount(host, c) {
      ctx = c || {}
      CTX_TEAM_LABELS = Array.isArray(ctx.teamLabels) ? ctx.teamLabels.slice() : []
      hostEl = host
      const uid = ++UID
      host.innerHTML =
        `<style data-mc-style="${uid}">${CSS}</style>` +
        `<div class="mc-root" data-sandbox="mini-civ-2v2">` +
          `<div class="mc-top"></div>` +
          `<div class="mc-stage">` +
            `<div class="mc-board-wrap"><svg class="mc-svg" viewBox="0 0 ${VIEW_W} ${VIEW_H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="方寸文明 2v2 2.5D 棋盘"></svg></div>` +
            `<div class="mc-col mc-col-left"><div class="mc-panel-slot mc-slot-0"></div><div class="mc-panel-slot mc-slot-1"></div></div>` +
            `<div class="mc-col mc-col-right"><div class="mc-panel-slot mc-slot-2"></div><div class="mc-panel-slot mc-slot-3"></div></div>` +
            `<div class="mc-feed"></div>` +
            `<div class="mc-inspect"></div>` +
            `<div class="mc-end"></div>` +
            `<div class="mc-fx-dom"></div>` +
          `</div>` +
        `</div>`
      root = host.querySelector('.mc-root')
      svg = root.querySelector('.mc-svg')
      topEl = root.querySelector('.mc-top')
      slots = [0, 1, 2, 3].map((s) => root.querySelector(`.mc-slot-${s}`))
      feedEl = root.querySelector('.mc-feed')
      inspectEl = root.querySelector('.mc-inspect')
      endEl = root.querySelector('.mc-end')
      fxDom = root.querySelector('.mc-fx-dom')
      svg.addEventListener('mousemove', onMove)
      svg.addEventListener('click', onClick)
      svg.addEventListener('mouseleave', onLeave)
      if (lastCiv) render(false)
    },
    update(frame) {
      if (!root) return
      const civ = frame && frame.extra && frame.extra.civ
      if (!civ) {
        clearBanners()
        currentEffects = []
        currentDeltas = [{}, {}, {}, {}]
        lastCiv = null
        render(false)
        endEl.innerHTML = `<div class="mc-empty"><b>方寸文明 2v2</b><span>等待对局开始…</span></div>`
        return
      }
      const prev = lastCiv
      ctx = { ...ctx, civ }
      const fb = diffFeedback(prev, civ)
      currentEffects = prev ? fb.fx : []
      currentDeltas = prev ? fb.deltas : [{}, {}, {}, {}]
      lastCiv = civ
      if (prev && fb.banners.length) queueBanners(fb.banners)
      if (prev && fb.shake) triggerShake()
      render(false)
    },
    seek(tick, frame) {
      if (frame) this.update(frame)
    },
    labels,
    destroy() {
      clearBanners()
      if (shakeTimer) clearTimeout(shakeTimer)
      shakeTimer = null
      if (svg) {
        svg.removeEventListener('mousemove', onMove)
        svg.removeEventListener('click', onClick)
        svg.removeEventListener('mouseleave', onLeave)
      }
      if (root && root.parentElement) root.parentElement.removeChild(root)
      root = null
      svg = null
      hostEl = null
      fxDom = null
      lastCiv = null
      selected = null
      lastFeedKey = ''
      currentEffects = []
      currentDeltas = [{}, {}, {}, {}]
    },
  }
}