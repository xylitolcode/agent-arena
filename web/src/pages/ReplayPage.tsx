import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { GameView } from '@/components/GameView'
import { useGameViewDescriptor } from '@/games/descriptor'
import { adaptViewFrameReplay, loadGameAdapt, type GameAdapt } from '@/games/sandbox'
import type { ViewFrame } from '@/games/types'
import { getApi } from '@/lib/api'
import type { ReplayMeta } from '@/lib/api'
import { friendlyBotName } from '@/lib/labels'
import type { ArenaReplay, ReplayTurn } from '@/types'

export function ReplayPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const matchId = searchParams.get('match_id')
  const gameParam = searchParams.get('game')

  const [meta, setMeta] = useState<ReplayMeta | null>(null)
  const [replay, setReplay] = useState<ArenaReplay | null>(null)
  const [loading, setLoading] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [input, setInput] = useState(matchId ?? '')

  // 游戏来源优先级：URL ?game= → 回放元数据 game_slug → 回放本体 game_slug。
  // 不再回退「第一个互动游戏」：手输别的游戏的编号时，那会拿错沙盘导致画面空白。
  const effectiveGame = gameParam || meta?.game_slug || replay?.game_slug || null
  const { descriptor, error: descError } = useGameViewDescriptor(effectiveGame ?? '')

  useEffect(() => {
    setInput(matchId ?? '')
    setPlaying(false)
    setIndex(0)
    setError(null)
    setNotice(null)
    setMeta(null)

    if (!matchId) {
      setReplay(null)
      setLoading(false)
      return
    }

    setReplay(null)
    setLoading(true)
    let alive = true
    const api = getApi()
    api
      .getReplayMeta(matchId)
      .then((m) => {
        if (alive) setMeta(m)
      })
      .catch(() => {
        /* meta 缺失不阻断，body 可能仍可取 */
      })
    api
      .getReplayBody(matchId)
      .then((body) => {
        if (!alive) return
        setReplay(body)
      })
      .catch((e: unknown) => {
        if (!alive) return
        setReplay(null)
        setNotice(e instanceof Error ? e.message : '回放加载失败，请稍后重试')
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [matchId])

  useEffect(() => {
    if (!replay) {
      setError(null)
    } else if (replay.format !== 'arena-replay') {
      setError(`不支持的格式: ${String(replay.format)}`)
    } else if (typeof replay.version !== 'number') {
      setError('缺少 version 字段')
    } else {
      setError(null)
    }
  }, [replay])

  // turns 每条是「动作前」的局面，最后一手走完后的终局单独放在 replay.final。
  // 拼成 frames 一起放，否则回放会停在倒数第二帧。
  const frames = useMemo<ReplayTurn[]>(() => {
    const list = replay?.turns ?? []
    if (replay?.final) {
      return [...list, { t: replay.final.t, obs: replay.final.obs, hash: '' }]
    }
    return list
  }, [replay])
  const total = frames.length

  useEffect(() => {
    if (!playing) return
    const ms = Math.max(120, 700 / speed)
    const timer = setInterval(() => {
      setIndex((i) => Math.min(i + 1, Math.max(0, total - 1)))
    }, ms)
    return () => clearInterval(timer)
  }, [playing, speed, total])

  useEffect(() => {
    if (playing && index >= total - 1) setPlaying(false)
  }, [playing, index, total])

  // 沙盘 adapt（可选）：优先沙盘自带 replay 归一；无 adapt/失败则由页面占位兜底（P4 已删 board.frameFrom* 副本）。
  const [gameAdapt, setGameAdapt] = useState<GameAdapt | null>(null)
  useEffect(() => {
    let disposed = false
    setGameAdapt(null)
    if (!descriptor) return
    void loadGameAdapt(descriptor).then((a) => {
      if (!disposed) setGameAdapt(a)
    })
    return () => {
      disposed = true
    }
  }, [descriptor])

  const frame = useMemo<ViewFrame | null>(() => {
    const turn = frames[index]
    if (!turn || !descriptor) return null
    return adaptViewFrameReplay(descriptor, turn, gameAdapt)
  }, [index, frames, descriptor, gameAdapt])

  const clampIndex = (i: number) => Math.min(Math.max(0, i), Math.max(0, total - 1))
  const cur = frames[index]

  function loadById(e: FormEvent) {
    e.preventDefault()
    const v = input.trim()
    // 手输编号不带 game：具体游戏由回放元数据决定，避免沿用旧游戏的 ?game=
    setSearchParams(v ? { match_id: v } : {})
  }

  const shownError = error ?? descError

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex flex-col gap-2">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div className="flex flex-col gap-1">
            <h1 className="text-2xl font-semibold tracking-tight">回放</h1>
            <p className="text-sm text-muted-foreground">
              逐步回看对局{descriptor ? ` · ${descriptor.name}` : ''}
            </p>
          </div>
          <form onSubmit={loadById} className="flex items-center gap-2">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="输入对局编号"
              className="w-44 rounded-md border border-border bg-background px-2 py-1 text-xs"
            />
            <button
              type="submit"
              className="rounded-md border border-border px-2 py-1 text-xs hover:bg-accent"
            >
              加载
            </button>
          </form>
        </div>
        {notice && (
          <div className="rounded-md border border-amber-500/40 bg-amber-500/10 p-2 text-xs text-amber-300">
            {notice}
          </div>
        )}
      </header>

      {shownError ? (
        <div className="rounded-lg border border-destructive/40 bg-card/40 p-6 text-sm text-destructive">
          {shownError}
        </div>
      ) : !replay ? (
        <div className="grid min-h-64 place-items-center rounded-lg border border-dashed border-border bg-card/40 p-10 text-center text-sm text-muted-foreground">
          {loading
            ? '正在加载回放…'
            : matchId
              ? '回放加载失败，请检查对局编号或稍后重试。'
              : '输入对局编号加载回放，也可从挑战结果页直接进入。'}
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
          {descriptor ? (
            // 沙盘按容器宽度自撑：grid 的 auto 列没有宽度基准，必须显式给宽，否则渲染容器宽 0
            <div className="h-[clamp(320px,52vh,560px)] w-full lg:w-[440px] lg:shrink-0">
              <GameView
                descriptor={descriptor}
                frame={frame}
                seatNames={Object.fromEntries(
                  (replay?.bots ?? []).map((b) => [b.seat, friendlyBotName(b.name)]),
                )}
              />
            </div>
          ) : (
            <div className="grid h-[352px] w-[352px] place-items-center rounded-lg border border-border bg-card/40 p-4 text-center text-sm text-muted-foreground">
              {effectiveGame
                ? '加载游戏…'
                : '无法识别该回放所属的游戏，请从对应对局结果页进入'}
            </div>
          )}
          <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setIndex(clampIndex(index - 1))}
                className="rounded-md border border-border px-2 py-1 text-sm hover:bg-accent"
              >
                ‹
              </button>
              <button
                type="button"
                onClick={() => setPlaying((p) => !p)}
                className="rounded-md bg-primary px-3 py-1 text-sm font-medium text-primary-foreground hover:opacity-90"
              >
                {playing ? '暂停' : '播放'}
              </button>
              <button
                type="button"
                onClick={() => setIndex(clampIndex(index + 1))}
                className="rounded-md border border-border px-2 py-1 text-sm hover:bg-accent"
              >
                ›
              </button>
              <select
                value={speed}
                onChange={(e) => setSpeed(Number(e.target.value))}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              >
                <option value={0.5}>0.5×</option>
                <option value={1}>1×</option>
                <option value={2}>2×</option>
              </select>
              <span className="ml-auto text-xs text-muted-foreground">
                第 {cur?.t ?? 0} / {Math.max(0, total - 1)} 手
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={Math.max(0, total - 1)}
              value={index}
              onChange={(e) => setIndex(Number(e.target.value))}
              className="w-full accent-[var(--primary)]"
            />
            <div className="flex flex-col gap-2">
              {replay.bots.map((b) => (
                <div
                  key={b.seat}
                  className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
                >
                  <span className="flex items-center gap-2">
                    <span
                      className="inline-block size-2 rounded-full"
                      style={{ background: b.seat === 0 ? '#60a5fa' : '#f472b6' }}
                    />
                    {friendlyBotName(b.name)}
                  </span>
                  <span className="font-medium">得分 {replay.results.scores[b.seat] ?? 0}</span>
                </div>
              ))}
            </div>
            {meta && (
              <p className="mt-auto text-xs text-muted-foreground">
                对局 {meta.match_id} · 共 {meta.turns} 手 · 已存档校验
              </p>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
