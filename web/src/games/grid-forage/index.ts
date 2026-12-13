import type { GamePlugin } from '../types'
import { frameFromLiveState, frameFromReplayTurn } from './frames'
import { GridForageRenderer } from './renderer'
import type { GridFrame } from './types'

export const gridForagePlugin: GamePlugin<GridFrame> = {
  meta: { slug: 'grid-forage', name: '网格抢食', viewerType: 'realtime-grid', gridSize: 8 },
  createRenderer: () => new GridForageRenderer(),
  frameFromReplayTurn,
  frameFromLiveState,
}

export type { GridFrame } from './types'
