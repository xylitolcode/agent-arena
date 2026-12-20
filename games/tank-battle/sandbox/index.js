// 坦克大战沙盘（契约 arena.sandbox@1）。
// 纯 Canvas 2D、零第三方依赖。数据只来自 frame.extra.tb（adapt 归一），
// 不碰平台 store、不调后端接口。俯视 13×13，坦克/子弹做补间，迷雾与残影、基地血量、爆炸特效。
export const contract = 'arena.sandbox@1'

const PAL = {
  board: '#141a24',
  cellPlain: '#1b2531',
  cellAlt: '#182230',
  grid: 'rgba(120,150,180,0.10)',
  brick: '#a04a30',
  brickLine: 'rgba(30,14,8,0.55)',
  steel: '#5f6f80',
  steelHi: 'rgba(200,220,240,0.5)',
  water: '#1f4a6b',
  waterHi: 'rgba(150,210,240,0.35)',
  forest: '#20402c',
  forestDot: '#2f6b45',
  seat: ['#e0533d', '#3d8ee0'],
  seatDark: ['#8c2c1f', '#215a94'],
  seatSoft: ['#ffb4a0', '#a9d2ff'],
  hud: 'rgba(10,14,20,0.86)',
  text: '#dfe7f0',
  dim: '#8798ab',
  ghost: '#c9a94b',
  warn: '#ffcf5c',
}
const ANIM_MS = 150

function num(v, d) {
  const n = Number(v)
  return Number.isFinite(n) ? n : d
}
function clamp(v, a, b) { return v < a ? a : v > b ? b : v }
function lerp(a, b, t) { return a + (b - a) * t }

function normTank(t) {
  if (!t || typeof t !== 'object') return null
  return {
    seat: num(t.seat, 0), x: num(t.x, 0), y: num(t.y, 0),
    dir: typeof t.dir === 'string' ? t.dir : 'N',
    hp: num(t.hp, 0), lives: num(t.lives, 0),
    alive: t.alive !== false, respawn: num(t.respawn, 0),
  }
}
function normBase(b) {
  return {
    seat: num(b.seat, 0), x: num(b.x, 0), y: num(b.y, 0),
    hp: num(b.hp, 0), maxHp: num(b.max_hp != null ? b.max_hp : b.maxHp, 6),
    alive: b.alive !== false,
  }
}

function buildTB(f) {
  const src = f && typeof f === 'object' ? f : {}
  const size = num(src.size, 13)
  const spectator = src.spectator === true || (Array.isArray(src.tanks) && src.tanks.length === 2)
  let tanks = [null, null]
  let ghost = null
  let mySeat = -1
  if (spectator) {
    const ts = (src.tanks || []).map(normTank)
    tanks[0] = ts[0] || null
    tanks[1] = ts[1] || null
  } else {
    mySeat = num(src.you, 0) === 1 ? 1 : 0
    const priv = (src.private && typeof src.private === 'object') ? src.private : {}
    tanks[mySeat] = normTank(src.you_tank) || normTank(priv.tank)
    const seen = src.enemy_seen === true || !!src.enemy_tank
    tanks[1 - mySeat] = seen ? normTank(src.enemy_tank) : null
    ghost = (src.enemy_ghost && typeof src.enemy_ghost === 'object') ? {
      x: num(src.enemy_ghost.x, 0), y: num(src.enemy_ghost.y, 0),
      dir: typeof src.enemy_ghost.dir === 'string' ? src.enemy_ghost.dir : 'N',
      beat: num(src.enemy_ghost.beat, -1),
    } : null
  }
  return {
    size,
    beat: num(src.beat, num(src.tick, 0)),
    maxBeats: num(src.max_beats, 90),
    suddenDeath: src.sudden_death === true,
    spectator, mySeat, ghost,
    map: Array.isArray(src.map) ? src.map.slice() : [],
    bases: Array.isArray(src.bases) ? src.bases.map(normBase) : [],
    tanks,
    bullets: Array.isArray(src.bullets) ? src.bullets.map((b) => ({
      x: num(b.x, 0), y: num(b.y, 0), dir: typeof b.dir === 'string' ? b.dir : 'N', seat: num(b.seat, 0),
    })) : [],
    events: Array.isArray(src.last_events) ? src.last_events.slice() : [],
    kills: Array.isArray(src.kills) ? src.kills.slice() : null,
  }
}
function wrap(tb) {
  return { size: tb.size, players: [], food: [], extra: { tb } }
}

export const adapt = {
  live(raw) { return wrap(buildTB(raw || {})) },
  replay(rawTurn) {
    const rt = rawTurn || {}
    if (rt.spectator && rt.spectator.visible) return wrap(buildTB(rt.spectator.visible))
    for (const o of rt.obs || []) {
      if (o && o.visible && (o.visible.map || o.visible.tanks)) {
        const merged = Object.assign({}, o.visible, { you: o.seat, private: o.private })
        return wrap(buildTB(merged))
      }
    }
    return wrap(buildTB({}))
  },
}

export function create() {
  let hostEl = null
  let wrapEl = null
  let canvas = null
  let g = null
  let dpr = 1
  let cur = null
  let prevTanks = [null, null]
  let cell = 24
  let pad = 14
  let hudH = 46
  let W = 0, H = 0
  let t0 = 0
  let fx = []
  let shakeT0 = 0
  let raf = 0

  const cX = (x) => pad + x * cell + cell / 2
  const cY = (y) => hudH + pad + y * cell + cell / 2

  function layout() {
    const N = cur ? cur.size : 13
    const availW = Math.min((hostEl && hostEl.clientWidth) || 720, 760)
    cell = Math.max(12, Math.floor((availW - pad * 2) / N))
    W = cell * N + pad * 2
    H = cell * N + pad * 2 + hudH
    dpr = Math.min((window.devicePixelRatio || 1), 2)
    canvas.width = Math.round(W * dpr)
    canvas.height = Math.round(H * dpr)
    canvas.style.width = W + 'px'
    canvas.style.height = H + 'px'
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
  }

  function roundRect(x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2)
    g.beginPath()
    g.moveTo(x + rr, y)
    g.arcTo(x + w, y, x + w, y + h, rr)
    g.arcTo(x + w, y + h, x, y + h, rr)
    g.arcTo(x, y + h, x, y, rr)
    g.arcTo(x, y, x + w, y, rr)
    g.closePath()
  }

  function drawCell(x, y, ch) {
    const px = pad + x * cell
    const py = hudH + pad + y * cell
    if (ch === 'B') {
      g.fillStyle = PAL.brick
      g.fillRect(px, py, cell, cell)
      g.strokeStyle = PAL.brickLine
      g.lineWidth = Math.max(1, cell * 0.06)
      const h2 = cell / 2
      g.beginPath()
      g.moveTo(px, py + h2); g.lineTo(px + cell, py + h2)
      g.moveTo(px + h2, py); g.lineTo(px + h2, py + h2)
      g.moveTo(px, py + h2); g.lineTo(px, py + cell)
      g.moveTo(px + cell, py + h2); g.lineTo(px + cell, py + cell)
      g.stroke()
    } else if (ch === '#') {
      g.fillStyle = PAL.steel
      g.fillRect(px, py, cell, cell)
      g.strokeStyle = PAL.steelHi
      g.lineWidth = Math.max(1, cell * 0.07)
      g.strokeRect(px + cell * 0.16, py + cell * 0.16, cell * 0.68, cell * 0.68)
    } else if (ch === '~') {
      g.fillStyle = PAL.water
      g.fillRect(px, py, cell, cell)
      g.strokeStyle = PAL.waterHi
      g.lineWidth = Math.max(1, cell * 0.05)
      g.beginPath()
      for (let k = 0; k < 2; k++) {
        const yy = py + cell * (0.35 + k * 0.35)
        g.moveTo(px + cell * 0.15, yy)
        g.quadraticCurveTo(px + cell * 0.5, yy - cell * 0.12, px + cell * 0.85, yy)
      }
      g.stroke()
    } else if (ch === 'T') {
      g.fillStyle = PAL.forest
      g.fillRect(px, py, cell, cell)
      g.fillStyle = PAL.forestDot
      const r = cell * 0.16
      const spots = [[0.32, 0.34], [0.66, 0.5], [0.4, 0.7]]
      for (const s of spots) {
        g.beginPath()
        g.arc(px + cell * s[0], py + cell * s[1], r, 0, Math.PI * 2)
        g.fill()
      }
    } else {
      const odd = (x + y) % 2 === 0
      g.fillStyle = odd ? PAL.cellPlain : PAL.cellAlt
      g.fillRect(px, py, cell, cell)
      g.strokeStyle = PAL.grid
      g.lineWidth = 1
      g.strokeRect(px + 0.5, py + 0.5, cell - 1, cell - 1)
    }
  }

  function drawBase(b) {
    const px = pad + b.x * cell
    const py = hudH + pad + b.y * cell
    const col = PAL.seat[b.seat === 1 ? 1 : 0]
    const soft = PAL.seatSoft[b.seat === 1 ? 1 : 0]
    g.save()
    if (!b.alive) {
      g.globalAlpha = 0.5
      g.fillStyle = '#3a3f47'
      roundRect(px + cell * 0.12, py + cell * 0.12, cell * 0.76, cell * 0.76, cell * 0.14)
      g.fill()
      g.strokeStyle = '#8a8f98'; g.lineWidth = 2
      g.beginPath()
      g.moveTo(px + cell * 0.28, py + cell * 0.28); g.lineTo(px + cell * 0.72, py + cell * 0.72)
      g.moveTo(px + cell * 0.72, py + cell * 0.28); g.lineTo(px + cell * 0.28, py + cell * 0.72)
      g.stroke()
      g.restore()
      return
    }
    g.shadowColor = col; g.shadowBlur = cell * 0.3
    g.fillStyle = PAL.seatDark[b.seat === 1 ? 1 : 0]
    roundRect(px + cell * 0.1, py + cell * 0.1, cell * 0.8, cell * 0.8, cell * 0.16)
    g.fill()
    g.shadowBlur = 0
    g.fillStyle = col
    // 简易"鹰"徽：三角 + 横杠
    g.beginPath()
    g.moveTo(px + cell * 0.5, py + cell * 0.24)
    g.lineTo(px + cell * 0.74, py + cell * 0.68)
    g.lineTo(px + cell * 0.26, py + cell * 0.68)
    g.closePath()
    g.fill()
    g.fillStyle = soft
    g.fillRect(px + cell * 0.34, py + cell * 0.5, cell * 0.32, cell * 0.08)
    // HP 分格
    const seg = b.maxHp || 6
    for (let i = 0; i < seg; i++) {
      g.fillStyle = i < b.hp ? col : 'rgba(255,255,255,0.14)'
      const sw = (cell * 0.8) / seg
      g.fillRect(px + cell * 0.1 + i * sw, py + cell * 0.9, sw * 0.82, cell * 0.06)
    }
    g.restore()
  }

  function drawGhost(gh) {
    if (!gh) return
    const x = cX(gh.x), y = cY(gh.y)
    g.save()
    g.globalAlpha = 0.7
    g.strokeStyle = PAL.ghost
    g.setLineDash([4, 3])
    g.lineWidth = 2
    g.beginPath()
    g.arc(x, y, cell * 0.34, 0, Math.PI * 2)
    g.stroke()
    g.setLineDash([])
    g.fillStyle = PAL.ghost
    g.font = Math.round(cell * 0.5) + 'px system-ui, sans-serif'
    g.textAlign = 'center'; g.textBaseline = 'middle'
    g.fillText('?', x, y + cell * 0.02)
    g.restore()
  }

  function drawTank(t, alpha, prevPos, highlight) {
    if (!t) return
    const baseX = prevPos ? lerp(prevPos.x, t.x, alpha) : t.x
    const baseY = prevPos ? lerp(prevPos.y, t.y, alpha) : t.y
    const x = cX(baseX), y = cY(baseY)
    const col = PAL.seat[t.seat === 1 ? 1 : 0]
    const dark = PAL.seatDark[t.seat === 1 ? 1 : 0]
    if (!t.alive) {
      g.save()
      g.globalAlpha = 0.45
      g.strokeStyle = PAL.dim; g.lineWidth = 2
      g.beginPath(); g.arc(x, y, cell * 0.22, 0, Math.PI * 2); g.stroke()
      if (t.respawn > 0) {
        g.fillStyle = PAL.dim; g.font = Math.round(cell * 0.34) + 'px system-ui, sans-serif'
        g.textAlign = 'center'; g.textBaseline = 'middle'
        g.fillText(String(t.respawn), x, y)
      }
      g.restore()
      return
    }
    g.save()
    // 阴影
    g.fillStyle = 'rgba(0,0,0,0.35)'
    g.beginPath(); g.ellipse(x, y + cell * 0.16, cell * 0.34, cell * 0.16, 0, 0, Math.PI * 2); g.fill()
    if (highlight) {
      g.strokeStyle = PAL.seatSoft[t.seat === 1 ? 1 : 0]
      g.globalAlpha = 0.9
      g.lineWidth = 2
      g.beginPath(); g.arc(x, y, cell * 0.42, 0, Math.PI * 2); g.stroke()
      g.globalAlpha = 1
    }
    // 炮管
    const dv = { N: [0, -1], E: [1, 0], S: [0, 1], W: [-1, 0] }[t.dir] || [0, -1]
    g.strokeStyle = dark
    g.lineWidth = Math.max(3, cell * 0.16)
    g.lineCap = 'round'
    g.beginPath(); g.moveTo(x, y)
    g.lineTo(x + dv[0] * cell * 0.5, y + dv[1] * cell * 0.5)
    g.stroke()
    // 车体
    g.fillStyle = col
    roundRect(x - cell * 0.3, y - cell * 0.3, cell * 0.6, cell * 0.6, cell * 0.14)
    g.fill()
    g.fillStyle = PAL.seatSoft[t.seat === 1 ? 1 : 0]
    roundRect(x - cell * 0.16, y - cell * 0.16, cell * 0.32, cell * 0.32, cell * 0.08)
    g.fill()
    // 血量点
    const maxHp = 3
    for (let i = 0; i < maxHp; i++) {
      g.fillStyle = i < t.hp ? col : 'rgba(255,255,255,0.18)'
      g.beginPath(); g.arc(x - cell * 0.22 + i * cell * 0.22, y + cell * 0.36, cell * 0.05, 0, Math.PI * 2); g.fill()
    }
    g.restore()
  }

  function drawBullet(b) {
    const x = cX(b.x), y = cY(b.y)
    const col = PAL.seatSoft[b.seat === 1 ? 1 : 0]
    const dv = { N: [0, -1], E: [1, 0], S: [0, 1], W: [-1, 0] }[b.dir] || [0, -1]
    g.save()
    // 拖尾
    g.strokeStyle = col; g.globalAlpha = 0.35; g.lineWidth = Math.max(2, cell * 0.1)
    g.beginPath(); g.moveTo(x, y); g.lineTo(x - dv[0] * cell * 0.4, y - dv[1] * cell * 0.4); g.stroke()
    g.globalAlpha = 1
    g.fillStyle = col; g.shadowColor = col; g.shadowBlur = cell * 0.3
    g.beginPath(); g.arc(x, y, Math.max(2.5, cell * 0.12), 0, Math.PI * 2); g.fill()
    g.restore()
  }

  function drawFx(now) {
    fx = fx.filter((e) => now - e.t0 < 520)
    for (const e of fx) {
      const age = (now - e.t0) / 520
      const x = cX(e.x), y = cY(e.y)
      g.save()
      g.globalAlpha = (1 - age) * 0.9
      if (e.kind === 'boom') {
        g.strokeStyle = e.color; g.lineWidth = 3
        g.beginPath(); g.arc(x, y, cell * (0.2 + age * 0.9), 0, Math.PI * 2); g.stroke()
        g.fillStyle = e.color
        g.beginPath(); g.arc(x, y, cell * 0.36 * (1 - age), 0, Math.PI * 2); g.fill()
      } else if (e.kind === 'hit') {
        g.fillStyle = e.color
        const n = 6
        for (let i = 0; i < n; i++) {
          const a = (i / n) * Math.PI * 2
          const rr = cell * (0.15 + age * 0.5)
          g.beginPath(); g.arc(x + Math.cos(a) * rr, y + Math.sin(a) * rr, Math.max(1.5, cell * 0.05 * (1 - age)), 0, Math.PI * 2); g.fill()
        }
      }
      g.restore()
    }
  }

  function drawHud() {
    g.save()
    g.fillStyle = PAL.hud
    g.fillRect(0, 0, W, hudH)
    g.textBaseline = 'middle'
    // 左右基地血条
    const seatLabel = (s) => (cur && cur.mySeat === s ? '你' : (s === 0 ? '红' : '蓝'))
    const drawSide = (s, x0, align) => {
      const b = (cur.bases || []).find((bb) => bb.seat === s)
      const col = PAL.seat[s === 1 ? 1 : 0]
      g.fillStyle = col
      g.font = 'bold ' + Math.round(hudH * 0.34) + 'px system-ui, sans-serif'
      g.textAlign = align
      const label = seatLabel(s) + ' 基地'
      g.fillText(label, x0, hudH * 0.36)
      // 血条
      const bw = 120, bh = 8
      const bx = align === 'left' ? x0 : x0 - bw
      const by = hudH * 0.62
      g.fillStyle = 'rgba(255,255,255,0.14)'
      roundRect(bx, by, bw, bh, 4); g.fill()
      if (b) {
        g.fillStyle = col
        roundRect(bx, by, bw * clamp(b.hp / (b.maxHp || 6), 0, 1), bh, 4); g.fill()
      }
    }
    drawSide(0, pad, 'left')
    drawSide(1, W - pad, 'right')
    // 中央 beat / sudden death
    g.textAlign = 'center'
    g.fillStyle = PAL.text
    g.font = 'bold ' + Math.round(hudH * 0.34) + 'px ui-monospace, monospace'
    const beat = cur ? cur.beat : 0
    const maxB = cur ? cur.maxBeats : 90
    g.fillText('B ' + beat + ' / ' + maxB, W / 2, hudH * 0.38)
    if (cur && cur.suddenDeath) {
      g.fillStyle = PAL.warn
      g.font = 'bold ' + Math.round(hudH * 0.24) + 'px system-ui, sans-serif'
      g.fillText('SUDDEN DEATH', W / 2, hudH * 0.74)
    } else if (cur) {
      g.fillStyle = PAL.dim
      g.font = Math.round(hudH * 0.22) + 'px system-ui, sans-serif'
      g.fillText('同步节拍 · 拆基地取胜', W / 2, hudH * 0.74)
    }
    g.restore()
  }

  function draw(now) {
    if (!cur || !g) return
    const alpha = t0 ? clamp((now - t0) / ANIM_MS, 0, 1) : 1
    // 屏幕震动（基地受损）
    let ox = 0, oy = 0
    if (shakeT0) {
      const sa = clamp((now - shakeT0) / 260, 0, 1)
      if (sa < 1) { ox = (Math.random() - 0.5) * cell * 0.5 * (1 - sa); oy = (Math.random() - 0.5) * cell * 0.5 * (1 - sa) }
    }
    g.save()
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
    g.clearRect(0, 0, W, H)
    g.fillStyle = PAL.board
    g.fillRect(0, 0, W, H)
    g.translate(ox, oy)
    const N = cur.size
    for (let y = 0; y < N; y++) {
      const row = cur.map[y] || ''
      for (let x = 0; x < N; x++) drawCell(x, y, row[x] || '.')
    }
    for (const b of cur.bases) drawBase(b)
    drawGhost(cur.ghost)
    for (let s = 0; s < 2; s++) {
      const t = cur.tanks[s]
      if (!t) continue
      drawTank(t, alpha, prevTanks[s], !cur.spectator && cur.mySeat === s)
    }
    for (const b of cur.bullets) drawBullet(b)
    drawFx(now)
    g.restore()
    drawHud()
  }

  function detectFx(prev, next) {
    const now = performance.now()
    if (!next) return
    for (let s = 0; s < 2; s++) {
      const a = prev && prev.tanks ? prev.tanks[s] : null
      const b = next.tanks ? next.tanks[s] : null
      const col = PAL.seatSoft[s === 1 ? 1 : 0]
      if (a && b) {
        if (b.alive && b.hp < a.hp) fx.push({ kind: 'hit', x: b.x, y: b.y, color: col, t0: now })
        if (!b.alive && a.alive) fx.push({ kind: 'boom', x: a.x, y: a.y, color: PAL.seat[s === 1 ? 1 : 0], t0: now })
      }
    }
    if (prev && prev.bases) {
      for (const nb of next.bases || []) {
        const ob = (prev.bases || []).find((x) => x.seat === nb.seat)
        if (ob && nb.hp < ob.hp) {
          fx.push({ kind: 'boom', x: nb.x, y: nb.y, color: PAL.seat[nb.seat === 1 ? 1 : 0], t0: now })
          shakeT0 = now
        }
      }
    }
  }

  function loop(now) {
    draw(now)
    raf = requestAnimationFrame(loop)
  }

  return {
    mount(host, ctx) {
      hostEl = host
      wrapEl = document.createElement('div')
      wrapEl.setAttribute('data-sandbox', 'tank-battle')
      wrapEl.style.cssText = 'width:100%;display:flex;justify-content:center'
      canvas = document.createElement('canvas')
      canvas.style.cssText = 'max-width:100%;height:auto;border-radius:10px;display:block'
      wrapEl.appendChild(canvas)
      host.appendChild(wrapEl)
      g = canvas.getContext('2d')
      layout()
      if (!raf) raf = requestAnimationFrame(loop)
    },
    update(frame) {
      if (!frame || !frame.extra || !frame.extra.tb) return
      const next = frame.extra.tb
      const prev = cur
      // 用上一帧的目标位置作为补间起点
      prevTanks = prev ? [prev.tanks[0] ? { x: prev.tanks[0].x, y: prev.tanks[0].y } : null,
        prev.tanks[1] ? { x: prev.tanks[1].x, y: prev.tanks[1].y } : null] : [null, null]
      cur = next
      detectFx(prev, next)
      if (!W || (prev && prev.size !== next.size)) layout()
      t0 = performance.now()
    },
    seek(tick, frame) {
      if (frame && frame.extra && frame.extra.tb) {
        cur = frame.extra.tb
        prevTanks = [null, null]
        W = 0
        layout()
        t0 = 0
        draw(performance.now())
      }
    },
    destroy() {
      if (raf) cancelAnimationFrame(raf)
      raf = 0
      if (wrapEl && wrapEl.parentElement) wrapEl.parentElement.removeChild(wrapEl)
      wrapEl = null; canvas = null; g = null; cur = null; hostEl = null
    },
    labels: {
      score: '基地血',
      action: (a) => a,
      event: (raw) => raw,
    },
  }
}
