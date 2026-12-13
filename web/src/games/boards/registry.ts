import type { BoardType } from '../types'

const boards = new Map<string, BoardType>()

export function registerBoard(board: BoardType): void {
  boards.set(board.board, board)
}

export function getBoard(name: string): BoardType | undefined {
  return boards.get(name)
}

export function listBoards(): BoardType[] {
  return [...boards.values()]
}
