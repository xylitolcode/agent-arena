// dual-torch 沙盘（arena.sandbox@1 契约）
// 只从 frame.extra.dualTorch 读盘面渲染；不碰平台 store、不调后端接口。
export const contract = 'arena.sandbox@1'

const COLORS = {
  hero: ['#fbbf24', '#38bdf8'],
  heroInk: ['#1c1300', '#04121f'],
  lit: '#f59e0b',
  unlit: '#64748b',
  shard: '#a855f7',
  brute: '#f43f5e',
  cell: '#111c2f',
  cellLine: '#1f2b44',
}

const esc = (s) =>
  String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const kOf = (xy) => `${xy[0]},${xy[1]}`

function hpBar(hp, max, color, w) {
  const pct = Math.max(0, Math.min(100, (hp / Math.max(1, max)) * 100))
  return (
    `<div style="width:${w}px;height:3px;border-radius:2px;background:#1e293b;overflow:hidden">` +
    `<div style="width:${pct}%;height:100%;background:${color}"></div></div>`
  )
}

function render(dt, ctx) {
  const size = dt.size || 7
  const heroes = new Map(dt.heroes.map((h) => [kOf(h.pos), h]))
  const beacons = new Map(dt.beacons.map((b) => [kOf(b.pos), b]))
  const monsters = new Map(dt.monsters.map((m) => [kOf(m.pos), m]))
  const rocks = new Set(dt.rocks.map(kOf))
  const lit = dt.beacons.filter((b) => b.lit).length

  const status = dt.over
    ? dt.outcome === 'win'
      ? `<span style="color:#fbbf24;font-weight:700">守夜成功</span>`
      : `<span style="color:#fb7185;font-weight:700">守夜失败</span>`
    : `<span style="color:#94a3b8">守夜中</span>`

  const head =
    `<div style="display:flex;align-items:center;gap:12px;padding:8px 4px;font-size:12px;color:#94a3b8">` +
    `<span style="color:#f8fafc;font-weight:600;font-size:13px">${esc(ctx.name || '双炬')}</span>` +
    `<span>第 ${dt.tick} / ${dt.maxTicks} 拍</span>` +
    `<span style="color:${COLORS.lit}">灯塔 ${lit}/${dt.beacons.length}</span>` +
    `<span style="margin-left:auto">${status}</span></div>`

  const cells = []
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const k = `${x},${y}`
      const b = beacons.get(k)
      const h = heroes.get(k)
      const m = monsters.get(k)
      let bg = COLORS.cell
      let inner = ''
      if (rocks.has(k)) {
        inner +=
          `<div style="position:absolute;inset:18%;border-radius:4px;` +
          `background:repeating-linear-gradient(45deg,#334155,#334155 3px,#1e293b 3px,#1e293b 6px)"></div>`
      }
      if (b) {
        const c = b.lit ? COLORS.lit : COLORS.unlit
        if (b.lit) bg = '#2a1f0a'
        inner +=
          `<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center;` +
          `color:${c};font-size:14px;line-height:1;${b.lit ? `text-shadow:0 0 10px ${c};` : 'opacity:0.85'}">` +
          `${b.lit ? '✦' : '◇'}</div>`
      }
      if (h) {
        const c = COLORS.hero[h.seat] || '#94a3b8'
        const dead = !h.alive || h.hp <= 0
        inner +=
          `<div style="position:absolute;left:50%;top:48%;transform:translate(-50%,-50%);display:flex;flex-direction:column;` +
          `align-items:center;gap:2px;opacity:${dead ? 0.35 : 1}">` +
          hpBar(h.hp, h.maxHp || 5, c, 24) +
          `<div style="width:64%;aspect-ratio:1;border-radius:50%;background:${dead ? 'transparent' : c};` +
          `border:2px solid ${c};display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:700;` +
          `color:${dead ? c : COLORS.heroInk[h.seat] || '#000'}">${h.seat}</div></div>`
      }
      if (m) {
        const c = m.kind === 'brute' ? COLORS.brute : COLORS.shard
        const w = m.kind === 'brute' ? '66%' : '50%'
        inner +=
          `<div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:${w};aspect-ratio:1;` +
          `background:${c};clip-path:polygon(50% 0,100% 50%,50% 100%,0 50%);display:flex;align-items:center;` +
          `justify-content:center;font-size:9px;font-weight:700;color:#fff;text-shadow:0 1px 2px #000">${m.hp}</div>`
      }
      cells.push(
        `<div style="position:relative;aspect-ratio:1;border-radius:5px;background:${bg};` +
          `box-shadow:inset 0 0 0 1px ${COLORS.cellLine}">${inner}</div>`,
      )
    }
  }

  const grid =
    `<div style="display:grid;grid-template-columns:repeat(${size},minmax(0,1fr));gap:3px;background:#0b1220;` +
    `padding:6px;border-radius:10px;max-width:${size * 44}px;margin:0 auto">${cells.join('')}</div>`

  const legend =
    `<div style="display:flex;flex-wrap:wrap;gap:10px;padding:8px 4px 0;font-size:11px;color:#94a3b8">` +
    `<span style="color:${COLORS.hero[0]}">● 0 号</span>` +
    `<span style="color:${COLORS.hero[1]}">● 1 号</span>` +
    `<span style="color:${COLORS.lit}">✦ 亮灯</span>` +
    `<span>◇ 暗灯</span>` +
    `<span style="color:${COLORS.shard}">◆ 影仆 2 血</span>` +
    `<span style="color:${COLORS.brute}">◆ 影卫 5 血</span></div>`

  const events = (dt.events || []).slice(-4)
  const log =
    `<div style="margin-top:6px;min-height:50px;padding:6px 8px;border-radius:8px;background:#0b1220;` +
    `font-size:12px;line-height:1.55;color:#cbd5e1">` +
    (events.length
      ? events.map((e) => `<div>${esc(e)}</div>`).join('')
      : `<div style="color:#64748b">守夜开始：点亮三座灯塔，别让两人都倒下。</div>`) +
    `</div>`

  return head + grid + legend + log
}

export function create() {
  let root = null
  let ctx = {}

  return {
    mount(host, c) {
      ctx = c || {}
      host.innerHTML =
        `<div data-sandbox="dual-torch" style="width:100%;font-family:system-ui,sans-serif;color:#e2e8f0"></div>`
      root = host.firstElementChild
    },
    update(frame) {
      if (!root) return
      const dt = frame && frame.extra && frame.extra.dualTorch
      if (!dt) {
        root.innerHTML = `<div style="padding:24px;color:#94a3b8;font-size:12px">等待对局…</div>`
        return
      }
      root.innerHTML = render(dt, ctx)
    },
    seek(tick, frame) {
      if (frame) this.update(frame)
    },
    labels: {
      action: (raw) => {
        if (typeof raw !== 'string') return raw
        if (raw.startsWith('MOVE:')) return { 'MOVE:N': '北移', 'MOVE:S': '南移', 'MOVE:E': '东移', 'MOVE:W': '西移' }[raw] || raw
        if (raw.startsWith('ATTACK:')) return `攻击 ${raw.slice(7)}`
        return { LIGHT: '点灯', GUARD: '挡刀', WAIT: '待机', STAY: '待机' }[raw] || raw
      },
      score: '炬分',
      event: (raw) => raw,
    },
    destroy() {
      if (root && root.parentElement) root.parentElement.removeChild(root)
      root = null
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame -------------------------------------------
function toFrame(raw, fallbackTick) {
  if (!raw || !Array.isArray(raw.heroes) || raw.size == null) return null
  // live 帧的 tick 在顶层；回放的 visible 里没有 tick，靠所在 turn 的 t 补
  const tick = raw.tick != null ? Number(raw.tick) || 0 : Number(fallbackTick) || 0
  const heroes = (raw.heroes || []).map((h) => ({
    seat: Number(h.seat) || 0,
    pos: [Number(h.pos[0]) || 0, Number(h.pos[1]) || 0],
    hp: Number(h.hp) || 0,
    maxHp: Number(h.max_hp) || 5,
    alive: h.alive != null ? !!h.alive : Number(h.hp) > 0,
  }))
  const beacons = (raw.beacons || []).map((b) => ({
    id: String(b.id || ''),
    pos: [Number(b.pos[0]) || 0, Number(b.pos[1]) || 0],
    lit: !!b.lit,
  }))
  const monsters = (raw.monsters || []).map((m) => ({
    id: String(m.id || ''),
    kind: m.kind === 'brute' ? 'brute' : 'shard',
    pos: [Number(m.pos[0]) || 0, Number(m.pos[1]) || 0],
    hp: Number(m.hp) || 0,
    maxHp: Number(m.max_hp) || (m.kind === 'brute' ? 5 : 2),
  }))
  return {
    size: Number(raw.size) || 7,
    tick,
    maxTicks: Number(raw.max_ticks) || 0,
    heroes,
    beacons,
    monsters,
    rocks: (raw.rocks || []).map((r) => [Number(r[0]) || 0, Number(r[1]) || 0]),
    events: Array.isArray(raw.events) ? raw.events.map(String) : [],
    over: !!raw.over || raw.type === 'end',
    outcome: raw.outcome || raw.team_outcome || '',
  }
}

export const adapt = {
  live(raw, ctx) {
    const dt = toFrame(raw)
    if (!dt) {
      if (raw && raw.type === 'end') {
        return { size: (ctx && ctx.size) || 7, players: [], food: [], extra: {} }
      }
      throw new Error('dual-torch: 认不出的实时帧')
    }
    return { size: dt.size, players: [], food: [], turn: dt.tick, extra: { dualTorch: dt } }
  },
  replay(rawTurn, ctx) {
    const turnTick = rawTurn && rawTurn.t != null ? Number(rawTurn.t) : null
    for (const o of (rawTurn && rawTurn.obs) || []) {
      const dt = toFrame(o && o.visible, turnTick)
      if (dt) return { size: dt.size, players: [], food: [], turn: dt.tick, extra: { dualTorch: dt } }
    }
    throw new Error('dual-torch: 回放帧里没有盘面')
  },
}