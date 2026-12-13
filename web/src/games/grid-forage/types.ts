export interface GridFrame {
  tick: number
  players: { seat: number; pos: [number, number]; score?: number }[]
  food: [number, number][]
}
