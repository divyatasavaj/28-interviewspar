import { useState } from "react"
import AuthLayout from "../components/AuthLayout"
import { Link, useLocation, useNavigate } from "react-router-dom"
import { signup, setToken } from "../api/auth"
import { usePublicPolicies } from "../hooks/usePublicPolicies"

export default function Signup() {
  const navigate = useNavigate()
  const { state, search } = useLocation()
  const requestedPurpose = new URLSearchParams(search).get('workspace')
  const [purpose,setPurpose] = useState(['company','college','interviewer'].includes(requestedPurpose) ? requestedPurpose : 'learner')
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [accepted, setAccepted] = useState(false)
  const policies = usePublicPolicies()

  function isValidEmail(e) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e)
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (busy) return
    setError("")
    if (!isValidEmail(email)) {
      setError("Please enter a valid email address")
      return
    }
    if (password.length > 72) {
      setError("Password must be 72 characters or less")
      return
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters")
      return
    }
    if (!accepted || !policies.data) {
      setError("Please review the current Terms and Privacy Notice, then agree to continue.")
      return
    }
    setBusy(true)
    try {
      const data = await signup(name, email, password, {
        accepted_terms: true,
        terms_version: policies.data.terms_version,
        privacy_version: policies.data.privacy_version,
      })
      setToken(data.token)
      navigate(state?.returnTo || (purpose==='learner'?'/dashboard':'/recruitment?view=setup&kind='+purpose), { replace: true })
    } catch (err) {
      setError(err.message)
      if (err.status === 409 && /polic/i.test(err.message)) {
        setAccepted(false)
        policies.retry()
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout>
          <h1 className="text-3xl font-extrabold text-gray-900">Your first step starts here.</h1>
          <p className="text-gray-500 mt-2 mb-8">Create your account and make room for a little practice.</p>

          {error && (
            <div role="alert" className="bg-red-50 border border-red-200 text-red-600 text-sm rounded-xl px-4 py-3 mb-6">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            <div><label htmlFor="signup-purpose" className="block text-sm font-medium text-gray-700 mb-1.5">What would you like to do?</label><select id="signup-purpose" className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm" value={purpose} onChange={event=>setPurpose(event.target.value)}><option value="learner">Practice or attend interviews</option><option value="company">Hire candidates for a company</option><option value="college">Coordinate college placements</option><option value="interviewer">Conduct interviews</option></select><p className="mt-2 text-xs text-gray-500">Organization and interviewer access require a separate verification. This choice does not grant permissions.</p></div>
            <div>
              <label htmlFor="signup-name" className="block text-sm font-medium text-gray-700 mb-1.5">Full Name</label>
              <input
                id="signup-name"
                name="name"
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Your name"
                maxLength={120}
                required
                className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
              />
            </div>
            <div>
              <label htmlFor="signup-email" className="block text-sm font-medium text-gray-700 mb-1.5">Email</label>
              <input
                id="signup-email"
                name="email"
                autoComplete="username"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
                className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
              />
            </div>
            <div>
              <label htmlFor="signup-password" className="block text-sm font-medium text-gray-700 mb-1.5">Password</label>
              <input
                id="signup-password"
                name="password"
                autoComplete="new-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
                aria-describedby="signup-password-help"
                minLength={8}
                maxLength={72}
                required
                className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
              />
            </div>
            <p id="signup-password-help" className="text-xs text-gray-500">Use at least 8 characters (up to 72).</p>
            <div className="rounded-xl border border-gray-200 bg-gray-50 p-4 text-sm leading-6 text-gray-600">
              <div className="flex items-start gap-3"><input id="signup-terms" type="checkbox" checked={accepted} onChange={event => setAccepted(event.target.checked)} disabled={!policies.data || busy} className="mt-1"/>
                <label htmlFor="signup-terms">I agree to the <Link className="font-semibold text-primary underline" to="/terms" target="_blank" rel="noreferrer">Terms</Link> and have read the <Link className="font-semibold text-primary underline" to="/privacy" target="_blank" rel="noreferrer">Privacy Notice</Link>.</label></div>
              <p className="mt-2 text-xs">Camera, microphone, optional AI, and recruitment sharing have separate permissions.</p>
              {!policies.data && !policies.error && <p className="mt-2 text-xs" role="status">Loading current policies…</p>}
              {policies.error && <p className="mt-2 text-xs" role="alert">Policies could not load. <button className="underline" type="button" onClick={policies.retry}>Retry</button></p>}
            </div>
            <button
              type="submit"
              disabled={busy || !policies.data}
              className="spar-button w-full"
            >
              {busy ? "Creating account…" : "Sign Up"}
            </button>
          </form>

          <div className="flex items-center justify-between mt-8">
            <p className="text-sm text-gray-500">
              Already have an account?{" "}
              <Link to="/login" state={state} className="font-semibold text-primary hover:underline">
                Log in
              </Link>
            </p>
          </div>
    </AuthLayout>
  )
}
