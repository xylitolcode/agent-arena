import { useEffect, useRef, useState } from 'react'
import { GameView } from '@/components/GameView'
import { getGame } from '@/games/registry'
import { getApi } from '@/lib/api'
import { createMockLive } from '@/mocks/live'
import type { MockLiveHandle } from '@/mocks/live'

const SLUG = 'grid-forage'
const MAX_TICKS = 80

type MockPlayer = { seat: number; x: number; y: number; score: number }

export function LivePage() {
  const [frame, setFrame] = useState<unknown>(null)
  const [tick, setTick] = useState(0)
  const [players, setPlayers] = useState<MockPlayer[]>([])
  const [status, setStatus] = useState<'connecting' | 'running' | 'ended'>('connecting')
  const [gameName, setGameName] = useState('')
  const handleRef = useRef<MockLiveHandle | null>(null)

  useEffect(() => {
    let alive = true
    getApi()
      .listGames()
      .then((gs) => {
        if (alive) setGameName(gs.find((g) => g.slug === SLUG)?.name ?? '')
      })
      .catch(() => {})
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    const plugin = getGame(SLUG)
    const convert = plugin?.frameFromLiveState
    setStatus('connecting')
    const startTimer = setTimeout(() => {
      setStatus('running')
      const handle = createMockLive(
        (f) => {
          setTick(f.tick)
          setPlayers(f.players as MockPlayer[])
          if (convert) setFrame(convert(f))
          if (f.tick >= MAX_TICKS) setStatus('ended')
        },
        { intervalMs: 300, maxTicks: MAX_TICKS },
      )
      handleRef.current = handle
    }, 400)
    return () => {
      clearTimeout(startTimer)
      handleRef.current?.stop()
      handleRef.current = null
    }
  }, [])

  const statusText = status === 'connecting' ? '连接中…' : status === 'running' ? '进行中' : '已结束'
  const statusColor =
    status === 'running' ? 'text-emerald-400' : status === 'ended' ? 'text-muted-foreground' : 'text-amber-400'

  return (
    <section className="mx-auto flex max-w-5xl flex-col gap-4 p-6 sm:p-8">
      <header className="flex items-center justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">观战</h1>
          <p className="text-sm text-muted-foreground">实时对局（mock 帧循环）· {gameName || SLUG}</p>
        </div>
        <span className={`text-sm ${statusColor}`}>● {statusText}</span>
      </header>
      <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
        <GameView slug={SLUG} frame={frame} />
        <div className="flex flex-col gap-3 rounded-lg border border-border bg-card/40 p-4">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">tick</span>
            <span className="font-mono">{tick}</span>
          </div>
          <div className="flex flex-col gap-2">
            {players.map((p) => (
              <div
                key={p.seat}
                className="flex items-center justify-between rounded-md border border-border/60 px-3 py-2 text-sm"
              >
                <span className="flex items-center gap-2">
                  <span
                    className="inline-block size-2 rounded-full"
                    style={{ background: p.seat === 0 ? '#60a5fa' : '#f472b6' }}
                  />
                  座位 {p.seat}
                </span>
                <span className="font-mono">得分 {p.score}</span>
              </div>
            ))}
            {players.length === 0 && <p className="text-xs text-muted-foreground">等待玩家…</p>}
          </div>
          <p className="mt-auto text-xs text-muted-foreground">
            M5 WS 就绪后替换为 /ws/live/&#123;session&#125; 订阅，帧结构一致。
          </p>
        </div>
      </div>
    </section>
  )
}
