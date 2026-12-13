import { useEffect, useRef } from 'react'
import { getGame } from '@/games/registry'
import type { GameRenderer } from '@/games/types'

/**
 * 通用渲染容器（平台公共层）：按 slug 取插件，挂载其渲染器，
 * 帧更新时把 frame 喂给渲染器。不包含任何具体游戏的渲染逻辑。
 */
export function GameView({ slug, frame }: { slug: string; frame: unknown }) {
  const hostRef = useRef<HTMLDivElement>(null)
  const rendererRef = useRef<GameRenderer | null>(null)
  const frameRef = useRef<unknown>(frame)
  frameRef.current = frame

  useEffect(() => {
    const plugin = getGame(slug)
    const host = hostRef.current
    if (!plugin || !host) return
    const renderer = plugin.createRenderer()
    rendererRef.current = renderer
    let disposed = false
    void Promise.resolve(renderer.mount(host, plugin.meta)).then(() => {
      if (disposed) return
      const rf = frameRef.current
      if (rf !== undefined && rf !== null) renderer.update(rf)
    })
    return () => {
      disposed = true
      renderer.destroy()
      rendererRef.current = null
    }
  }, [slug])

  useEffect(() => {
    if (frame !== undefined && frame !== null) {
      rendererRef.current?.update(frame)
    }
  }, [frame])

  return (
    <div
      ref={hostRef}
      className="overflow-hidden rounded-lg border border-border bg-[#0b1220]"
    />
  )
}
