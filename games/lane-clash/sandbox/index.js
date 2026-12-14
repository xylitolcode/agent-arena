// lane-clash 最小沙盘（arena.sandbox@1 试点）
// 只从 update(frame).extra.moba 读盘面渲染，不碰平台 store、不调后端接口。
export const contract = 'arena.sandbox@1'

const COLORS = ['#38bdf8', '#fb7185']
const esc = (s) =>
  String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

function bar(hp, max, color, w) {
  const pct = Math.max(0, Math.min(100, (hp / Math.max(1, max)) * 100))
  return (
    `<div style="width:${w}px;height:4px;border-radius:2px;background:#1e293b">` +
    `<div style="width:${pct}%;height:100%;border-radius:2px;background:${color}"></div></div>`
  )
}

export function create() {
  let root = null
  let ctx = {}

  function render(m) {
    const teams = ctx.teamLabels && ctx.teamLabels.length ? ctx.teamLabels : ['蓝队', '红队']
    const base = (t) => (m.structures.find((s) => s.team === t && s.kind === 'base') || {}).hp || 0
    const winner =
      m.winnerTeam == null
        ? ''
        : `<span style="color:${COLORS[m.winnerTeam]};font-weight:600">${esc(
            teams[m.winnerTeam] || '队伍' + (m.winnerTeam + 1),
          )}获胜</span>`
    const pct = (pos) => (pos / Math.max(1, m.length - 1)) * 100
    const head =
      `<div style="display:flex;gap:16px;align-items:center;padding:8px 12px;font-size:12px;color:#94a3b8">` +
      `<span style="color:#e2e8f0;font-weight:600">${esc(ctx.name || '')}</span>` +
      `<span>tick ${m.tick}${m.maxTicks ? '/' + m.maxTicks : ''}</span>` +
      `<span style="color:${COLORS[0]}">${esc(teams[0] || '蓝队')}基地 ${base(0)}</span>` +
      `<span style="color:${COLORS[1]}">${esc(teams[1] || '红队')}基地 ${base(1)}</span>` +
      `<span style="margin-left:auto">${winner}</span></div>`
    const track =
      `<div style="position:absolute;left:38px;right:38px;top:50%;height:10px;transform:translateY(-50%);` +
      `border-radius:5px;background:linear-gradient(90deg,#1d4ed8aa,#33415555,#be123caa)"></div>`
    const structures = m.structures
      .map((s) => {
        const color = COLORS[s.team] || '#94a3b8'
        const isBase = s.kind === 'base'
        const w = isBase ? 28 : 14
        const h = isBase ? 76 : 52
        return (
          `<div style="position:absolute;left:${pct(s.pos)}%;top:50%;transform:translate(-50%,-50%);` +
          `display:flex;flex-direction:column;align-items:center;gap:4px;opacity:${s.hp <= 0 ? 0.25 : 1}">` +
          `<div style="font-size:10px;color:${color}">${s.hp}</div>` +
          bar(s.hp, s.maxHp, color, w + 6) +
          `<div style="width:${w}px;height:${h}px;border-radius:4px;background:${color};box-shadow:0 0 10px ${color}55"></div></div>`
        )
      })
      .join('')
    const heroes = m.heroes
      .map((h) => {
        const color = COLORS[h.team] || '#94a3b8'
        const dead = !h.alive || h.hp <= 0
        const body = dead
          ? `<div style="width:30px;height:30px;border-radius:50%;border:2px dashed ${color};display:flex;` +
            `align-items:center;justify-content:center;font-size:9px;color:${color}">${h.respawnIn || 0}</div>`
          : `<div style="width:30px;height:30px;border-radius:50%;background:${color};display:flex;` +
            `align-items:center;justify-content:center;font-size:11px;font-weight:700;color:#04121f">${h.seat + 1}</div>`
        return (
          `<div style="position:absolute;left:${pct(h.pos)}%;top:${h.team === 0 ? '30%' : '70%'};` +
          `transform:translate(-50%,-50%);display:flex;flex-direction:column;align-items:center;gap:2px;opacity:${dead ? 0.55 : 1}">` +
          bar(h.hp, h.maxHp, color, 40) +
          body +
          `</div>`
        )
      })
      .join('')
    return (
      head +
      `<div style="position:relative;height:210px;margin:0 6px 8px;border-radius:8px;` +
      `background:radial-gradient(circle at 50% 50%,#111c2f 0%,#0b1220 75%);overflow:hidden">` +
      track +
      structures +
      heroes +
      `</div>`
    )
  }

  return {
    mount(host, c) {
      ctx = c || {}
      host.innerHTML = `<div data-sandbox="lane" style="width:100%;min-width:560px;font-family:system-ui,sans-serif;color:#e2e8f0;position:relative"></div>`
      root = host.firstElementChild
    },
    update(frame) {
      if (!root) return
      const m = frame && frame.extra && frame.extra.moba
      if (!m) {
        root.innerHTML = `<div style="padding:24px;color:#94a3b8;font-size:12px">等待对局…</div>`
        return
      }
      root.innerHTML = render(m)
    },
    seek(tick, frame) {
      if (frame) this.update(frame)
    },
    labels: {
      action: (raw) => ({ ADVANCE: '前压', RETREAT: '后撤', ATTACK: '攻击', STAY: '过' }[raw] || raw),
      score: '得分',
      event: () => null,
    },
    destroy() {
      if (root && root.parentElement) root.parentElement.removeChild(root)
      root = null
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（原 board=lane 的 frameFrom* 逻辑，逐字搬来）----
function toFrame(v) {
  if (!v || !v.heroes || !v.heroes.length) return null
  const length = Number(v.length) > 1 ? Number(v.length) : 21
  const heroes = (v.heroes || []).map((h) => ({
    seat: Number(h.seat),
    team: Number(h.team) || 0,
    pos: Number(h.pos) || 0,
    hp: Number(h.hp) || 0,
    maxHp: Number(h.max_hp) || 100,
    alive: h.alive != null ? h.alive : Number(h.hp) > 0,
    respawnIn: Number(h.respawn_in) || 0,
    damage: Number(h.damage) || 0,
  }))
  const structures = (v.structures || []).map((s) => ({
    team: Number(s.team) || 0,
    kind: s.kind === 'base' ? 'base' : 'tower',
    pos: Number(s.pos) || 0,
    hp: Number(s.hp) || 0,
    maxHp: Number(s.max_hp) || 1,
  }))
  const w = v.winner_team
  return {
    length,
    tick: Number(v.tick) || 0,
    maxTicks: Number(v.max_ticks) || 0,
    heroes,
    structures,
    winnerTeam: w === null || w === undefined || w === '' ? null : Number(w),
  }
}
export const adapt = {
  live(raw, ctx) {
    const moba = toFrame(raw) || undefined
    return { size: ctx.size, players: [], food: [], extra: { moba } }
  },
  replay(rawTurn, ctx) {
    for (const o of rawTurn.obs || []) {
      const moba = toFrame(o.visible)
      if (moba) return { size: ctx.size, players: [], food: [], extra: { moba } }
    }
    return { size: ctx.size, players: [], food: [] }
  },
}
