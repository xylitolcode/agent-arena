// 瓦西子麻将（透明牌推倒胡）沙盘：arena.sandbox@1
// 契约：export const contract / export function create() / export const adapt = { live, replay }
// 这里只负责「怎么画」和「raw 帧怎么翻成 ViewFrame」，不含任何对局规则。
//
// 视觉：玻璃明牌 · 一桌四印
//   墨青毡面 + 胡桃木包边 + 黄铜嵌线 + 象牙牌面，朱砂是唯一信号色（行动 / 胡 / 中马 / 红中）。
//   四件事都长在牌桌上，不靠浮层说明：
//     ① 门风  每个座位一枚方风印，庄家金印 + 朱砂「庄」
//     ② 圈风  桌心四风盘，本盘圈风亮起
//     ③ 归属  副露贴主人一侧，上沿挂归属签「风 · 名字 · 碰 · 自 谁」
//     ④ 结算  胡牌后桌心落账签：番型 / 逐张马牌 / 四家分数一行结清
export const contract = 'arena.sandbox@1'

const SUIT_LABEL = { w: '万', t: '筒', s: '条' }
const HONOR_LABEL = { E: '东', S: '南', W: '西', N: '北', C: '中', F: '发', P: '白' }
const SUIT_CLASS = { w: 'mj-wan', t: 'mj-tong', s: 'mj-tiao' }
const HONOR_CLASS = { E: 'mj-zi', S: 'mj-zi', W: 'mj-zi', N: 'mj-zi', C: 'mj-zhong', F: 'mj-fa', P: 'mj-bai' }
const MELD_LABEL = { peng: '碰', gang: '杠', angang: '暗杠' }
const PHASE_LABEL = { turn: '行牌', claim: '等响应', over: '本盘结束' }
const WIN_LABEL = {
  zimo: '自摸', dianpao: '点炮胡', qianggang: '抢杠胡', liuju: '流局', timeout: '超时',
}

const CSS = `
.mj-root{
  --brass:#c9a44e;--brass-hi:#f0d58a;--line:rgba(201,164,78,.18);--line-2:rgba(201,164,78,.34);
  --ivory:#f4ecd8;--ivory-2:#e3d4b2;--ink:#efe6d2;--muted:#93a99c;--dim:#5f7a6d;
  --accent:#d9442c;--accent-hi:#ff6a4a;
  --serif:"Noto Serif SC","Source Han Serif SC","Songti SC","STSong",serif;
  --sans:"PingFang SC","Microsoft YaHei","Noto Sans SC",ui-sans-serif,system-ui,sans-serif;
  --num:"Bahnschrift","DIN Alternate","Roboto Condensed","Arial Narrow",sans-serif;
  position:relative;width:100%;height:100%;container-type:size;overflow:hidden;
  border-radius:1.4cqmin;color:var(--ink);font-family:var(--sans);user-select:none;
  background:radial-gradient(120% 80% at 50% -6%,rgba(201,164,78,.06),transparent 62%),#081411}

/* 胡桃木包边 */
.mj-rail{position:absolute;inset:0;border-radius:1.4cqmin;
  background:
    linear-gradient(135deg,rgba(255,220,160,.10),transparent 34%),
    repeating-linear-gradient(92deg,rgba(0,0,0,.16) 0 2px,transparent 2px 9px),
    linear-gradient(160deg,#2b1d11 0%,#22170e 38%,#150e08 100%);
  box-shadow:
    inset 0 0 0 1px rgba(240,213,138,.22),
    inset 0 2px 0 rgba(255,235,190,.12),
    inset 0 -6px 18px rgba(0,0,0,.6),
    0 18px 40px rgba(0,0,0,.5)}

/* 墨青毡面 */
.mj-felt{position:absolute;inset:1.3%;border-radius:1.1cqmin;overflow:hidden;
  background:
    radial-gradient(ellipse 66% 60% at 50% 45%,rgba(255,255,255,.055),transparent 66%),
    radial-gradient(ellipse at 50% 50%,var(--mj-felt) 0%,rgba(0,0,0,.45) 138%),
    var(--mj-felt);
  box-shadow:
    inset 0 0 0 1px rgba(201,164,78,.42),
    inset 0 1cqmin 3.4cqmin rgba(0,0,0,.55),
    inset 0 -.8cqmin 3cqmin rgba(0,0,0,.4)}
.mj-felt::before{content:"";position:absolute;inset:0;pointer-events:none;
  background-image:
    repeating-linear-gradient(48deg,rgba(255,255,255,.018) 0 1px,transparent 1px 3px),
    repeating-linear-gradient(-48deg,rgba(0,0,0,.04) 0 1px,transparent 1px 3px)}
.mj-felt::after{content:"";position:absolute;inset:3.2%;border-radius:.8cqmin;pointer-events:none;
  border:1px solid rgba(201,164,78,.16);
  box-shadow:0 0 0 4px rgba(0,0,0,.10)}
.mj-emblem{position:absolute;left:50%;top:50%;transform:translate(-50%,-52%);pointer-events:none;
  font-family:var(--serif);font-weight:900;font-size:9cqmin;line-height:1.1;letter-spacing:.28em;
  text-indent:.28em;white-space:nowrap;color:rgba(201,164,78,.055);z-index:0}

/* ── 桌心：圈风盘 + 读数 + 阶段 ───────────────────────── */
.mj-core{position:absolute;left:50%;top:49%;transform:translate(-50%,-50%);z-index:3;
  display:flex;flex-direction:column;align-items:center;gap:.85cqmin;pointer-events:none;
  max-width:46cqmin;transition:opacity .28s ease,visibility .28s}
.mj-root.is-settled .mj-core{opacity:0;visibility:hidden}
/* 结算时牌桌退后一步，账签当前景 */
.mj-river,.mj-hand,.mj-melds{transition:opacity .28s ease}
.mj-root.is-settled .mj-river{opacity:.38}
.mj-root.is-settled .mj-hand{opacity:.5}
.mj-root.is-settled .mj-melds{opacity:.55}

.mj-compass{position:relative;width:16cqmin;height:16cqmin;border-radius:50%;
  background:radial-gradient(circle at 50% 42%,rgba(22,58,46,.96),rgba(8,24,19,.98) 72%);
  box-shadow:0 0 0 1px rgba(201,164,78,.55),inset 0 0 0 .5cqmin rgba(0,0,0,.26),
    inset 0 0 0 .62cqmin rgba(201,164,78,.2),0 1cqmin 2.8cqmin -.6cqmin rgba(0,0,0,.65)}
.mj-compass::before{content:"";position:absolute;inset:2cqmin;border-radius:50%;
  border:1px dashed rgba(201,164,78,.3)}
.mj-compass::after{content:"";position:absolute;inset:3.6cqmin;border-radius:50%;
  border:1px solid rgba(201,164,78,.16)}
.mj-cw{position:absolute;width:3.6cqmin;height:3.6cqmin;display:grid;place-items:center;border-radius:.55cqmin;
  font-family:var(--serif);font-weight:900;font-size:2.1cqmin;line-height:1;
  color:rgba(239,230,210,.48);transition:all .3s ease}
.mj-cw-e{top:.55cqmin;left:50%;transform:translateX(-50%)}
.mj-cw-s{right:.55cqmin;top:50%;transform:translateY(-50%)}
.mj-cw-w{bottom:.55cqmin;left:50%;transform:translateX(-50%)}
.mj-cw-n{left:.55cqmin;top:50%;transform:translateY(-50%)}
.mj-cw.is-round{color:#2a1605;background:linear-gradient(160deg,var(--brass-hi),var(--brass) 62%,#96742f);
  box-shadow:0 0 1.6cqmin rgba(201,164,78,.35),inset 0 1px 0 rgba(255,255,255,.45)}
.mj-compass-core{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);text-align:center}
.mj-compass-core small{display:block;font-size:1.05cqmin;letter-spacing:.22em;text-indent:.22em;color:var(--muted)}
.mj-compass-core b{display:block;font-family:var(--serif);font-weight:900;font-size:5cqmin;line-height:1.02;
  color:var(--brass-hi);text-shadow:0 0 2.2cqmin rgba(201,164,78,.3)}

.mj-meta{display:inline-flex;align-items:center;gap:.8cqmin;padding:.35cqmin 1.3cqmin;border-radius:99px;
  font-family:var(--num);font-size:1.35cqmin;letter-spacing:.05em;color:var(--ink);
  background:rgba(5,16,12,.72);border:1px solid var(--line);white-space:nowrap}
.mj-meta .sep{width:1px;height:1.1cqmin;background:rgba(201,164,78,.34)}
.mj-meta .joker{color:#f3c96a}
.mj-meta .gang{color:var(--accent-hi)}
.mj-gang-row{display:flex;align-items:center;gap:.7cqmin;padding:.7cqmin 1.2cqmin;border-radius:.7cqmin;
  background:rgba(3,10,8,.5);border:1px solid rgba(217,68,44,.24);font-size:1.2cqmin;color:var(--muted)}
.mj-gang-row b{font-family:var(--num);font-size:1.9cqmin;color:var(--accent-hi)}
.mj-gang-row .who{color:var(--ink)}
.mj-dice{display:inline-flex;gap:.35cqmin;align-items:center;vertical-align:middle}
.mj-die{position:relative;width:2.1cqmin;height:2.1cqmin;border-radius:.4cqmin;
  display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:repeat(3,1fr);padding:.3cqmin;
  background:linear-gradient(160deg,#fdf8ec,#e3d4b2);
  box-shadow:inset 0 1px 0 #fff,inset 0 -.2cqmin 0 rgba(122,98,54,.35),0 0 0 1px rgba(0,0,0,.2)}
.mj-die i{width:.32cqmin;height:.32cqmin;border-radius:50%;background:#231a12;align-self:center;justify-self:center}
.mj-die[data-face="1"] i:nth-child(1){grid-area:2/2}
.mj-die[data-face="2"] i:nth-child(1){grid-area:1/1}
.mj-die[data-face="2"] i:nth-child(2){grid-area:3/3}
.mj-die[data-face="3"] i:nth-child(1){grid-area:1/1}
.mj-die[data-face="3"] i:nth-child(2){grid-area:2/2}
.mj-die[data-face="3"] i:nth-child(3){grid-area:3/3}
.mj-die[data-face="4"] i:nth-child(1){grid-area:1/1}
.mj-die[data-face="4"] i:nth-child(2){grid-area:1/3}
.mj-die[data-face="4"] i:nth-child(3){grid-area:3/1}
.mj-die[data-face="4"] i:nth-child(4){grid-area:3/3}
.mj-die[data-face="5"] i:nth-child(1){grid-area:1/1}
.mj-die[data-face="5"] i:nth-child(2){grid-area:1/3}
.mj-die[data-face="5"] i:nth-child(3){grid-area:2/2}
.mj-die[data-face="5"] i:nth-child(4){grid-area:3/1}
.mj-die[data-face="5"] i:nth-child(5){grid-area:3/3}
.mj-die[data-face="6"] i:nth-child(1){grid-area:1/1}
.mj-die[data-face="6"] i:nth-child(2){grid-area:1/3}
.mj-die[data-face="6"] i:nth-child(3){grid-area:2/1}
.mj-die[data-face="6"] i:nth-child(4){grid-area:2/3}
.mj-die[data-face="6"] i:nth-child(5){grid-area:3/1}
.mj-die[data-face="6"] i:nth-child(6){grid-area:3/3}

.mj-phase{display:inline-flex;align-items:center;gap:.6cqmin;padding:.4cqmin 1.3cqmin;border-radius:99px;
  font-size:1.45cqmin;font-weight:600;letter-spacing:.02em;color:var(--ink);white-space:nowrap;
  background:rgba(5,16,12,.72);border:1px solid var(--line)}
.mj-phase .dot{width:.75cqmin;height:.75cqmin;border-radius:50%;background:var(--accent);
  box-shadow:0 0 1.4cqmin rgba(217,68,44,.6);animation:mj-pulse 1.8s ease-in-out infinite}
@keyframes mj-pulse{0%,100%{opacity:1}50%{opacity:.35}}

/* 定庄签：第一盘开局落桌心，骰子用点面，四家一行看完 */
.mj-deal{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) scale(.97);z-index:8;
  width:42cqmin;padding:1.6cqmin 1.8cqmin 1.5cqmin;border-radius:1.1cqmin;text-align:center;
  background:linear-gradient(180deg,rgba(14,34,27,.97),rgba(7,18,14,.97));
  border:1px solid rgba(201,164,78,.5);
  box-shadow:0 2.4cqmin 6cqmin -1.6cqmin rgba(0,0,0,.72),0 0 3cqmin rgba(201,164,78,.1),
    inset 0 1px 0 rgba(255,235,190,.08);
  opacity:0;visibility:hidden;transition:opacity .28s ease,transform .28s ease,visibility .28s}
.mj-root.is-dealing .mj-deal{opacity:1;visibility:visible;transform:translate(-50%,-50%) scale(1)}
.mj-root.is-dealing .mj-core{opacity:0;visibility:hidden}
.mj-deal h4{font-family:var(--serif);font-weight:900;font-size:2.2cqmin;letter-spacing:.18em;
  color:var(--brass-hi);text-indent:.18em}
.mj-deal .sub{font-size:1.15cqmin;color:var(--muted);margin:.35cqmin 0 1.2cqmin;line-height:1.5}
.mj-deal-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:.5cqmin}
.mj-deal-cell{display:flex;flex-direction:column;align-items:center;gap:.35cqmin;
  padding:.85cqmin .3cqmin .7cqmin;border-radius:.6cqmin;
  border:1px solid rgba(201,164,78,.18);background:rgba(3,10,8,.5)}
.mj-deal-cell.is-win{border-color:rgba(240,213,138,.65);
  background:linear-gradient(180deg,rgba(201,164,78,.16),rgba(201,164,78,.04))}
.mj-deal-cell .who{font-family:var(--serif);font-weight:900;font-size:1.5cqmin;letter-spacing:.04em;
  max-width:9cqmin;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mj-deal-cell .row{display:flex;gap:.25cqmin;align-items:center}
.mj-deal-cell .sum{font-family:var(--num);font-size:2cqmin;font-weight:700;color:var(--brass-hi);line-height:1}
.mj-deal-cell.is-win .sum{color:#fff0c4}
.mj-deal-cell .wl{font-size:1.08cqmin;color:var(--muted);letter-spacing:.05em;white-space:nowrap}
.mj-deal-cell.is-win .wl{color:var(--ink)}
.mj-deal .foot{margin-top:1cqmin;font-size:1.08cqmin;color:var(--muted);line-height:1.5}
.mj-deal .foot b{color:var(--brass-hi);font-weight:600}

/* ── 座位 ──────────────────────────────────────────────── */
.mj-chair{position:absolute;transform:translate(-50%,-50%);z-index:6}
.mj-plate{position:relative;display:flex;align-items:center;gap:.85cqmin;height:5.9cqmin;
  padding:0 1.2cqmin 0 .55cqmin;border-radius:.9cqmin .35cqmin .9cqmin .35cqmin;white-space:nowrap;
  background:linear-gradient(180deg,rgba(17,40,32,.94),rgba(7,20,15,.96));
  border:1px solid rgba(201,164,78,.34);
  box-shadow:0 .8cqmin 2cqmin -.6cqmin rgba(0,0,0,.55),inset 0 1px 0 rgba(255,235,190,.10);
  transition:border-color .25s,box-shadow .25s}
.mj-wind-seal{position:relative;flex:0 0 auto;width:4.1cqmin;height:4.1cqmin;display:grid;place-items:center;
  border-radius:.55cqmin;font-family:var(--serif);font-weight:900;font-size:2.3cqmin;line-height:1;
  color:var(--brass-hi);border:1px solid rgba(201,164,78,.55);
  background:linear-gradient(160deg,rgba(201,164,78,.16),rgba(0,0,0,.25));
  box-shadow:inset 0 1px 0 rgba(255,240,200,.16),inset 0 -.2cqmin .3cqmin rgba(0,0,0,.35)}
.mj-wind-seal.is-dealer{color:#2a1605;border-color:rgba(255,235,180,.7);
  background:linear-gradient(160deg,var(--brass-hi) 0%,var(--brass) 58%,#96742f 100%);
  box-shadow:0 0 1.6cqmin rgba(201,164,78,.35),inset 0 1px 0 rgba(255,255,255,.5)}
.mj-dp{position:absolute;right:-.7cqmin;top:-.7cqmin;width:1.95cqmin;height:1.95cqmin;display:grid;place-items:center;
  border-radius:.4cqmin;font-family:var(--serif);font-weight:900;font-size:1.15cqmin;color:#fff3e6;
  background:linear-gradient(160deg,#e9563c,#a82c1a);border:1px solid rgba(255,180,150,.5);
  box-shadow:0 0 1.4cqmin rgba(217,68,44,.45)}
.mj-pinfo{display:flex;flex-direction:column;line-height:1.15;min-width:0;align-items:flex-start}
.mj-name{font-family:var(--serif);font-weight:900;font-size:1.95cqmin;letter-spacing:.06em;
  max-width:13cqmin;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--ink)}
.mj-name em{font-style:normal;font-family:var(--sans);font-size:1.15cqmin;font-weight:600;color:#7fb2d8;margin-left:.3cqmin}
.mj-line{font-size:1.15cqmin;color:var(--muted);letter-spacing:.04em;white-space:nowrap}
.mj-line .act{color:var(--accent-hi);font-weight:700}
.mj-line .ting{color:var(--brass-hi);font-weight:700}
.mj-score{margin-left:auto;padding-left:1cqmin;font-family:var(--num);font-size:2.2cqmin;font-weight:700;
  letter-spacing:.01em;font-variant-numeric:tabular-nums;color:var(--brass-hi)}
.mj-score.neg{color:var(--muted)}
.mj-flag{display:none;position:absolute;right:-.7cqmin;top:-1.1cqmin;padding:.05cqmin .8cqmin;border-radius:99px;
  font-size:1.05cqmin;font-weight:800;letter-spacing:.1em;color:#fff3e6;
  background:linear-gradient(160deg,#e9563c,#a82c1a);box-shadow:0 0 1.2cqmin rgba(217,68,44,.45)}
.mj-timer{position:absolute;left:1cqmin;right:1cqmin;bottom:0;height:2px;display:none;
  background:rgba(255,255,255,.08);border-radius:2px;overflow:hidden}
.mj-timer i{display:block;height:100%;width:62%;background:linear-gradient(90deg,var(--accent),var(--accent-hi));
  box-shadow:0 0 1cqmin rgba(217,68,44,.6);animation:mj-timer 9s linear infinite}
@keyframes mj-timer{0%{width:100%}100%{width:0%}}
.mj-turn .mj-plate{border-color:rgba(217,68,44,.72);
  box-shadow:0 .8cqmin 2.2cqmin -.6cqmin rgba(0,0,0,.55),inset 0 1px 0 rgba(255,180,160,.14),
    0 0 2.2cqmin rgba(217,68,44,.22)}
.mj-turn .mj-flag{display:block}
.mj-turn .mj-timer{display:block}
.mj-win .mj-plate{border-color:rgba(255,140,110,.8);box-shadow:0 0 2.4cqmin rgba(217,68,44,.28)}
.mj-win .mj-flag{display:block;background:linear-gradient(160deg,#ff8464,#c0331d);animation:mj-stamp .5s cubic-bezier(.2,1.5,.4,1)}
.mj-ready .mj-flag{display:block;color:#2a1605;
  background:linear-gradient(180deg,var(--brass-hi),var(--brass) 70%,#a8833a);box-shadow:none}
/* 等响应：正在考虑碰/杠/胡的那几家，黄铜边亮起 */
.mj-claim .mj-plate{border-color:rgba(240,213,138,.72);
  box-shadow:0 .8cqmin 2.2cqmin -.6cqmin rgba(0,0,0,.55),0 0 2.2cqmin rgba(201,164,78,.26)}
.mj-claim .mj-flag{display:block;color:#2a1605;
  background:linear-gradient(180deg,var(--brass-hi),var(--brass) 70%,#a8833a);box-shadow:none}
@keyframes mj-stamp{from{transform:scale(1.6) rotate(-8deg);opacity:0}to{transform:none;opacity:1}}

/* ── 牌 ───────────────────────────────────────────────── */
.mj-tile{position:relative;flex:0 0 auto;display:flex;flex-direction:column;align-items:center;
  justify-content:center;line-height:1;overflow:hidden;border-radius:.55cqmin;
  width:4.2cqmin;height:5.8cqmin;
  background:linear-gradient(158deg,#fdf8ec 0%,var(--ivory) 52%,var(--ivory-2) 100%);
  box-shadow:
    inset 0 1px 0 #fffdf5,
    inset 0 -.3cqmin 0 rgba(122,98,54,.38),
    inset 0 0 0 1px rgba(122,98,54,.22),
    0 .28cqmin 0 #b3a074,
    0 .7cqmin 1.1cqmin -.3cqmin rgba(0,0,0,.5)}
.mj-tile::after{content:"";position:absolute;inset:.26cqmin;border-radius:.3cqmin;
  border:1px solid rgba(122,98,54,.1);pointer-events:none}
.mj-tile .t-r{font-family:var(--serif);font-size:2.4cqmin;font-weight:800;line-height:1}
.mj-tile .t-s{font-size:1.55cqmin;font-weight:700;line-height:1;opacity:.85}
.mj-tile.mj-honor .t-r{font-size:2.5cqmin}
.mj-tile.mj-wan{color:#a52a20}
.mj-tile.mj-tong{color:#1c5a80}
.mj-tile.mj-tiao{color:#1a6b47}
.mj-tile.mj-zi{color:#2a3b33}
.mj-tile.mj-zhong{color:#c0392b}
.mj-tile.mj-fa{color:#1a6b47}
.mj-tile.mj-bai{color:#3c6a8f}
.mj-tile.mj-bai::before{content:"";position:absolute;inset:16% 13%;border-radius:.2cqmin;
  border:1.2px solid rgba(47,111,158,.85);box-shadow:inset 0 0 0 1px rgba(47,111,158,.35)}
.mj-tile .t-img{position:absolute;inset:4% 6%;width:88%;height:92%;object-fit:contain;
  pointer-events:none;user-select:none}
.mj-tile.has-face .t-r,.mj-tile.has-face .t-s{display:none}
.mj-tile.mj-laizi{background:linear-gradient(160deg,#fff8e2 0%,#f8e6b8 58%,#e6cd8e 100%);
  box-shadow:inset 0 0 0 1.5px #d8a83c,0 0 1cqmin rgba(216,168,60,.55),0 .28cqmin 0 #b3a074}
.mj-tile.mj-laizi::after{border:1px dashed rgba(150,100,20,.5)}
/* 瓦西子：玻璃牌全桌可见，冷蓝高光区分普通牌；暗牌只给自己翻开 */
.mj-tile.mj-glass{background:linear-gradient(155deg,rgba(255,255,255,.96) 0%,#dff2f6 42%,#b7d9e4 100%);
  box-shadow:inset 0 0 0 1.5px rgba(126,205,225,.9),inset 0 1px 0 #fff,
    0 0 1.1cqmin rgba(126,205,225,.45),0 .28cqmin 0 #8faeb8}
.mj-tile.mj-glass::after{border:1px solid rgba(80,160,185,.5)}
.mj-glass-note{font-size:1.15cqmin;color:#a9dbe8;letter-spacing:.06em}
.mj-70{font-family:var(--num);color:var(--accent-hi)}
.mj-70.is-hot{color:#ff6b52;text-shadow:0 0 1cqmin rgba(255,90,70,.6)}
.mj-tile.mj-back{border:1px solid rgba(201,164,78,.26);
  background:
    radial-gradient(circle at 50% 50%,rgba(201,164,78,.16),transparent 58%),
    linear-gradient(160deg,#1d4939 0%,#123427 58%,#0b241b 100%);
  box-shadow:inset 0 1px 0 rgba(255,255,255,.08),inset 0 -.25cqmin .45cqmin rgba(0,0,0,.45),
    0 .25cqmin 0 #081a13,0 .6cqmin .9cqmin -.3cqmin rgba(0,0,0,.5)}
.mj-tile.mj-back::after{inset:.4cqmin;border-radius:.3cqmin;border:1px solid rgba(201,164,78,.32);
  background:linear-gradient(135deg,rgba(201,164,78,.14),rgba(201,164,78,0) 62%)}
.mj-tile.mj-drawn{box-shadow:
  inset 0 1px 0 #fffdf5,inset 0 -.3cqmin 0 rgba(122,98,54,.38),
  0 0 0 1.5px var(--accent),0 0 1.6cqmin rgba(217,68,44,.4),0 .28cqmin 0 #b3a074}
.mj-tile.mj-last{box-shadow:
  inset 0 1px 0 #fffdf5,inset 0 -.3cqmin 0 rgba(122,98,54,.38),
  0 0 0 1.5px var(--accent),0 0 1.4cqmin rgba(217,68,44,.45),0 .25cqmin 0 #b3a074}
.mj-tile.mj-tiny{width:3cqmin;height:4.15cqmin;border-radius:.45cqmin}
.mj-tile.mj-tiny .t-r{font-size:1.75cqmin}
.mj-tile.mj-tiny .t-s{font-size:1.15cqmin}
.mj-tile.mj-big{width:5cqmin;height:6.9cqmin;border-radius:.65cqmin}
.mj-tile.mj-big .t-r{font-size:2.9cqmin}
.mj-tile.mj-big .t-s{font-size:1.85cqmin}
.mj-tile.mj-horse-hit{box-shadow:inset 0 1px 0 #fffdf5,inset 0 -.3cqmin 0 rgba(122,98,54,.38),
  0 0 0 1.5px var(--brass-hi),0 0 1.4cqmin rgba(240,213,138,.5),0 .25cqmin 0 #b3a074}
.mj-tile.mj-horse-red{box-shadow:inset 0 1px 0 #fffdf5,inset 0 -.3cqmin 0 rgba(122,98,54,.38),
  0 0 0 1.5px var(--accent),0 0 1.4cqmin rgba(217,68,44,.5),0 .25cqmin 0 #b3a074}
/* 被拿来用的那张：侧转 90°，用定尺卡槽裁切，不影响行高 */
.mj-slot{position:relative;flex:0 0 auto;display:grid;place-items:center;overflow:hidden;width:4.15cqmin;height:3cqmin}
.mj-slot .mj-tile{transform:rotate(90deg)}
.mj-hand-gap{flex:0 0 1.8cqmin}

/* ── 副露：归属签 + 牌组 ───────────────────────────────── */
.mj-melds{position:absolute;display:flex;gap:.6cqmin;justify-content:center;align-items:flex-start;
  flex-wrap:wrap;z-index:5;max-width:34cqmin}
.mj-melds-0{left:50%;top:84%;transform:translate(-50%,-100%)}
.mj-melds-2{left:50%;top:23.5%;transform:translate(-50%,-100%)}
.mj-melds-1{left:86.5%;top:57%;transform:translateX(-50%)}
.mj-melds-3{left:13.5%;top:57%;transform:translateX(-50%)}
.mj-meld{position:relative;display:flex;flex-direction:column;gap:.32cqmin;padding:.4cqmin .45cqmin .45cqmin;
  border-radius:.6cqmin;background:rgba(6,18,14,.74);
  box-shadow:inset 0 0 0 1px rgba(201,164,78,.3),0 .5cqmin 1.2cqmin rgba(0,0,0,.45)}
.mj-meld-ribbon{display:inline-flex;align-items:center;gap:.35cqmin;padding:.1cqmin .6cqmin .1cqmin .1cqmin;
  border-radius:.35cqmin;white-space:nowrap;font-size:1.4cqmin;font-weight:700;letter-spacing:.01em;
  color:#2a1605;background:linear-gradient(180deg,var(--brass-hi),var(--brass) 72%,#a8833a);
  box-shadow:0 .2cqmin .6cqmin rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.45)}
.mj-meld-ribbon .seal{width:1.85cqmin;height:1.85cqmin;display:grid;place-items:center;border-radius:.25cqmin;
  font-family:var(--serif);font-weight:900;font-size:1.2cqmin;color:var(--brass-hi);background:#1a2c22;
  box-shadow:inset 0 0 0 1px rgba(201,164,78,.4)}
.mj-meld-ribbon i{font-style:normal;font-weight:600;color:#4a3311;opacity:.8;font-size:1.25cqmin}
.mj-meld-tiles{display:flex;gap:.18cqmin;align-items:flex-start;min-height:4.15cqmin}
.mj-meld.mj-meld-angang .mj-tile.mj-back{box-shadow:inset 0 0 0 1.5px rgba(216,180,90,.5),0 .25cqmin .5cqmin rgba(0,0,0,.5)}

/* ── 手牌 ─────────────────────────────────────────────── */
.mj-hand{position:absolute;display:flex;align-items:flex-end;gap:.28cqmin;z-index:4;
  filter:drop-shadow(0 .6cqmin 1cqmin rgba(0,0,0,.4))}
.mj-hand.mj-bottom{left:50%;transform:translateX(-50%);bottom:1.2%}
.mj-hand.mj-top{left:50%;transform:translateX(-50%);top:1.2%;gap:.2cqmin}
.mj-hand.mj-side{flex-direction:column;gap:.2cqmin}
.mj-hand.mj-left{left:1.4%;top:50%;transform:translateY(-50%)}
.mj-hand.mj-right{right:1.4%;top:50%;transform:translateY(-50%)}

/* ── 牌河 ─────────────────────────────────────────────── */
.mj-river{position:absolute;display:grid;grid-template-columns:repeat(3,max-content);
  gap:.45cqmin .4cqmin;z-index:2;justify-content:center;justify-items:center;align-content:center}
.mj-river.mj-river-0,.mj-river.mj-river-2{grid-template-columns:repeat(6,max-content)}
.mj-river.mj-river-0{left:50%;top:66%;width:32cqmin;transform:translateX(-50%)}
.mj-river.mj-river-2{left:50%;top:33%;width:32cqmin;transform:translate(-50%,-100%)}
.mj-river.mj-river-1{left:65%;top:50%;width:13cqmin;transform:translateY(-50%)}
.mj-river.mj-river-3{left:35%;top:50%;width:13cqmin;transform:translate(-100%,-50%)}
.mj-more{grid-column:1/-1;font-size:1.15cqmin;color:var(--muted);letter-spacing:.06em;
  background:rgba(0,0,0,.28);border-radius:99px;padding:.05cqmin .8cqmin;margin-top:.3cqmin}

/* ── 观战明牌 ─────────────────────────────────────────── */
.mj-rv-wrap{display:flex;flex-direction:column;align-items:center;gap:.4cqmin}
.mj-rv{display:grid;gap:.22cqmin;justify-items:center}
.mj-rv-top{grid-template-columns:repeat(14,max-content)}
.mj-rv-side{grid-template-columns:repeat(2,max-content)}
.mj-ting{padding:.1cqmin .8cqmin;border-radius:99px;font-size:1.1cqmin;font-weight:700;white-space:nowrap;
  color:#2a1605;background:linear-gradient(180deg,var(--brass-hi),var(--brass) 72%,#a8833a);
  box-shadow:0 .2cqmin .6cqmin rgba(0,0,0,.4)}

/* ── 结算账签 ─────────────────────────────────────────── */
.mj-settle{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%) scale(.97);z-index:9;
  width:46cqmin;border-radius:1.2cqmin;overflow:hidden;opacity:0;visibility:hidden;
  background:linear-gradient(180deg,rgba(14,34,27,.97),rgba(7,18,14,.97));
  border:1px solid rgba(201,164,78,.5);
  box-shadow:0 2.8cqmin 7cqmin -1.8cqmin rgba(0,0,0,.75),0 0 4cqmin rgba(201,164,78,.12),
    inset 0 1px 0 rgba(255,235,190,.1);
  transition:opacity .28s ease,transform .28s ease,visibility .28s}
.mj-root.is-settled .mj-settle{opacity:1;visibility:visible;transform:translate(-50%,-50%) scale(1)}
.mj-settle-head{display:flex;align-items:center;gap:1.3cqmin;padding:1.5cqmin 2cqmin 1.2cqmin;
  border-bottom:1px solid var(--line)}
.mj-win-seal{flex:0 0 auto;width:4.6cqmin;height:4.6cqmin;display:grid;place-items:center;border-radius:.7cqmin;
  font-family:var(--serif);font-weight:900;font-size:2.5cqmin;color:#fff3e6;
  background:linear-gradient(160deg,#e9563c,#a82c1a);
  box-shadow:0 0 1.8cqmin rgba(217,68,44,.45),inset 0 1px 0 rgba(255,200,180,.35);
  animation:mj-stamp .5s cubic-bezier(.2,1.5,.4,1) both}
.mj-settle-title{flex:1;min-width:0}
.mj-settle-title b{display:block;font-family:var(--serif);font-weight:900;font-size:2.35cqmin;letter-spacing:.05em;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mj-settle-title span{font-size:1.2cqmin;color:var(--muted)}
.mj-settle-total{text-align:right;flex:0 0 auto}
.mj-settle-total small{display:block;font-size:1.05cqmin;color:var(--muted);letter-spacing:.1em}
.mj-settle-total b{font-family:var(--num);font-size:3.2cqmin;font-weight:700;color:var(--brass-hi);line-height:1.1}
.mj-settle-total b.neg{color:var(--muted)}
.mj-settle-body{padding:1.3cqmin 2cqmin 1.5cqmin;display:flex;flex-direction:column;gap:1.1cqmin}
.mj-fan-row{display:flex;align-items:center;justify-content:space-between;gap:1cqmin}
.mj-chips{display:flex;gap:.4cqmin;flex-wrap:wrap}
.mj-chip{padding:.1cqmin .8cqmin;border-radius:99px;font-size:1.3cqmin;font-weight:600;color:var(--ink);
  background:rgba(201,164,78,.12);border:1px solid rgba(201,164,78,.3)}
.mj-chip.red{color:#fff3e6;background:linear-gradient(160deg,#e9563c,#a82c1a);border-color:rgba(255,180,150,.5)}
.mj-chip.gold{color:#2a1605;background:linear-gradient(180deg,var(--brass-hi),var(--brass) 70%,#a8833a);
  border-color:rgba(255,235,180,.55)}
.mj-pts{font-family:var(--num);font-size:2.1cqmin;font-weight:700;color:var(--brass-hi);white-space:nowrap}
.mj-pts small{font-family:var(--sans);font-size:1.1cqmin;color:var(--muted);font-weight:500;margin-left:.35cqmin}
.mj-horse{display:flex;align-items:center;gap:1cqmin;padding:1cqmin 1.2cqmin;border-radius:.7cqmin;
  background:rgba(3,10,8,.5);border:1px solid rgba(201,164,78,.2)}
.mj-horse>label{font-size:1.05cqmin;letter-spacing:.16em;color:var(--muted);flex:0 0 auto;
  writing-mode:vertical-rl;text-orientation:upright}
.mj-horse-item{display:flex;align-items:center;gap:.45cqmin}
.mj-horse-item .hl{font-size:1.15cqmin;font-weight:700;white-space:nowrap}
.mj-horse-item.is-red .hl{color:var(--accent-hi)}
.mj-horse-item.is-hit .hl{color:var(--brass-hi)}
.mj-horse-item.is-miss{opacity:.55}
.mj-horse-item.is-miss .hl{color:var(--muted)}
.mj-horse-sum{margin-left:auto;font-family:var(--num);font-size:2.1cqmin;font-weight:700;color:var(--brass-hi);
  white-space:nowrap;text-align:right}
.mj-horse-sum small{display:block;font-family:var(--sans);font-size:1.05cqmin;color:var(--muted);font-weight:500;letter-spacing:.03em}
.mj-ledger{display:grid;grid-template-columns:repeat(4,1fr);border-top:1px solid var(--line);padding-top:.9cqmin}
.mj-lg{display:flex;flex-direction:column;align-items:center;gap:.1cqmin;padding:.2cqmin 0}
.mj-lg+.mj-lg{border-left:1px solid rgba(201,164,78,.14)}
.mj-lg small{font-size:1.18cqmin;color:var(--muted);letter-spacing:.05em;white-space:nowrap}
.mj-lg b{font-family:var(--num);font-size:2.3cqmin;font-weight:700;color:var(--brass-hi)}
.mj-lg.neg b{color:var(--muted)}
.mj-lg span{font-family:var(--num);font-size:1.05cqmin;color:var(--dim)}

.mj-wait{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:1.4cqmin;
  font-size:1.9cqmin;color:var(--muted);letter-spacing:.1em;z-index:20;
  background:rgba(4,9,7,.52);backdrop-filter:blur(2px)}
.mj-wait::before{content:"";width:1.8cqmin;height:1.8cqmin;border-radius:50%;
  border:2px solid rgba(201,164,78,.25);border-top-color:rgba(244,231,195,.9);
  animation:mj-spin 1.1s linear infinite}
@keyframes mj-spin{to{transform:rotate(1turn)}}
@media (prefers-reduced-motion:reduce){
  .mj-win-seal,.mj-win .mj-flag,.mj-phase .dot,.mj-wait::before,.mj-timer i{animation:none}}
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

/** 牌面读法：5w -> 5万，C -> 红中（买马 / 听牌标签用） */
function tileText(text) {
  const p = tileParts(text)
  if (!p.suit) {
    const t = String(text || '').trim().toUpperCase()
    return t === 'C' ? '红中' : (p.rank + '')
  }
  return p.rank + p.suit
}

// 牌面素材（lietxia/mahjong_graphic，M+ 授权可商用）：透明底 SVG，按模块自身 URL 取同目录 tiles/
// 好处：牌面是真矢量，放大到任何尺寸都清晰；牌身/铜边仍由上面一套 CSS 画，素材只负责图形。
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
    '<div class="' + cls.join(' ') + '" title="' + esc(tileText(text)) + '">' +
    '<span class="t-r">' + esc(p.rank) + '</span>' +
    (p.suit ? '<span class="t-s">' + esc(p.suit) + '</span>' : '') +
    face.html +
    '</div>'
  )
}

const backHTML = (extra) => '<div class="mj-tile mj-back ' + (extra || '') + '">' + '</div>'

/** 骰子：真点面，不写数字（定庄骰一行四个，数字读不过来） */
function dieHTML(face) {
  const n = Math.max(1, Math.min(6, Number(face) || 1))
  return '<span class="mj-die" data-face="' + n + '">' + '<i></i>'.repeat(n) + '</span>'
}

// 相对 claimer 的座次：1=下家 2=对家 3=上家（顺时针 +1）
const SRC_LABEL = { 1: '下家', 2: '对家', 3: '上家' }

/**
 * 一组副露：上沿挂归属签（风印 + 名字 + 动作 + 自谁），被拿来用的那张侧转 90°。
 * 归属签是这次重画的核心——三张牌孤零零摆着，谁碰的、碰了谁全靠猜。
 */
function meldHTML(m, ownerSeat, ctx) {
  const tiles = m.tiles || []
  const type = m.type
  const from = Number(m.from)
  const rel = (from >= 0 && ownerSeat != null) ? (from - ownerSeat + 4) % 4 : -1
  const ownerWind = ctx && ctx.wind ? ctx.wind(ownerSeat) : ''
  const ownerName = ctx && ctx.name ? ctx.name(ownerSeat) : ''
  const fromName = rel > 0 && ctx && ctx.name ? ctx.name(from) : ''

  const seal = '<span class="seal">' + esc(ownerWind || '·') + '</span>'
  const ribbon =
    '<span class="mj-meld-ribbon" title="' +
      esc([ownerWind, ownerName, MELD_LABEL[type] || type, fromName ? '自 ' + fromName : '']
        .filter(Boolean).join(' · ')) + '">' +
      seal +
      '<b>' + esc(ownerName) + '</b>' +
      '<span>' + esc(MELD_LABEL[type] || type) + '</span>' +
      (fromName ? '<i>自 ' + esc(fromName) + '</i>' : '') +
    '</span>'

  if (type === 'angang') {
    const inner = tiles.slice(1, -1).map((t) => tileHTML(t, 'mj-tiny')).join('')
    return '<span class="mj-meld mj-meld-angang">' + ribbon +
      '<span class="mj-meld-tiles">' + backHTML('mj-tiny') + inner + backHTML('mj-tiny') + '</span></span>'
  }

  // 侧转那张（吃来的）位置：上家靠左、下家靠右、对家中间
  let claimedIdx = -1
  if (type === 'peng' || type === 'gang') {
    claimedIdx = rel === 3 ? 0 : rel === 1 ? tiles.length - 1 : Math.floor(tiles.length / 2)
  }

  const tilesHTML = tiles.map((t, i) => (
    i === claimedIdx
      ? '<span class="mj-slot">' + tileHTML(t, 'mj-tiny') + '</span>'
      : tileHTML(t, 'mj-tiny')
  )).join('')

  return '<span class="mj-meld" title="' + esc([MELD_LABEL[type] || type, fromName ? '自 ' + fromName : '']
    .filter(Boolean).join(' · ')) + '">' + ribbon +
    '<span class="mj-meld-tiles">' + tilesHTML + '</span></span>'
}

/** 座位显示位：自己在下方(0)，其余按顺时针摊到右/上/左。 */
function chairSlot(displayIdx) {
  return [
    { x: 50, y: 87, hand: 'mj-bottom' },
    { x: 86.5, y: 50, hand: 'mj-side mj-right' },
    { x: 50, y: 13, hand: 'mj-top' },
    { x: 13.5, y: 50, hand: 'mj-side mj-left' },
  ][displayIdx % 4]
}

const WIND_ORDER = ['东', '南', '西', '北']

// ---------------------------------------------------------------- 沙盘

let laiziText = ''      // 本局赖子牌面（"C"）；沙盘给这类牌打金框

export function create() {
  let stage = null
  let ready = false
  let last = null
  let names = {}

  function seatName(seat) {
    const n = names[seat]
    return String(n != null ? n : '座位 ' + (Number(seat) + 1)).replace(/^mahjong_/, '')
  }

  function draw(frame) {
    if (!stage) return
    const f = frame || {}
    const mj = (f.extra && f.extra.mj) || {}
    const seats = mj.seats || []
    const me = mj.me || null
    const mySeat = me ? me.seat : null
    laiziText = mj.joker || ''      // 红中赖子：沙盘给这类牌打金框

    const winds = Array.isArray(mj.winds) ? mj.winds : []
    const windOf = (seat) => (seat != null && winds[seat]) || ''
    const nameOf = (seat) => (seat == null ? '' : seatName(seat))
    const roundWind = String(mj.roundWind || '').slice(0, 1) || windOf(mj.dealer >= 0 ? mj.dealer : 0) || '东'

    const wait = stage.querySelector('.mj-wait')
    const started = seats.some((s) => (s.handCount || 0) > 0) || (me && me.hand && me.hand.length)
    if (wait) wait.style.display = started ? 'none' : 'flex'

    // ── 桌心：圈风盘
    const compass = stage.querySelector('.mj-compass')
    if (compass) {
      compass.querySelectorAll('.mj-cw').forEach((el) => {
        el.classList.toggle('is-round', el.getAttribute('data-w') === roundWind)
      })
      const coreChar = compass.querySelector('.mj-compass-core b')
      if (coreChar) coreChar.textContent = roundWind
    }

    // ── 读数：牌墙 / 骰 / 盘次
    const metaEl = stage.querySelector('.mj-meta')
    const left = Number(mj.wallLeft || 0)
    const dice = Array.isArray(mj.dice) ? mj.dice : []
    const handNo = Number.isFinite(mj.handNo) ? mj.handNo : null
    const maxHands = Number(mj.maxHands || 0)
    const metaBits = [
      '<span>牌墙 ' + left + ' 张</span>',
      mj.discardLimit
        ? '<span class="sep"></span><span class="mj-70' +
          (mj.discardTotal >= mj.discardLimit - 10 ? ' is-hot' : '') + '">出牌 ' +
          mj.discardTotal + '/' + mj.discardLimit + '</span>'
        : '',
      dice.length ? '<span class="sep"></span><span class="mj-dice">' + dice.map(dieHTML).join('') + '</span>' : '',
      handNo != null
        ? '<span class="sep"></span><span>第 ' + (handNo + 1) + ' / ' + (maxHands || '?') + ' 盘</span>'
        : '',
      laiziText ? '<span class="sep"></span><span class="joker">赖子 ' + esc(tileText(laiziText)) + '</span>' : '',
      (mj.doraOn && (mj.doraIndicators || []).length)
        ? '<span class="sep"></span><span class="dora">宝牌 ' +
          esc((mj.doraKinds || []).map(tileText).join(' ') || '—') +
          '（指示 ' + esc((mj.doraIndicators || []).map(tileText).join(' ')) + '）</span>'
        : '',
      mj.lastGang
        ? '<span class="sep"></span><span class="gang">' + esc(
            (mj.lastGang.label || '杠') + ' ' + (mj.lastGang.points || 0) + ' 分 · ' +
            (Number(mj.lastGang.payer) >= 0
              ? nameOf(mj.lastGang.payer) + '付'
              : '三家各付')) + '</span>'
        : '',
    ].filter(Boolean).join('')
    if (metaEl) metaEl.innerHTML = metaBits

    // ── 阶段条：圈风 · 谁在动（盘次已经在上面那条读数里，不重复）
    const actSeat = mj.toAct != null ? mj.toAct : null
    const actName = actSeat != null ? nameOf(actSeat) : ''
    const phaseBits = [
      roundWind + '风圈',
      mj.phase === 'turn' && actName ? actName + ' ' + (PHASE_LABEL.turn || '行牌') : '',
      mj.phase === 'claim' ? (PHASE_LABEL.claim || '等响应') : '',
      mj.phase === 'over' ? (PHASE_LABEL.over || '本盘结束') : '',
    ].filter(Boolean).join(' · ')
    const phaseEl = stage.querySelector('.mj-phase')
    if (phaseEl) {
      phaseEl.innerHTML = '<span class="dot"></span><span>' + esc(phaseBits) + '</span>'
    }

    // ── 定庄：第一盘开局（还没人打过牌）在桌心落一张定庄签，四家各两骰、点大者坐庄
    const rolls = Array.isArray(mj.dealerRolls) ? mj.dealerRolls : []
    const res = mj.lastResult
    const noDiscard = seats.every((s) => !(s.discards || []).length)
    const isDealing = rolls.length > 0 && handNo === 0 && mj.phase !== 'over' && noDiscard && !res
    stage.classList.toggle('is-dealing', isDealing)
    const dealEl = stage.querySelector('.mj-deal')
    if (dealEl) {
      dealEl.innerHTML = isDealing
        ? '<h4>定 庄</h4>' +
          '<div class="sub">第一盘 · 四家各摇两骰，点数最大者坐庄（平点只重摇并列者）</div>' +
          '<div class="mj-deal-grid">' + rolls.map((r) => {
            const win = r.seat === mj.dealer
            const dd = Array.isArray(r.dice) ? r.dice : []
            return '<div class="mj-deal-cell' + (win ? ' is-win' : '') + '">' +
              '<span class="who">' + esc(nameOf(r.seat)) + '</span>' +
              '<span class="row">' + dd.map(dieHTML).join('') + '</span>' +
              '<span class="sum">' + esc(r.total) + '</span>' +
              '<span class="wl">' + esc((windOf(r.seat) || '') + (win ? ' · 庄' : '')) + '</span>' +
              '</div>'
          }).join('') + '</div>' +
          '<div class="foot">庄家那两颗骰子兼作第一盘开牌骰 · 东随庄走，其余按出牌顺序排 南 西 北</div>'
        : ''
    }

    // ── 结算账签
    const settle = stage.querySelector('.mj-settle')
    const settled = Boolean(res && (res.winners && res.winners.length || res.label === 'liuju' || res.label === 'timeout'))
    stage.classList.toggle('is-settled', settled)
    if (settle) {
      if (!settled) {
        settle.innerHTML = ''
      } else {
        settle.innerHTML = settleHTML(res, { mj, nameOf, windOf, roundWind, handNo, maxHands })
      }
    }

    // ── 座位与手牌
    const winners = new Set((res && res.winners) || [])
    const claimSeats = new Set(Array.isArray(mj.claimSeats) ? mj.claimSeats : [])
    const lastDiscard = mj.lastDiscard || null
    let handHTML = {}
    let chairHTML = []
    let meldBox = {}
    const meldCtx = { wind: windOf, name: nameOf }

    seats.forEach((s) => {
      const displayIdx = mySeat == null ? s.seat : ((s.seat - mySeat + 4) % 4)
      const slot = chairSlot(displayIdx)
      const name = nameOf(s.seat)
      const short = name
      const turn = mj.toAct != null && mj.toAct === s.seat && mj.phase === 'turn'
      const isWin = winners.has(s.seat)
      const isClaim = mj.phase === 'claim' && !isWin && claimSeats.has(s.seat)
      const cls = ['mj-chair', 'mj-chair-' + displayIdx]
      if (turn) cls.push('mj-turn')
      if (isWin) cls.push('mj-win')
      if (isClaim) cls.push('mj-claim')
      if (s.ready && !turn && !isWin && !isClaim) cls.push('mj-ready')
      const isMe = mySeat != null && s.seat === mySeat
      const scoreTxt = (s.score > 0 ? '+' : '') + s.score
      const scoreCls = 'mj-score' + (Number(s.score) < 0 ? ' neg' : '')

      const subBits = [
        '<span>' + (s.handCount || 0) + ' 张</span>',
        s.ready ? '<span class="ting">听</span>' : '',
        turn ? '<span class="act">行动中</span>' : '',
      ].filter(Boolean).join(' · ')

      const plate =
        '<div class="mj-plate">' +
        '<span class="mj-wind-seal' + (s.dealer ? ' is-dealer' : '') + '">' + esc(s.wind || '·') +
          (s.dealer ? '<span class="mj-dp">庄</span>' : '') + '</span>' +
        '<span class="mj-pinfo">' +
        '<span class="mj-name" title="' + esc(name) + '">' + esc(short) +
          (isMe ? '<em>· 你</em>' : '') + '</span>' +
        '<span class="mj-line">' + subBits + '</span>' +
        '</span>' +
        '<span class="' + scoreCls + '">' + esc(scoreTxt) + '</span>' +
        '<span class="mj-flag">' + (isWin ? '胡' : turn ? '行动' : isClaim ? '响应' : '听') + '</span>' +
        '<span class="mj-timer"><i></i></span>' +
        '</div>'

      meldBox[displayIdx] = (s.melds || []).map((m) => meldHTML(m, s.seat, meldCtx)).join('')

      chairHTML.push(
        '<div class="' + cls.join(' ') + '" style="left:' + slot.x + '%;top:' + slot.y + '%">' +
        plate +
        '</div>'
      )

      // 手牌：自己全亮；对手只按公开情报亮玻璃牌，暗牌留牌背。摸到的牌单独隔一格放最右
      if (isMe && me && (me.hand || []).length) {
        const hand = [...(me.hand || [])]
        const flags = [...(me.handTransparent || [])]
        const draw = me.draw || ''
        let drawn = '', drawnGlass = false
        if (draw) {
          const di = hand.indexOf(draw)
          if (di >= 0) {
            drawn = hand.splice(di, 1)[0]
            drawnGlass = Boolean(flags.splice(di, 1)[0])
          }
        }
        const normal = hand.map((t, i) =>
          tileHTML(t, 'mj-big' + (flags[i] ? ' mj-glass' : ''))).join('')
        handHTML[displayIdx] = normal + (drawn
          ? '<span class="mj-hand-gap"></span>' +
            tileHTML(drawn, 'mj-drawn mj-big' + (drawnGlass ? ' mj-glass' : '')) : '')
      } else if (Array.isArray(s.hand) && s.hand.length) {
        // 观战 / 回放明牌：四家全亮，玻璃牌照旧带冷蓝高光
        const revealed = [...s.hand]
        const flags = [...(s.handTransparent || [])]
        const draw = s.draw || ''
        let drawn = '', drawnGlass = false
        if (draw) {
          const di = revealed.indexOf(draw)
          if (di >= 0) {
            drawn = revealed.splice(di, 1)[0]
            drawnGlass = Boolean(flags.splice(di, 1)[0])
          }
        }
        const tileCls = displayIdx === 0 ? 'mj-big' : 'mj-tiny'
        const glassOf = (t, i) => tileHTML(t, tileCls + (flags[i] ? ' mj-glass' : ''))
        if (displayIdx === 0) {
          handHTML[displayIdx] = revealed.map(glassOf).join('') +
            (drawn ? '<span class="mj-hand-gap"></span>' +
              tileHTML(drawn, 'mj-drawn mj-big' + (drawnGlass ? ' mj-glass' : '')) : '')
        } else {
          const cls2 = displayIdx === 2 ? 'mj-rv mj-rv-top' : 'mj-rv mj-rv-side'
          const waits = (s.waiting || []).slice(0, 3).map(tileText).join(' / ')
          const tingHTML = waits
            ? '<span class="mj-ting">听 ' + esc(waits) + '</span>'
            : ''
          handHTML[displayIdx] = '<div class="mj-rv-wrap"><div class="' + cls2 + '">' +
            revealed.map(glassOf).join('') +
            (drawn ? tileHTML(drawn, 'mj-tiny mj-drawn' +
              (drawnGlass ? ' mj-glass' : '')) : '') + '</div>' + tingHTML + '</div>'
        }
      } else {
        // 座位遮蔽视角：只亮对手已公开的玻璃牌，其余按暗牌张数给牌背
        const glass = []
        Object.entries(s.openCounts || {}).forEach(([t, n]) => {
          for (let i = 0; i < Number(n); i++) glass.push(t)
        })
        const small = displayIdx !== 0
        const tileCls = small ? 'mj-tiny' : 'mj-big'
        handHTML[displayIdx] = glass.map((t) => tileHTML(t, tileCls + ' mj-glass')).join('') +
          Array.from({ length: Math.min(s.opaqueCount || 0, 14) }, () =>
            backHTML(small ? '' : 'mj-big')).join('')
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
        const glass = s.discardsTransparent[extra + i]
        return tileHTML(t, 'mj-tiny' + (glass ? ' mj-glass' : '') + (isLast ? ' mj-last' : ''))
      }).join('') + (extra > 0 ? '<span class="mj-more">+' + extra + '</span>' : '')
    })
  }

  /** 桌心结算账签：番型 + 逐张马牌 + 四家一行结清，零和一眼可验。 */
  function settleHTML(res, ctx) {
    const { mj, nameOf, windOf, roundWind, handNo, maxHands } = ctx
    const winners = Array.isArray(res.winners) ? res.winners : []
    const deltas = Array.isArray(res.deltas) ? res.deltas : []
    const gangDeltas = Array.isArray(res.gang_deltas) ? res.gang_deltas : [0, 0, 0, 0]
    const label = WIN_LABEL[res.label] || res.label || ''
    const who = winners.length ? nameOf(winners[0]) : ''
    const gain = winners.length
      ? Number(deltas[winners[0]] || 0) + Number(gangDeltas[winners[0]] || 0) : 0
    const fans = Array.isArray(res.fans) ? res.fans.slice(0, 4) : []
    const horseList = Array.isArray(res.horses) ? res.horses : []

    const head =
      '<div class="mj-settle-head">' +
      '<div class="mj-win-seal">' + (res.label === 'liuju' || res.label === 'timeout' ? '终' : '胡') + '</div>' +
      '<div class="mj-settle-title">' +
      '<b>' + esc([who, label].filter(Boolean).join(' · ') || '本盘结束') + '</b>' +
      '<span>' + esc([
        roundWind ? roundWind + '风圈' : '',
        handNo != null ? '第 ' + (handNo + 1) + ' / ' + (maxHands || '?') + ' 盘' : '',
      ].filter(Boolean).join(' · ')) + '</span>' +
      '</div>' +
      (winners.length
        ? '<div class="mj-settle-total"><small>本盘合计</small><b class="' + (gain < 0 ? 'neg' : '') + '">' +
          (gain > 0 ? '+' : '') + esc(gain) + '</b></div>'
        : '') +
      '</div>'

    let body = ''
    if (res.liuju && !winners.length) {
      const dd = Array.isArray(res.liuju.deltas) ? res.liuju.deltas : []
      const parts = mj.seats.map((s) => {
        const d = Number(dd[s.seat] || 0)
        return d ? '<span class="who">' + esc(nameOf(s.seat)) + '</span> ' +
          (d > 0 ? '+' : '') + esc(d) : ''
      }).filter(Boolean)
      if (parts.length) {
        const ready = Array.isArray(res.liuju.ready) ? res.liuju.ready.length : 0
        body = '<div class="mj-settle-body"><div class="mj-gang-row"><label>未听罚</label>' +
          parts.join(' · ') + '<small>' + ready + ' 家听牌</small></div></div>'
      }
    }
    if (winners.length) {
      const chips = fans.map((x, i) =>
        '<span class="mj-chip' + (i === 0 ? ' red' : '') + '">' + esc(x) + '</span>'
      ).join('') + (res.fan ? '<span class="mj-chip gold">' + esc(res.fan) + ' 番</span>' : '')
      const pts = Number(res.horse_points || 0)
      const fanOnly = gain - pts * 3 - Number(gangDeltas[winners[0]] || 0)
      const fanRow = '<div class="mj-fan-row"><div class="mj-chips">' + chips + '</div>' +
        '<div class="mj-pts">' + (fanOnly > 0 ? '+' : '') + esc(fanOnly) +
        (res.label === 'dianpao' ? '<small>点炮付</small>' : '<small>三家各付</small>') + '</div></div>'

      let horse = ''
      if (horseList.length) {
        const items = horseList.map((h) => {
          const reason = h.reason || (h.hit ? 'zhong' : 'miss')
          const cls = reason === 'red' ? 'is-red' : reason === 'zhong' ? 'is-hit' : 'is-miss'
          const tileCls = reason === 'red' ? ' mj-horse-red' : reason === 'zhong' ? ' mj-horse-hit' : ''
          // 马牌摆出来，数值直接挂旁边：红中马 +2、中马 +1、没中不占视线
          const txt = reason === 'red' ? '红中马+' + (h.points || 2)
            : reason === 'zhong' ? '中马+' + (h.points || 1) : '未中'
          const tip = reason === 'red' ? '红中马 +' + (h.points || 2)
            : reason === 'zhong' ? '中马 +' + (h.points || 1) : '未中'
          return '<span class="mj-horse-item ' + cls + '" title="' + esc(tip) + '">' +
            tileHTML(h.tile, 'mj-tiny' + tileCls) +
            '<span class="hl">' + esc(txt) + '</span></span>'
        }).join('')
        horse = '<div class="mj-horse"><label>买马</label>' + items +
          '<span class="mj-horse-sum">+' + esc(res.horse_gain || 0) +
          '<small>三家各付 ' + esc(res.horse_points || 0) + '</small></span></div>'
      }

      let gangRow = ''
      if (gangDeltas.some((d) => Number(d))) {
        const parts = mj.seats.map((s) => {
          const d = Number(gangDeltas[s.seat] || 0)
          return d ? '<span class="who">' + esc(nameOf(s.seat)) + '</span> ' +
            (d > 0 ? '+' : '') + esc(d) : ''
        }).filter(Boolean)
        gangRow = '<div class="mj-gang-row"><label>杠分</label>' + parts.join(' · ') + '</div>'
      }

      const ledger = '<div class="mj-ledger">' + mj.seats.map((s) => {
        const d = Number(deltas[s.seat] || 0) + Number(gangDeltas[s.seat] || 0)
        const total = Number(s.score || 0)
        return '<div class="mj-lg' + (d < 0 ? ' neg' : '') + '">' +
          '<small>' + esc((s.wind || windOf(s.seat) || '') + ' · ' + nameOf(s.seat)) + '</small>' +
          '<b>' + (d > 0 ? '+' : '') + esc(d) + '</b>' +
          '<span>总分 ' + (total > 0 ? '+' : '') + esc(total) + '</span>' +
          '</div>'
      }).join('') + '</div>'

      body = '<div class="mj-settle-body">' + fanRow + gangRow + horse + ledger + '</div>'
    }

    return head + body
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
        '<div class="mj-felt"><div class="mj-emblem">瓦西子</div></div>' +
        [0, 1, 2, 3].map((i) =>
          '<div class="mj-river mj-river-' + i + '"></div>'
        ).join('') +
        '<div class="mj-core">' +
          '<div class="mj-compass">' +
            '<span class="mj-cw mj-cw-e" data-w="东">东</span>' +
            '<span class="mj-cw mj-cw-s" data-w="南">南</span>' +
            '<span class="mj-cw mj-cw-w" data-w="西">西</span>' +
            '<span class="mj-cw mj-cw-n" data-w="北">北</span>' +
            '<div class="mj-compass-core"><small>圈风</small><b>东</b></div>' +
          '</div>' +
          '<div class="mj-meta"></div>' +
          '<div class="mj-phase"></div>' +
        '</div>' +
        [0, 1, 2, 3].map((i) =>
          '<div class="mj-melds mj-melds-' + i + '"></div>'
        ).join('') +
        '<div class="mj-chairs"></div>' +
        '<div class="mj-hand mj-hand-0 mj-bottom"></div>' +
        '<div class="mj-hand mj-hand-1 mj-side mj-right"></div>' +
        '<div class="mj-hand mj-hand-2 mj-top"></div>' +
        '<div class="mj-hand mj-hand-3 mj-side mj-left"></div>' +
        '<div class="mj-deal"></div>' +
        '<div class="mj-settle"></div>' +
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

// ---- adapt：raw 帧 → ViewFrame（raw 形状由 games/waxizi-mahjong/engine.py 的 observe 决定）----

function baseMahjongFrame(v, size) {
  const src = v || {}
  const players = src.players || []
  const seats = players.map((p, i) => ({
    seat: typeof p.seat === 'number' ? p.seat : i,
    handCount: Number(p.hand_count || 0),
    melds: Array.isArray(p.melds) ? p.melds : [],
    discards: Array.isArray(p.discards) ? p.discards : [],
    discardsTransparent: Array.isArray(p.discards_transparent) ? p.discards_transparent : [],
    openTiles: Array.isArray(p.open_tiles) ? p.open_tiles : [],
    openCounts: p.open_counts && typeof p.open_counts === 'object' ? p.open_counts : {},
    opaqueCount: Number(p.opaque_count || 0),
    score: Number(p.score || 0),
    dealer: Boolean(p.dealer),
    wind: typeof p.wind === 'string' ? p.wind : '',
    ready: Boolean(p.ready),
    // 明牌帧 / 回放才有的字段：没给就是 null，渲染时回落成牌背
    hand: Array.isArray(p.hand) ? p.hand : null,
    handTransparent: Array.isArray(p.hand_transparent) ? p.hand_transparent : [],
    draw: typeof p.draw === 'string' ? p.draw : '',
    waiting: Array.isArray(p.waiting) ? p.waiting : [],
    shanten: typeof p.shanten === 'number' ? p.shanten : null,
  }))
  const mj = {
    phase: src.phase || 'turn',
    handNo: Number(src.hand_no != null ? src.hand_no : NaN),
    maxHands: Number(src.max_hands || 0),
    dice: Array.isArray(src.dice) ? src.dice : [],
    wallLeft: Number(src.wall_left || 0),
    reserve: Number(src.wall_reserve || 0),
    dealer: typeof src.dealer === 'number' ? src.dealer : -1,
    winds: Array.isArray(src.winds) ? src.winds : [],
    roundWind: typeof src.round_wind === 'string' ? src.round_wind : '',
    dealerRolls: Array.isArray(src.dealer_rolls) ? src.dealer_rolls : [],
    buyHorse: Boolean(src.buy_horse),
    horseCount: Number(src.horse_count || 0),
    joker: typeof src.joker === 'string' ? src.joker : '',
    doraOn: Boolean(src.dora),
    doraIndicators: Array.isArray(src.dora_indicators) ? src.dora_indicators : [],
    doraKinds: Array.isArray(src.dora_kinds) ? src.dora_kinds : [],
    toAct: typeof src.to_act === 'number' ? src.to_act : null,
    claimSeats: Array.isArray(src.claim_seats) ? src.claim_seats : [],
    lastDiscard: src.last_discard || null,
    lastDraw: src.last_draw || null,
    lastWin: src.last_win || null,
    lastGang: src.last_gang || null,
    gangDeltas: Array.isArray(src.gang_deltas) ? src.gang_deltas : [0, 0, 0, 0],
    lastResult: src.last_result || null,
    transparentPerKind: Number(src.transparent_per_kind || 2),
    discardTotal: Number(src.discard_total || 0),
    discardLimit: Number(src.discard_limit || 0),
    lastLiuju: src.last_liuju || null,
    matchDone: Boolean(src.match_done),
    spectator: false,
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
    mj.spectator = Boolean(raw && raw.spectator)
    if (priv && priv.seat != null) {
      mj.me = {
        seat: Number(priv.seat),
        hand: priv.hand || [],
        handTransparent: priv.hand_transparent || [],
        melds: priv.melds || [],
        draw: priv.draw || '',
        waiting: priv.waiting || [],
        shanten: typeof priv.shanten === 'number' ? priv.shanten : null,
        canWin: Boolean(priv.can_win),
      }
    }
    // 观众帧：engine.spectate() 已经把四家手牌放进 players[].hand，baseMahjongFrame 已带出来
    return f
  },
  replay(rawTurn, ctx) {
    // 回放：每个座位一份自己视角，手牌各在各的 private 里，合起来是上帝视角
    let visible
    let specVisible = null
    const hands = {}
    const draws = {}
    const waits = {}
    const shantens = {}
    for (const o of rawTurn.obs || []) {
      const v = o.visible
      if (!visible && v && v.players && v.players.length) visible = v
      const p = o.private
      if (p && Array.isArray(p.hand) && p.hand.length) {
        hands[o.seat] = p.hand
        draws[o.seat] = p.draw || ''
        waits[o.seat] = p.waiting || []
        shantens[o.seat] = typeof p.shanten === 'number' ? p.shanten : null
      }
    }
    if (rawTurn.spectator && rawTurn.spectator.visible) {
      specVisible = rawTurn.spectator.visible
    }
    const src = specVisible && Array.isArray(specVisible.players) && specVisible.players.length
      ? specVisible : visible
    const f = baseMahjongFrame(src, ctx.size)
    const mj = f.extra.mj
    mj.spectator = true           // 回放固定上帝视角：四家明牌
    const any = Object.keys(hands)[0]
    mj.seats.forEach((s) => {
      if (!(Array.isArray(s.hand) && s.hand.length)) {
        const h = hands[s.seat]
        if (h && h.length) {
          s.hand = h
          s.draw = draws[s.seat] || ''
          s.waiting = waits[s.seat] || []
          s.shanten = shantens[s.seat] != null ? shantens[s.seat] : null
        }
      }
    })
    if (any != null && !mj.seats.some((s) => Array.isArray(s.hand) && s.hand.length)) {
      // 老回放没有四家 private 时的兜底：只展示拿得到的那一家
      mj.spectator = false
      mj.me = {
        seat: Number(any),
        hand: hands[any],
        melds: (rawTurn.obs || []).find((o) => o.seat === Number(any) && o.private)?.private?.melds || [],
        draw: '',
        waiting: [],
        shanten: null,
        canWin: false,
      }
    }
    return f
  },
}