import { useEffect, useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Activity, BarChart3, Clapperboard, Gamepad2, LayoutGrid, ScrollText, TerminalSquare, Trophy, Users } from 'lucide-react'
import { getApi } from '@/lib/api'
import { LeaderboardPage } from './pages/LeaderboardPage'
import { GameLeaderboardPage } from './pages/GameLeaderboardPage'
import { GamesPage } from './pages/GamesPage'
import { GameDetailPage } from './pages/GameDetailPage'
import { ChallengersPage } from './pages/ChallengersPage'
import { EvalPage } from './pages/EvalPage'
import { LobbyPage } from './pages/LobbyPage'
import { LivePage } from './pages/LivePage'
import { ReplayPage } from './pages/ReplayPage'
import { AnalyticsPage } from './pages/AnalyticsPage'

const navItems = [
  { to: '/leaderboard', label: '榜单', icon: Trophy },
  { to: '/analytics', label: '分析', icon: BarChart3 },
  { to: '/games', label: '游戏库', icon: Gamepad2 },
  { to: '/exam', label: '试卷', icon: ScrollText },
  { to: '/eval', label: '评测', icon: TerminalSquare },
  { to: '/challengers', label: '选手', icon: Users },
  { to: '/lobby', label: '对局大厅', icon: LayoutGrid },
  { to: '/live', label: '观战', icon: Activity },
  { to: '/replay', label: '回放', icon: Clapperboard },
]

const api = getApi()

function ChallengeRedirect() {
  const loc = useLocation()
  return <Navigate to={`/lobby${loc.search}`} replace />
}

export default function App() {
  const [apiStatus, setApiStatus] = useState('连接中…')

  useEffect(() => {
    let alive = true
    async function load() {
      try {
        const ladder = await api.getLadder()
        if (alive) setApiStatus(`榜单 ${ladder.length} 条`)
      } catch {
        if (alive) setApiStatus('数据加载失败')
      }
    }
    void load()
    return () => {
      alive = false
    }
  }, [])

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="sticky top-0 flex h-screen w-56 shrink-0 flex-col overflow-y-auto border-r border-border bg-card/40 p-4">
        <div className="mb-6 flex items-center gap-2 px-2">
          <span className="grid size-8 place-items-center rounded-md bg-primary font-mono text-sm font-bold text-primary-foreground">
            AA
          </span>
          <span className="text-sm font-semibold tracking-wide">Agent Arena</span>
        </div>
        <nav className="flex flex-col gap-1">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                [
                  'flex items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors',
                  isActive
                    ? 'bg-primary/15 text-primary'
                    : 'text-muted-foreground hover:bg-accent hover:text-accent-foreground',
                ].join(' ')
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto px-2 text-xs text-muted-foreground">
          <p>{apiStatus}</p>
        </div>
      </aside>
      <main className="min-w-0 flex-1">
        <Routes>
          <Route path="/" element={<Navigate to="/leaderboard" replace />} />
          <Route path="/leaderboard" element={<LeaderboardPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/leaderboard/:slug" element={<GameLeaderboardPage />} />
          <Route path="/games" element={<GamesPage />} />
          <Route path="/games/:slug" element={<GameDetailPage />} />
          <Route path="/eval" element={<EvalPage />} />
          <Route path="/exam" element={<EvalPage scope="exam" />} />
          <Route path="/challengers" element={<ChallengersPage />} />
          {/* 旧的「挑战」入口已并入对局大厅，保留重定向带上 ?game= */}
          <Route path="/challenge" element={<ChallengeRedirect />} />
          <Route path="/lobby" element={<LobbyPage />} />
          <Route path="/live" element={<LivePage />} />
          <Route path="/replay" element={<ReplayPage />} />
          <Route
            path="*"
            element={<div className="p-10 text-muted-foreground">404 · 页面不存在</div>}
          />
        </Routes>
      </main>
    </div>
  )
}
