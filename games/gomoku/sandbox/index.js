// 沙盘：gomoku（board=gomoku 语义）。
// 契约 arena.sandbox@1。纯 DOM/SVG、零第三方依赖——渲染归游戏包自己维护；
// 平台仅在沙盘缺失/加载失败时回落 web/src/games/boards/gomoku.ts（fallback）。
export const contract = 'arena.sandbox@1'

const TARGET_PX = 352
const DEFAULT_SIZE = 15

function hexToRgb(hex, fallback) {
  const m = /^#?([0-9a-fA-F]{6})$/.exec((hex || '').trim())
  if (!m) return fallback
  const v = parseInt(m[1], 16)
  return { r: (v >> 16) & 255, g: (v >> 8) & 255, b: v & 255 }
}
function rgb(c) {
  return 'rgb(' + c.r + ',' + c.g + ',' + c.b + ')'
}
function emptyBoard(n) {
  const rows = []
  for (let i = 0; i < n; i++) rows.push('.'.repeat(n))
  return rows
}

export function create() {
  let root = null
  let svg = null
  let size = DEFAULT_SIZE
  let cell = Math.round(TARGET_PX / DEFAULT_SIZE)
  let wood = { r: 0xd9, g: 0xb3, b: 0x82 }
  let line = { r: 0x7a, g: 0x5a, b: 0x34 }
  let primary = { r: 0xe8, g: 0xb0, b: 0x4b }
  let last = null

  function draw(frame) {
    if (!svg) return
    if (!frame) {
      svg.innerHTML = ''
      return
    }
    const n = size
    const px = n * cell
    const board = frame.board && frame.board.length ? frame.board : emptyBoard(n)
    const lo = cell / 2
    const hi = px - cell / 2
    const parts = []
    parts.push('<rect x="0" y="0" width="' + px + '" height="' + px + '" rx="10" fill="' + rgb(wood) + '"/>')
    for (let i = 0; i < n; i++) {
      const p = lo + i * cell
      parts.push('<line x1="' + lo + '" y1="' + p + '" x2="' + hi + '" y2="' + p + '" stroke="' + rgb(line) + '" stroke-opacity="0.85" stroke-width="1"/>')
      parts.push('<line x1="' + p + '" y1="' + lo + '" x2="' + p + '" y2="' + hi + '" stroke="' + rgb(line) + '" stroke-opacity="0.85" stroke-width="1"/>')
    }
    const stars = n === 15 ? [3, 7, 11] : n >= 9 ? [2, Math.floor(n / 2), n - 3] : [Math.floor(n / 2)]
    for (let a = 0; a < stars.length; a++) {
      for (let b = 0; b < stars.length; b++) {
        parts.push('<circle cx="' + (lo + stars[a] * cell) + '" cy="' + (lo + stars[b] * cell) + '" r="' + Math.max(2, cell * 0.07) + '" fill="' + rgb(line) + '"/>')
      }
    }
    if (frame.winLine && frame.winLine.length >= 2) {
      const first = frame.winLine[0]
      const lastPt = frame.winLine[frame.winLine.length - 1]
      parts.push('<line x1="' + (lo + first[0] * cell) + '" y1="' + (lo + first[1] * cell) + '" x2="' + (lo + lastPt[0] * cell) + '" y2="' + (lo + lastPt[1] * cell) + '" stroke="' + rgb(primary) + '" stroke-opacity="0.55" stroke-width="' + Math.max(3, cell * 0.16) + '" stroke-linecap="round"/>')
    }
    for (let y = 0; y < n; y++) {
      const row = board[y] || ''
      for (let x = 0; x < n; x++) {
        const ch = row[x]
        if (ch !== 'B' && ch !== 'W') continue
        const cx = lo + x * cell
        const cy = lo + y * cell
        const r = cell * 0.42
        const fill = ch === 'B' ? 'rgb(22,22,22)' : 'rgb(242,239,230)'
        const stroke = ch === 'B' ? 'rgba(0,0,0,0.9)' : 'rgba(185,179,165,0.9)'
        parts.push('<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="' + fill + '" stroke="' + stroke + '" stroke-width="1"/>')
      }
    }
    if (frame.lastMove) {
      parts.push('<circle cx="' + (lo + frame.lastMove[0] * cell) + '" cy="' + (lo + frame.lastMove[1] * cell) + '" r="' + Math.max(2, cell * 0.12) + '" fill="' + rgb(primary) + '"/>')
    }
    svg.innerHTML = parts.join('')
  }

  return {
    mount(host, ctx) {
      const opts = ctx || {}
      size = opts.size > 0 ? opts.size : DEFAULT_SIZE
      cell = Math.max(18, Math.round(TARGET_PX / size))
      const st = opts.style || {}
      wood = hexToRgb(st.board, { r: 0xd9, g: 0xb3, b: 0x82 })
      primary = hexToRgb(st.primary, { r: 0xe8, g: 0xb0, b: 0x4b })
      const px = size * cell
      root = document.createElement('div')
      root.setAttribute('data-sandbox', 'gomoku')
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
      event: () => null,
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（原 board=gomoku 的 frameFrom* 逻辑，逐字搬来）----
function frameFromVisible(v, fallbackSize) {
  const size = Number(v && v.size) > 0 ? Number(v.size) : fallbackSize
  return {
    size,
    players: [],
    food: [],
    board: v && v.board && v.board.length ? v.board : emptyBoard(size),
    lastMove: v && v.last_move != null ? v.last_move : null,
    winLine: (v && v.win_line) || [],
    turn: v ? v.turn : undefined,
  }
}
export const adapt = {
  live(raw, ctx) {
    return frameFromVisible(raw, ctx.size)
  },
  replay(rawTurn, ctx) {
    for (const o of rawTurn.obs || []) {
      if (o.visible && o.visible.board && o.visible.board.length) return frameFromVisible(o.visible, ctx.size)
    }
    return frameFromVisible(undefined, ctx.size)
  },
}
