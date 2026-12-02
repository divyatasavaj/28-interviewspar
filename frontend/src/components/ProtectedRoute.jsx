import { Navigate, useLocation } from "react-router-dom"
import { getToken } from "../api/auth"
import { useWorkspace } from "../WorkspaceContext"

export default function ProtectedRoute({ children }) {
  const { pathname, search, hash } = useLocation()
  const { user, error, refresh } = useWorkspace()
  if (!getToken()) {
    return <Navigate to="/login" state={{ returnTo: { pathname, search, hash } }} replace />
  }
  if (!user) return <main className="workspace-page">
    <p role={error ? "alert" : "status"}>{error || "Loading your workspace…"}</p>
    {error && <button className="text-action" onClick={() => refresh().catch(() => {})}>Retry</button>}
  </main>
  return children
}
