import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../contexts/AuthContext'

export default function DashboardLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  return <div className="workspace">
    <header>
      <NavLink to="/" className="nav-brand">DeepGuard</NavLink>
      <nav>
        <NavLink to="/dashboard" end>Dashboard</NavLink>
        <NavLink to="/dashboard/analyze">Analyze</NavLink>
        <NavLink to="/dashboard/history">History</NavLink>
        <NavLink to="/dashboard/api-keys">API keys</NavLink>
        <NavLink to="/docs">Docs</NavLink>
      </nav>
      <button title={user?.name} onClick={() => { logout(); navigate('/') }}>Sign out</button>
    </header>
    <main><Outlet /></main>
  </div>
}
