import { useEffect, useRef } from 'react'
import { getBoard } from '@/games/boards/registry'
import type { BoardRenderer, GameViewDescriptor, ViewFrame } from '@/games/types'

/**
 * 通用渲染容器（平台公共层）：按 descriptor.board 取渲染类型，
 * 挂载渲染器并喂统一 ViewFrame。尺寸/配色来自 manifest，不含任何具体游戏逻辑。
 */
export function GameView({
  descriptor,
  frame,
  seatNames,
}: {
  descriptor: GameViewDescriptor
  frame: ViewFrame | null
  /** 座位显示名（牌桌类渲染器用），缺省渲染器自己兜底。 */
  seatNames?: Record<number, string>
}) {
  const hostRef = useRef<HTMLDivElement>(null)
  const rendererRef = useRef<BoardRenderer | null>(null)
  const frameRef = useRef<ViewFrame | null>(frame)
  frameRef.current = frame
  const namesKey = JSON.stringify(seatNames ?? {})

  useEffect(() => {
    const board = getBoard(descriptor.board)
    const host = hostRef.current
    if (!board || !host) return
    const renderer = board.createRenderer()
    rendererRef.current = renderer
    let disposed = false
    void Promise.resolve(
      renderer.mount(host, {
        size: descriptor.size,
        style: descriptor.style,
        seatNames,
        name: descriptor.name,
        teamLabels: descriptor.teamLabels,
      }),
    ).then(() => {
      if (disposed) return
      if (frameRef.current) renderer.update(frameRef.current)
    })
    return () => {
      disposed = true
      renderer.destroy()
      rendererRef.current = null
    }
    // descriptor 的 board/size/配色/名称变化需要重建渲染器；座位名变化也要重挂
  }, [
    descriptor.board,
    descriptor.size,
    descriptor.style.primary,
    descriptor.style.board,
    descriptor.name,
    (descriptor.teamLabels ?? []).join('|'),
    namesKey,
  ])

  useEffect(() => {
    if (frame) rendererRef.current?.update(frame)
  }, [frame])

  return <div ref={hostRef} className="overflow-hidden rounded-lg border border-border bg-[#0b1220]" />
}
