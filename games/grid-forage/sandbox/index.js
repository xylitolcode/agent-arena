// 沙盘：grid-forage（board=grid2d 语义）。
// 契约 arena.sandbox@1。纯 DOM/SVG、零第三方依赖——渲染归游戏包自己维护；
// 平台仅在沙盘缺失/加载失败时回落 web/src/games/boards/grid2d.ts（fallback）。
export const contract = 'arena.sandbox@1'

const TARGET_PX = 352
const DEFAULT_SIZE = 16
const DEFAULT_PALETTE = [
  { r: 0x60, g: 0xa5, b: 0xfa },
  { r: 0xf4, g: 0x72, b: 0xb6 },
  { r: 0xfb, g: 0xbf, b: 0x24 },
  { r: 0xa7, g: 0x8b, b: 0xfa },
]
const ACTION_LABEL = {
  N: '上', S: '下', E: '右', W: '左',
  UP: '上', DOWN: '下', LEFT: '左', RIGHT: '右', STAY: '过',
}

function hexToRgb(hex) {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((hex || '').trim())
  if (!m) return null
  const v = parseInt(m[1], 16)
  return { r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255 }
}
function rgb(c) {
  return 'rgb(' + c.r + ',' + c.g + ',' + c.b + ')'
}

export function create() {
  let root = null
  let svg = null
  let size = DEFAULT_SIZE
  let cell = Math.round(TARGET_PX / DEFAULT_SIZE)
  let bg = { r: 11, g: 18, b: 32 }
  let line = { r: 30, g: 41, b: 59 }
  let foodColor = { r: 0x34, g: 0xd3, b: 0x99 }
  let palette = DEFAULT_PALETTE.slice()
  let last = null

  function draw(frame) {
    if (!svg) return
    if (!frame) {
      svg.innerHTML = ''
      return
    }
    const n = size
    const px = n * cell
    const parts = []
    parts.push('<rect x="0" y="0" width="' + px + '" height="' + px + '" rx="10" fill="' + rgb(bg) + '"/>')
    for (let c = 0; c <= n; c++) {
      const p = c * cell
      parts.push('<line x1="' + p + '" y1="0" x2="' + p + '" y2="' + px + '" stroke="' + rgb(line) + '" stroke-opacity="0.9" stroke-width="1"/>')
      parts.push('<line x1="0" y1="' + p + '" x2="' + px + '" y2="' + p + '" stroke="' + rgb(line) + '" stroke-opacity="0.9" stroke-width="1"/>')
    }
    const food = frame.food || []
    for (let i = 0; i < food.length; i++) {
      const fx = food[i][0]
      const fy = food[i][1]
      parts.push('<circle cx="' + (fx * cell + cell / 2) + '" cy="' + (fy * cell + cell / 2) + '" r="' + cell * 0.26 + '" fill="' + rgb(foodColor) + '"/>')
    }
    const players = frame.players || []
    for (let i = 0; i < players.length; i++) {
      const pl = players[i]
      const col = palette[pl.seat % palette.length]
      parts.push('<circle cx="' + (pl.pos[0] * cell + cell / 2) + '" cy="' + (pl.pos[1] * cell + cell / 2) + '" r="' + cell * 0.34 + '" fill="' + rgb(col) + '"/>')
    }
    svg.innerHTML = parts.join('')
  }

  return {
    mount(host, ctx) {
      const opts = ctx || {}
      size = opts.size > 0 ? opts.size : DEFAULT_SIZE
      cell = Math.max(18, Math.round(TARGET_PX / size))
      const st = opts.style || {}
      bg = hexToRgb(st.board) || { r: 11, g: 18, b: 32 }
      const prim = hexToRgb(st.primary)
      palette = [
        prim || DEFAULT_PALETTE[0],
        DEFAULT_PALETTE[1],
        DEFAULT_PALETTE[2],
        DEFAULT_PALETTE[3],
      ]
      const px = size * cell
      root = document.createElement('div')
      root.setAttribute('data-sandbox', 'grid2d')
      root.style.cssText = 'width:100%;display:flex;justify-content:center'
      svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
      svg.setAttribute('width', String(px))
      svg.setAttribute('height', String(px))
      svg.setAttribute('viewBox', '0 0 ' + px + ' ' + px)
      svg.setAttribute('style', 'max-width:100%;height:auto')
      root.appendChild(svg)
      host.appendChild(root)
      draw(last)
    },
    update(frame) {
      last = frame
      draw(frame)
    },
    seek(tick, frame) {
      if (frame) {
        last = frame
        draw(frame)
      }
    },
    destroy() {
      if (root && root.parentElement) root.parentElement.removeChild(root)
      root = null
      svg = null
    },
    labels: {
      score: '得分',
      action: (a) => ACTION_LABEL[a] || a,
      event: () => null,
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（原 board=grid2d 的 frameFrom* 逻辑，逐字搬来）----
export const adapt = {
  live(raw, ctx) {
    const f = raw || {}
    return {
      size: ctx.size,
      players: (f.players || []).map((p) => ({
        seat: p.seat,
        pos: [p.pos[0], p.pos[1]],
        score: p.score,
      })),
      food: (f.food || []).map((x) => [x[0], x[1]]),
    }
  },
  replay(rawTurn, ctx) {
    const players = []
    let food = []
    for (const o of rawTurn.obs || []) {
      const v = o.visible || {}
      if (v.players && v.players.length > 0 && players.length === 0) {
        for (const p of v.players) players.push({ seat: p.seat, pos: [p.pos[0], p.pos[1]], score: p.score })
      } else if (v.pos) {
        players.push({ seat: o.seat, pos: v.pos })
      }
      if (v.food && v.food.length === 0) food = v.food
    }
    return { size: ctx.size, players, food }
  },
}
