// 广东麻将（推倒胡）沙盘：arena.sandbox@1
// 契约：export const contract / export function create() / export const adapt = { live, replay }
// 这里只负责「怎么画」和「raw 帧怎么翻成 ViewFrame」，不含任何对局规则。
export const contract = 'arena.sandbox@1'

const SUIT_LABEL = { w: '万', t: '筒', s: '条' }
const HONOR_LABEL = { E: '东', S: '南', W: '西', N: '北', C: '中', F: '发', P: '白' }
const SUIT_CLASS = { w: 'mj-wan', t: 'mj-tong', s: 'mj-tiao' }
const HONOR_CLASS = { E: 'mj-zi', S: 'mj-zi', W: 'mj-zi', N: 'mj-zi', C: 'mj-zhong', F: 'mj-fa', P: 'mj-bai' }
const MELD_LABEL = { peng: '碰', gang: '杠', angang: '暗杠' }
const PHASE_LABEL = { turn: '出牌', claim: '等响应', over: '本盘结束' }
const WIN_LABEL = {
  zimo: '自摸', dianpao: '点炮胡', qianggang: '抢杠胡', liuju: '流局', timeout: '超时',
}

const CSS = `
/* 与 poker / 斗地主 / 梭哈同一套桌面语言：实木包边 + 绒布毡面 + 金线 + 头像座位牌 */
.mj-root{position:relative;width:100%;height:100%;container-type:size;overflow:hidden;
  border-radius:1.4cqmin;font-family:ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
  color:#eef5f0;user-select:none;
  background:
    radial-gradient(70% 55% at 50% 6%,rgba(130,165,190,.12),transparent 72%),
    radial-gradient(85% 75% at 50% 112%,rgba(0,0,0,.6),transparent 62%),
    linear-gradient(180deg,#0a1319,#070d11 60%,#050a0d)}
.mj-rail{position:absolute;inset:1.2%;border-radius:3.4cqmin;
  background:linear-gradient(155deg,#7d502c 0%,#301b0f 20%,#5d3720 43%,#1b100a 66%,#6d4326 86%,#2a180e 100%);
  box-shadow:
    0 0 0 1px rgba(216,180,90,.38),
    inset 0 0 0 1px rgba(255,255,255,.1),
    inset 0 8px 18px rgba(255,200,130,.1),
    inset 0 -18px 30px rgba(0,0,0,.6),
    0 30px 62px rgba(0,0,0,.62)}
.mj-felt{position:absolute;inset:calc(1.2% + clamp(6px,2.8cqmin,18px));
  border-radius:2.8cqmin;overflow:hidden;
  background:
    radial-gradient(ellipse at 50% 18%,rgba(255,255,255,.1),transparent 46%),
    radial-gradient(ellipse at 50% 48%,var(--mj-felt) 0%,rgba(0,0,0,.5) 132%),
    var(--mj-felt);
  box-shadow:
    0 0 0 2px rgba(216,180,90,.26),
    inset 0 0 0 1px rgba(255,255,255,.06),
    inset 0 0 70px rgba(0,0,0,.55),
    0 14px 34px rgba(0,0,0,.42)}
.mj-felt::before{content:"";position:absolute;inset:0;pointer-events:none;
  background-image:
    repeating-linear-gradient(48deg,rgba(255,255,255,.02) 0 1px,transparent 1px 3px),
    repeating-linear-gradient(-48deg,rgba(0,0,0,.04) 0 1px,transparent 1px 3px)}
.mj-felt::after{content:"";position:absolute;inset:6%;border-radius:2.2cqmin;pointer-events:none;
  border:1px solid rgba(216,180,90,.16);
  box-shadow:inset 0 0 44px rgba(0,0,0,.26)}

/* 中央：牌墙余量 / 骰子 / 阶段 / 结算 */
.mj-core{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);text-align:center;
  display:flex;flex-direction:column;align-items:center;gap:.8cqmin;pointer-events:none;z-index:3;
  max-width:26cqmin}
.mj-wall{display:flex;align-items:center;gap:.8cqmin;padding:.5cqmin 1.5cqmin;border-radius:99px;
  font-size:clamp(9px,2.2cqmin,13px);font-weight:700;letter-spacing:.04em;color:var(--cream,#f2e2b8);
  background:linear-gradient(180deg,rgba(216,180,90,.16),rgba(216,180,90,.04));
  border:1px solid rgba(216,180,90,.34);
  box-shadow:0 0 16px rgba(216,180,90,.14),inset 0 1px 0 rgba(255,255,255,.07)}
.mj-wall .dot{width:1.3cqmin;height:1.3cqmin;border-radius:50%;
  background:radial-gradient(circle at 34% 30%,#ffe9a8,#d8b45a 55%,#8a6a22);
  box-shadow:inset 0 0 0 .2cqmin rgba(255,255,255,.4)}
.mj-dice{display:flex;gap:.6cqmin}
.mj-die{width:3.1cqmin;height:3.1cqmin;border-radius:.7cqmin;display:grid;place-items:center;
  font-size:1.9cqmin;font-weight:800;color:#1a1410;
  background:linear-gradient(160deg,#fffdf6,#e6ddc6);
  box-shadow:0 2px 6px rgba(0,0,0,.45),inset 0 -1px 0 rgba(0,0,0,.12),0 0 0 1px rgba(0,0,0,.2)}
.mj-phase{font-size:clamp(9px,2.2cqmin,13px);letter-spacing:.14em;color:#bdd8c9;font-weight:600;opacity:.92}
.mj-banner{margin-top:.4cqmin;padding:.7cqmin 2cqmin;border-radius:99px;font-weight:800;
  font-size:clamp(10px,2.6cqmin,15px);color:var(--cream,#f2e2b8);white-space:nowrap;
  background:linear-gradient(180deg,rgba(12,30,22,.96),rgba(4,12,8,.96));
  border:1px solid rgba(216,180,90,.6);
  box-shadow:0 0 26px rgba(216,180,90,.3),inset 0 1px 0 rgba(255,255,255,.1);
  animation:mj-pop .34s cubic-bezier(.2,1.4,.4,1)}
@keyframes mj-pop{from{transform:scale(.72);opacity:0}to{transform:scale(1);opacity:1}}
.mj-emblem{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);pointer-events:none;
  font-size:3cqmin;font-weight:700;letter-spacing:.4em;white-space:nowrap;
  color:rgba(216,180,90,.07);text-transform:uppercase;z-index:0}

/* 座位 */
.mj-chair{position:absolute;transform:translate(-50%,-50%);z-index:4;text-align:center}
.mj-plate{display:inline-flex;align-items:center;gap:1cqmin;padding:.6cqmin 1.5cqmin .6cqmin .6cqmin;
  border-radius:99px;white-space:nowrap;max-width:20cqmin;
  background:linear-gradient(180deg,rgba(10,22,17,.94),rgba(4,10,8,.95));
  border:1px solid rgba(216,180,90,.24);
  box-shadow:0 8px 20px rgba(0,0,0,.5),inset 0 1px 0 rgba(255,255,255,.07)}
.mj-av{flex:0 0 auto;width:5.4cqmin;height:5.4cqmin;border-radius:50%;display:grid;place-items:center;
  font-size:2.6cqmin;font-weight:800;color:#08130f;
  background:radial-gradient(circle at 34% 28%,hsl(var(--h) 72% 74%),hsl(var(--h) 62% 46%) 62%,hsl(var(--h) 58% 34%));
  box-shadow:0 0 0 1px rgba(255,255,255,.26),0 0 14px hsl(var(--h) 70% 55% / .32)}
.mj-pinfo{display:flex;flex-direction:column;align-items:flex-start;gap:.2cqmin;min-width:0}
.mj-name{color:#f1e7da;font-size:clamp(9px,2.3cqmin,13px);font-weight:700;max-width:12cqmin;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mj-chair-0 .mj-name{max-width:26cqmin}
.mj-line{display:flex;gap:.7cqmin;align-items:baseline;color:#9fd0b8;
  font-size:clamp(8px,2cqmin,11px);font-weight:600;font-variant-numeric:tabular-nums}
.mj-score{color:var(--cream,#f2e2b8);font-weight:800}
.mj-badge{display:none;position:absolute;top:-1.1cqmin;right:-1cqmin;
  font-size:clamp(7px,1.7cqmin,10px);font-weight:800;color:#3c2c0d;border-radius:99px;padding:.1cqmin 1cqmin;
  background:linear-gradient(180deg,#fffaea,#edd79c 55%,#c9a94f);
  box-shadow:0 0 0 1px rgba(216,180,90,.6),0 0 12px rgba(216,180,90,.3)}
.mj-turn .mj-plate{border-color:rgba(244,231,195,.85);
  box-shadow:0 0 0 1px rgba(244,231,195,.45),0 0 26px rgba(244,231,195,.28),0 8px 22px rgba(0,0,0,.55)}
.mj-turn .mj-badge{display:block}
.mj-ready .mj-badge{display:block;background:linear-gradient(180deg,#d9ffe9,#7ee2a8 60%,#2f9b63);color:#04220f}
.mj-win .mj-plate{border-color:rgba(126,226,168,.85);animation:mj-win 1.7s ease-in-out infinite}
@keyframes mj-win{
  0%,100%{box-shadow:0 0 0 1px rgba(126,226,168,.5),0 0 18px rgba(126,226,168,.2)}
  50%{box-shadow:0 0 0 2px rgba(126,226,168,.85),0 0 34px rgba(126,226,168,.45)}}

/* 牌面 */
.mj-tile{position:relative;flex:0 0 auto;display:flex;flex-direction:column;align-items:center;
  justify-content:center;border-radius:.55cqmin;overflow:hidden;
  width:4.2cqmin;height:5.8cqmin;line-height:1;
  background:linear-gradient(160deg,#fffdf6 0%,#f4efdf 58%,#e3dac2 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.9),0 0 0 1px rgba(0,0,0,.26),0 2px 5px rgba(0,0,0,.5)}
.mj-tile::after{content:"";position:absolute;inset:.28cqmin;border-radius:.3cqmin;
  border:1px solid rgba(0,0,0,.05);pointer-events:none}
.mj-tile .t-r{font-size:2.5cqmin;font-weight:800;line-height:1}
.mj-tile .t-s{font-size:1.65cqmin;font-weight:700;line-height:1;opacity:.85}
.mj-tile.mj-honor .t-r{font-size:2.7cqmin}
.mj-tile.mj-wan{color:#b8342c}
.mj-tile.mj-tong{color:#1f6fb2}
.mj-tile.mj-tiao{color:#17764a}
.mj-tile.mj-zi{color:#2a3b33}
.mj-tile.mj-zhong{color:#c0392b}
.mj-tile.mj-fa{color:#17764a}
.mj-tile.mj-bai{color:#3c6a8f}
.mj-tile.mj-bai::before{content:"";position:absolute;inset:16% 13%;border-radius:.2cqmin;
  border:1.2px solid rgba(47,111,158,.85);box-shadow:inset 0 0 0 1px rgba(47,111,158,.35)}
.mj-tile .t-img{position:absolute;inset:3% 5%;width:90%;height:94%;object-fit:contain;
  pointer-events:none;user-select:none}
.mj-tile.has-face .t-r,.mj-tile.has-face .t-s{display:none}
.mj-tile.mj-laizi{background:linear-gradient(160deg,#fff8e2 0%,#f8e6b8 58%,#e6cd8e 100%);
  box-shadow:inset 0 0 0 1.5px #d8a83c,0 0 8px rgba(216,168,60,.6),0 2px 5px rgba(0,0,0,.5)}
.mj-tile.mj-laizi::after{inset:.28cqmin;border:1px dashed rgba(150,100,20,.5);border-radius:.3cqmin}
.mj-tile.mj-back{background:linear-gradient(150deg,#2f6b52 0%,#14402f 55%,#1d5340 100%);  box-shadow:inset 0 0 0 1px rgba(216,180,90,.28),0 0 0 1px rgba(0,0,0,.34),0 2px 5px rgba(0,0,0,.5)}
.mj-tile.mj-back::after{inset:.4cqmin;border:1px solid rgba(216,180,90,.24)}
.mj-tile.mj-drawn{box-shadow:0 0 0 2px rgba(255,214,120,.9),0 0 16px rgba(255,214,120,.5),0 2px 6px rgba(0,0,0,.5)}
.mj-tile.mj-last{box-shadow:0 0 0 2px rgba(126,226,168,.95),0 0 18px rgba(126,226,168,.55),0 2px 6px rgba(0,0,0,.5)}
.mj-tile.mj-tiny{width:3cqmin;height:4.15cqmin}
.mj-tile.mj-tiny .t-r{font-size:1.8cqmin}
.mj-tile.mj-tiny .t-s{font-size:1.2cqmin}
.mj-tile.mj-big{width:5cqmin;height:6.9cqmin}
.mj-tile.mj-big .t-r{font-size:3cqmin}
.mj-tile.mj-big .t-s{font-size:1.95cqmin}

/* 副露：独立门前牌组，按方位定位，深色金边底框与牌河弃牌区分开 */
.mj-melds{position:absolute;display:flex;gap:.6cqmin;justify-content:center;align-items:center;
  flex-wrap:wrap;z-index:4;max-width:24cqmin}
.mj-melds-0{left:50%;top:80%;transform:translateX(-50%)}
.mj-melds-2{left:50%;top:18%;transform:translateX(-50%)}
.mj-melds-1{left:85%;top:59%;transform:translateX(-50%);flex-direction:column;gap:.5cqmin;align-items:center}
.mj-melds-3{left:15%;top:59%;transform:translateX(-50%);flex-direction:column;gap:.5cqmin;align-items:center}
.mj-meld{position:relative;display:flex;gap:.18cqmin;padding:.35cqmin;border-radius:.6cqmin;
  background:rgba(6,18,13,.72);box-shadow:inset 0 0 0 1px rgba(216,180,90,.34),0 3px 8px rgba(0,0,0,.45)}
/* 刚摸的牌与手牌之间空一格 */
.mj-hand-gap{flex:0 0 1.8cqmin}
/* 吃自别家的那张：横放表示 */
.mj-tile.mj-claimed{transform:rotate(90deg);width:3.4cqmin}
/* 暗杠：外侧两张牌背朝上，金边提亮避免融进桌布 */
.mj-meld-angang .mj-tile.mj-back{box-shadow:inset 0 0 0 1.5px rgba(216,180,90,.55),0 2px 5px rgba(0,0,0,.5)}
/* 来源方位小标 */
.mj-meld-src{position:absolute;left:50%;bottom:-1.1cqmin;transform:translateX(-50%);
  font-size:clamp(6px,1.5cqmin,9px);font-weight:700;color:#e8d9a8;letter-spacing:.05em;
  background:rgba(0,0,0,.55);border-radius:99px;padding:0 .7cqmin;white-space:nowrap}
.mj-hand{position:absolute;left:50%;transform:translateX(-50%);display:flex;align-items:flex-end;
  gap:.28cqmin;filter:drop-shadow(0 6px 10px rgba(0,0,0,.45));z-index:5}
.mj-hand.mj-bottom{bottom:1.5%}
.mj-hand.mj-top{top:1.5%;gap:.2cqmin}
.mj-hand.mj-side{flex-direction:column;gap:.2cqmin}
.mj-hand.mj-left{left:1.8%;transform:translateY(-50%);top:50%}
.mj-hand.mj-right{left:auto;right:1.8%;transform:translateY(-50%);top:50%}
.mj-river{position:absolute;display:grid;grid-template-columns:repeat(3,max-content);
  gap:.5cqmin .45cqmin;z-index:2;justify-content:center;justify-items:center;align-content:center}
.mj-river.mj-river-0,.mj-river.mj-river-2{grid-template-columns:repeat(6,max-content)}
.mj-river.mj-river-0{left:50%;top:65%;width:34cqmin;transform:translateX(-50%)}
.mj-river.mj-river-2{left:50%;top:35%;width:34cqmin;transform:translate(-50%,-100%)}
.mj-river.mj-river-1{left:65%;top:50%;width:14cqmin;transform:translateY(-50%)}
.mj-river.mj-river-3{left:35%;top:50%;width:14cqmin;transform:translate(-100%,-50%)}
.mj-more{grid-column:1/-1;font-size:clamp(7px,1.7cqmin,10px);color:#9dbdab;letter-spacing:.08em;
  background:rgba(0,0,0,.3);border-radius:99px;padding:.1cqmin .8cqmin;margin-top:.3cqmin}
.mj-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:1.6cqmin;
  font-size:clamp(9px,2.3cqmin,13px);color:#a9c9b8;letter-spacing:.1em;z-index:9;
  background:rgba(4,9,7,.55);backdrop-filter:blur(2px)}
.mj-wait::before{content:"";width:2cqmin;height:2cqmin;border-radius:50%;
  border:2px solid rgba(216,180,90,.25);border-top-color:rgba(244,231,195,.9);
  animation:mj-spin 1.1s linear infinite}
@keyframes mj-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){
  .mj-win .mj-plate,.mj-wait::before,.mj-banner{animation:none}}
`

// ---------------------------------------------------------------- 渲染工具

const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
))

function parseHex(text, fallback) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(text || '').trim())
  if (!m) return fallback
  const n = parseInt(m[1], 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

function mix(rgb, target, k) {
  return rgb.map((v, i) => Math.round(v + (target[i] - v) * k))
}

/** "5w" -> {rank:"5", suit:"万", cls:"mj-wan"}  |  "C" -> {rank:"中", suit:"", cls:"mj-zhong"} */
function tileParts(text) {
  const s = String(text || '').trim()
  if (!s) return { rank: '?', suit: '', cls: 'mj-zi', honor: false }
  const head = s[0].toUpperCase()
  if (HONOR_LABEL[head]) {
    return { rank: HONOR_LABEL[head], suit: '', cls: HONOR_CLASS[head] || 'mj-zi', honor: true }
  }
  const suit = s[1] ? s[1].toLowerCase() : ''
  return {
    rank: s[0],
    suit: SUIT_LABEL[suit] || '',
    cls: SUIT_CLASS[suit] || 'mj-wan',
    honor: false,
  }
}

// 牌面素材（lietxia/mahjong_graphic，M+ 授权可商用）：透明底 SVG，按模块自身 URL 取同目录 tiles/
// 好处：牌面是真矢量，放大到任何尺寸都清晰；牌身/金框仍由上面一套 CSS 画，素材只负责图形。
const TILE_BASE = (() => {
  try {
    return new URL('tiles/', import.meta.url).href
  } catch {
    return 'tiles/'
  }
})()

// 素材文件命名：万=m、筒=p、条=s，字牌 1z..7z = 东 南 西 北 白 发 中（白板无图形，靠 CSS 画空框）
const SUIT_FILE = { w: 'm', t: 'p', s: 's' }
const HONOR_FILE = { E: '1z', S: '2z', W: '3z', N: '4z', P: '', F: '6z', C: '7z' }

function tileFace(text) {
  const s = String(text || '').trim()
  if (!s) return ''
  const head = s[0].toUpperCase()
  let file = ''
  if (HONOR_FILE[head] !== undefined) {
    file = HONOR_FILE[head]
  } else {
    const suit = SUIT_FILE[(s[1] || '').toLowerCase()]
    if (suit && /^[1-9]$/.test(s[0])) file = s[0] + suit
  }
  if (!file) return { cls: false, html: '' }
  return {
    cls: true,
    html:
      '<img class="t-img" src="' + TILE_BASE + file + '.svg" alt="" draggable="false"' +
      ' onerror="var p=this.parentNode;if(p){p.classList.remove(\'has-face\')}this.remove()">',
  }
}

function tileHTML(text, extra) {
  const p = tileParts(text)
  const face = tileFace(text)
  const cls = ['mj-tile', p.cls]
  if (p.honor) cls.push('mj-honor')
  if (laiziText && String(text) === laiziText) cls.push('mj-laizi')
  if (face.cls) cls.push('has-face')
  if (extra) cls.push(extra)
  return (
    '<div class="' + cls.join(' ') + '" title="' + esc(p.rank + p.suit) + '">' +
    '<span class="t-r">' + esc(p.rank) + '</span>' +
    (p.suit ? '<span class="t-s">' + esc(p.suit) + '</span>' : '') +
    face.html +
    '</div>'
  )
}

const backHTML = (extra) => '<div class="mj-tile mj-back ' + (extra || '') + '"></div>'

// 相对 claimer 的座次：1=下家 2=对家 3=上家（顺时针 +1）
const SRC_LABEL = { 1: '下家', 2: '对家', 3: '上家' }

/** 一组副露的摆法：吃自别家的那张横放并靠来源侧；暗杠外侧两张盖牌背。 */
function meldHTML(m, claimSeat) {
  const tiles = m.tiles || []
  const type = m.type
  const from = Number(m.from)
  const rel = (from >= 0 && claimSeat != null) ? (from - claimSeat + 4) % 4 : -1

  if (type === 'angang') {
    const inner = tiles.slice(1, -1).map((t) => tileHTML(t, 'mj-tiny')).join('')
    return '<span class="mj-meld mj-meld-angang">' +
      backHTML('mj-tiny') + inner + backHTML('mj-tiny') + '</span>'
  }

  // 横放那张（吃来的）位置：上家靠左、下家靠右、对家中间
  let claimedIdx = -1
  if (type === 'peng') {
    claimedIdx = rel === 3 ? 0 : rel === 1 ? tiles.length - 1 : Math.floor(tiles.length / 2)
  } else if (type === 'gang') {
    claimedIdx = rel === 3 ? 0 : rel === 1 ? tiles.length - 1 : Math.floor(tiles.length / 2)
  }

  const tilesHTML = tiles.map((t, i) =>
    tileHTML(t, 'mj-tiny' + (i === claimedIdx ? ' mj-claimed' : ''))
  ).join('')
  const src = rel > 0 ? '<span class="mj-meld-src">' + SRC_LABEL[rel] + '</span>' : ''
  const title = MELD_LABEL[type] || type
  return '<span class="mj-meld" title="' + esc(title + (rel > 0 ? ' · ' + SRC_LABEL[rel] : '')) + '">' +
    tilesHTML + src + '</span>'
}
/** 座位显示位：自己在下方(0)，其余按顺时针/逆时针摊到右/上/左。 */
function chairSlot(displayIdx) {
  return [
    { x: 50, y: 89, hand: 'mj-bottom' },
    { x: 85, y: 50, hand: 'mj-side mj-right' },
    { x: 50, y: 11, hand: 'mj-top' },
    { x: 15, y: 50, hand: 'mj-side mj-left' },
  ][displayIdx % 4]
}

// ---------------------------------------------------------------- 沙盘

let laiziText = ''      // 本局赖子牌面（"C"）；沙盘给这类牌打金框

export function create() {
  let stage = null
  let ready = false
  let last = null
  let names = {}

  function draw(frame) {
    if (!stage) return
    const f = frame || {}
    const mj = (f.extra && f.extra.mj) || {}
    const seats = mj.seats || []
    const me = mj.me || null
    const mySeat = me ? me.seat : null
    laiziText = mj.joker || ''      // 红中赖子：沙盘给这类牌打金框

    const wait = stage.querySelector('.mj-wait')
    const started = seats.some((s) => (s.handCount || 0) > 0) || (me && me.hand && me.hand.length)
    if (wait) wait.style.display = started ? 'none' : 'flex'

    // 中央读数
    const wallEl = stage.querySelector('.mj-wall')
    const left = Number(mj.wallLeft || 0)
    wallEl.innerHTML = '<span class="dot"></span>牌墙 ' + left + ' 张' +
      (laiziText ? ' · 赖' + esc(laiziText) : '')
    const dice = mj.dice || []
    stage.querySelector('.mj-dice').innerHTML = dice.length
      ? dice.map((d) => '<span class="mj-die">' + esc(d) + '</span>').join('')
      : ''
    const phaseText = [
      Number.isFinite(mj.handNo) ? '第 ' + (mj.handNo + 1) + ' / ' + (mj.maxHands || '?') + ' 盘' : '',
      PHASE_LABEL[mj.phase] || '',
    ].filter(Boolean).join(' · ')
    stage.querySelector('.mj-phase').textContent = phaseText

    const banner = stage.querySelector('.mj-banner')
    const res = mj.lastResult
    if (res && Array.isArray(res.winners) && res.winners.length) {
      const who = res.winners
        .map((w) => String(names[w] != null ? names[w] : '座位 ' + w).replace(/^mahjong_/, ''))
        .join(' / ')
      const gain = (res.deltas || [])[res.winners[0]] || 0
      const label = WIN_LABEL[res.label] || res.label || ''
      const fans = Array.isArray(res.fans) ? res.fans : []
      const fanTxt = fans.length
        ? ' · ' + fans.join('·') + (res.fan ? ' ' + res.fan + ' 番' : '')
        : ''
      banner.textContent = who + ' ' + label + fanTxt + (gain ? ' +' + gain : '')
      banner.style.display = 'inline-block'
    } else if (res && res.label === 'liuju') {
      banner.textContent = '流局 · 本盘无人胡'
      banner.style.display = 'inline-block'
    } else if (res && res.label === 'timeout') {
      banner.textContent = '超时结束'
      banner.style.display = 'inline-block'
    } else {
      banner.style.display = 'none'
    }

    // 座位与手牌
    const winners = new Set((res && res.winners) || [])
    const lastDiscard = mj.lastDiscard || null
    let handHTML = {}
    let chairHTML = []
    let meldBox = {}

    seats.forEach((s) => {
      const displayIdx = mySeat == null ? s.seat : ((s.seat - mySeat + 4) % 4)
      const slot = chairSlot(displayIdx)
      const name = names[s.seat] != null ? names[s.seat] : '座位 ' + s.seat
      // bot 名带 mahjong_ 前缀，牌桌上没必要占位，去掉后更好认
      const short = String(name).replace(/^mahjong_/, '')
      const turn = mj.toAct != null && mj.toAct === s.seat && mj.phase === 'turn'
      const cls = ['mj-chair', 'mj-chair-' + displayIdx]
      if (turn) cls.push('mj-turn')
      if (winners.has(s.seat)) cls.push('mj-win')
      const hue = (s.seat * 67 + 28) % 360
      const isMe = mySeat != null && s.seat === mySeat
      const scoreTxt = (s.score > 0 ? '+' : '') + s.score
      const sub = [
        '<span class="mj-score">' + esc(scoreTxt) + '</span>',
        '<span>' + (s.handCount || 0) + ' 张</span>',
        s.dealer ? '<span style="color:#f0b64a">庄</span>' : '',
      ].filter(Boolean).join('')

      const plate =
        '<div class="mj-plate" style="position:relative">' +
        '<span class="mj-av">' + esc(String(name).trim().slice(0, 1) || '?') + '</span>' +
        '<span class="mj-pinfo">' +
        '<span class="mj-name" title="' + esc(name) + '">' + esc(short) + (isMe ? ' <span style="color:#6fb0ff">· 你</span>' : '') + '</span>' +
        '<span class="mj-line">' + sub + '</span>' +
        '</span>' +
        '<span class="mj-badge">' + (s.ready && !turn ? '听' : '行动') + '</span>' +
        '</div>'

      meldBox[displayIdx] = (s.melds || []).map((m) => meldHTML(m, s.seat)).join('')

      chairHTML.push(
        '<div class="' + cls.join(' ') + '" style="left:' + slot.x + '%;top:' + slot.y + '%;--h:' + hue + '">' +
        plate +
        '</div>'
      )

      // 手牌：自己亮牌，别人牌背。刚摸的牌从手里摘出来，单独隔一格放最右
      if (isMe && me && (me.hand || []).length) {
        const hand = [...(me.hand || [])]
        const draw = me.draw || ''
        let drawn = ''
        if (draw) {
          const di = hand.indexOf(draw)
          if (di >= 0) drawn = hand.splice(di, 1)[0]
        }
        const normal = hand.map((t) => tileHTML(t, 'mj-big')).join('')
        const drawnHTML = drawn
          ? '<span class="mj-hand-gap"></span>' + tileHTML(drawn, 'mj-drawn mj-big')
          : ''
        handHTML[displayIdx] = normal + drawnHTML
      } else {
        const count = s.handCount || 0
        handHTML[displayIdx] = Array.from({ length: Math.min(count, 14) }, () =>
          backHTML(displayIdx === 0 ? 'mj-big' : '')
        ).join('')
      }
    })

    stage.querySelectorAll('.mj-chair').forEach((el) => el.remove())
    const chairBox = stage.querySelector('.mj-chairs')
    chairBox.innerHTML = chairHTML.join('')

    // 手牌容器
    for (let i = 0; i < 4; i++) {
      const el = stage.querySelector('.mj-hand-' + i)
      if (!el) continue
      el.innerHTML = handHTML[i] || ''
      el.style.display = handHTML[i] ? 'flex' : 'none'
    }

    // 副露容器：独立门前牌组，不和头像 / 牌河挤在一起
    for (let i = 0; i < 4; i++) {
      const el = stage.querySelector('.mj-melds-' + i)
      if (!el) continue
      el.innerHTML = meldBox[i] || ''
      el.style.display = meldBox[i] ? 'flex' : 'none'
    }

    // 牌河
    seats.forEach((s) => {
      const displayIdx = mySeat == null ? s.seat : ((s.seat - mySeat + 4) % 4)
      const el = stage.querySelector('.mj-river-' + displayIdx)
      if (!el) return
      const cards = s.discards || []
      const maxShown = displayIdx % 2 === 0 ? 12 : 9
      const shown = cards.slice(-maxShown)
      const extra = cards.length - shown.length
      el.innerHTML = shown.map((t, i) => {
        const isLast = lastDiscard && lastDiscard.seat === s.seat && lastDiscard.tile === t &&
          cards.length > 0 && i === shown.length - 1
        return tileHTML(t, 'mj-tiny' + (isLast ? ' mj-last' : ''))
      }).join('') + (extra > 0 ? '<span class="mj-more">+' + extra + '</span>' : '')
    })

    // 自己的副露已经随座位牌一起画过，这里不再重复
  }

  return {
    mount(host, ctx) {
      const opts = ctx || {}
      names = opts.seatNames || {}
      host.innerHTML = ''
      const style = document.createElement('style')
      style.textContent = CSS
      const root = document.createElement('div')
      root.className = 'mj-root'
      root.setAttribute('data-sandbox', 'mahjong')
      const felt = mix(parseHex(opts.style && opts.style.board, [18, 58, 44]), [0, 0, 0], 0.2)
      root.style.setProperty('--mj-felt', 'rgb(' + felt.join(',') + ')')
      root.innerHTML =
        '<div class="mj-rail"></div>' +
        '<div class="mj-felt">' +
        '<div class="mj-emblem">Guangdong Mahjong</div>' +
        '</div>' +
        [0, 1, 2, 3].map((i) =>
          '<div class="mj-river mj-river-' + i + '"></div>'
        ).join('') +
        '<div class="mj-core">' +
        '<div class="mj-wall"></div>' +
        '<div class="mj-dice"></div>' +
        '<div class="mj-phase"></div>' +
        '<div class="mj-banner" style="display:none"></div>' +
        '</div>' +
        [0, 1, 2, 3].map((i) =>
          '<div class="mj-melds mj-melds-' + i + '"></div>'
        ).join('') +
        '<div class="mj-chairs"></div>' +
        '<div class="mj-hand mj-hand-0 mj-bottom"></div>' +
        '<div class="mj-hand mj-hand-1 mj-side mj-right"></div>' +
        '<div class="mj-hand mj-hand-2 mj-top"></div>' +
        '<div class="mj-hand mj-hand-3 mj-side mj-left"></div>' +
        '<div class="mj-wait">等待开局…</div>'
      host.appendChild(style)
      host.appendChild(root)
      stage = root
      ready = true
      if (last) draw(last)
    },
    update(frame) {
      last = frame
      if (ready) draw(frame)
    },
    seek(tick, frame) {
      if (frame) {
        last = frame
        if (ready) draw(frame)
      }
    },
    destroy() {
      ready = false
      stage = null
    },
    labels: {
      score: '分',
      action: (a) => {
        if (typeof a !== 'string') return a
        if (a.startsWith('DISCARD:')) return '打 ' + a.slice(8)
        if (a.startsWith('GANG:')) return '暗杠 ' + a.slice(5)
        if (a.startsWith('BUGANG:')) return '补杠 ' + a.slice(7)
        if (a === 'GANG') return '明杠'
        if (a === 'PENG') return '碰'
        if (a === 'HU') return '胡'
        if (a === 'PASS') return '过'
        return a
      },
      event: (e) => {
        if (typeof e !== 'string') return null
        if (e.indexOf('hand ') === 0) return '本盘结束'
        return null
      },
    },
  }
}

// ---- adapt：raw 帧 → ViewFrame（raw 形状由 games/guangdong-mahjong/engine.py 的 observe 决定）----

function baseMahjongFrame(v, size) {
  const src = v || {}
  const players = src.players || []
  const seats = players.map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    handCount: Number(p.hand_count || 0),
    melds: Array.isArray(p.melds) ? p.melds : [],
    discards: Array.isArray(p.discards) ? p.discards : [],
    score: Number(p.score || 0),
    dealer: Boolean(p.dealer),
    ready: Boolean(p.ready),
  }))
  const mj = {
    phase: src.phase || 'turn',
    handNo: Number(src.hand_no != null ? src.hand_no : NaN),
    maxHands: Number(src.max_hands || 0),
    dice: Array.isArray(src.dice) ? src.dice : [],
    wallLeft: Number(src.wall_left || 0),
    reserve: Number(src.wall_reserve || 0),
    dealer: typeof src.dealer === 'number' ? src.dealer : -1,
    toAct: typeof src.to_act === 'number' ? src.to_act : null,
    claimSeats: Array.isArray(src.claim_seats) ? src.claim_seats : [],
    lastDiscard: src.last_discard || null,
    lastDraw: src.last_draw || null,
    lastWin: src.last_win || null,
    lastResult: src.last_result || null,
    matchDone: Boolean(src.match_done),
    seats,
    me: null,
  }
  return { size, players: [], food: [], extra: { mj } }
}

export const adapt = {
  live(raw, ctx) {
    // 实时帧是「visible 摊平在顶层 + private」的形状（见 platform live_driver._frame_from）
    const f = baseMahjongFrame(raw, ctx.size)
    const priv = raw && raw.private
    const mj = f.extra.mj
    if (priv && priv.seat != null) {
      mj.me = {
        seat: Number(priv.seat),
        hand: priv.hand || [],
        melds: priv.melds || [],
        draw: priv.draw || '',
        waiting: priv.waiting || [],
        shanten: typeof priv.shanten === 'number' ? priv.shanten : null,
        canWin: Boolean(priv.can_win),
      }
    }
    return f
  },
  replay(rawTurn, ctx) {
    // 回放：每个座位一份自己视角，手牌各在各的 private 里，合起来是上帝视角
    let visible
    const hands = {}
    const melds = {}
    for (const o of rawTurn.obs || []) {
      const v = o.visible
      if (!visible && v && v.players && v.players.length) visible = v
      const p = o.private
      if (p && Array.isArray(p.hand) && p.hand.length) {
        hands[o.seat] = p.hand
        melds[o.seat] = p.melds || []
      }
    }
    const f = baseMahjongFrame(visible, ctx.size)
    const mj = f.extra.mj
    const any = Object.keys(hands)[0]
    if (any != null) {
      mj.me = {
        seat: Number(any),
        hand: hands[any],
        melds: melds[any] || [],
        draw: '',
        waiting: [],
        shanten: null,
        canWin: false,
      }
    }
    return f
  },
}
