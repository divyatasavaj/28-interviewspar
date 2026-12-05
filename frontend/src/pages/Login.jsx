import { useState } from "react"
import {FactorSetup} from "../components/AccountSecurity"
import {apiRequest} from "../api/auth"
import AuthLayout from "../components/AuthLayout"
import { Link, useLocation, useNavigate } from "react-router-dom"
import { login, setToken } from "../api/auth"
import {useWorkspace} from '../WorkspaceContext'
import {workspaceHome} from '../utils/workspaceNavigation'
import {registrationPath,validRegistrationIntent} from '../utils/registration'

export default function Login() {
  const navigate = useNavigate()
  const { state, search } = useLocation()
  const purpose=validRegistrationIntent(new URLSearchParams(search).get('workspace'))
  const {refresh} = useWorkspace()
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [challenge,setChallenge]=useState(null)
  const [code,setCode]=useState("")

  async function signedIn(data){
    setToken(data.token || data.access_token)
    const account=await refresh()
    navigate(state?.returnTo || workspaceHome(account),{replace:true})
  }
  async function verifyCode(event){
    event.preventDefault();if(busy)return;setBusy(true);setError("");
    try{await signedIn(await apiRequest("/auth/security/verify",{method:"POST",body:JSON.stringify({challenge_token:challenge.challenge_token,code})}));}
    catch(failure){setError(failure.message);}finally{setBusy(false);}
  }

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
    setBusy(true)
    try {
      const data = await login(email, password)
      if(data.mfa_required){setChallenge(data);setPassword("");return;}
      await signedIn(data)
    } catch (err) {
      if (err.message === "No user found with this email") {
        setError("no_user")
      } else {
        setError(err.message)
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout purpose={purpose}>
          <h1 className="text-3xl font-extrabold text-gray-900">Welcome back.</h1>
          <p className="text-gray-500 mt-2 mb-8">Sign in to continue in your workspace.</p>

          {error === "no_user" ? (
            <div role="alert" className="bg-amber-50 border border-amber-200 text-amber-700 text-sm rounded-xl px-4 py-3 mb-6">
              No user found with this email.{" "}
              <Link to={registrationPath(purpose)} state={state} className="font-semibold underline hover:text-amber-800">
                Sign up
              </Link>{" "}
              to create an account.
            </div>
          ) : error ? (
            <div role="alert" className="bg-red-50 border border-red-200 text-red-600 text-sm rounded-xl px-4 py-3 mb-6">
              {error}
            </div>
          ) : null}

          {challenge ? <section className="space-y-4"><h2 className="font-semibold">{challenge.enrollment_required?"Set up required two-step sign-in":"Verify it’s you"}</h2>
            {challenge.enrollment_required?<FactorSetup challenge={challenge.challenge_token} onComplete={signedIn}/>:<form onSubmit={verifyCode} className="space-y-4"><label className="block text-sm">Authenticator or unused recovery code<input className="mt-2 w-full rounded-xl border border-gray-300 p-3" autoComplete="one-time-code" value={code} onChange={event=>setCode(event.target.value)} required maxLength={64}/></label><button disabled={busy} className="spar-button w-full">{busy?"Checking…":"Verify & sign in"}</button></form>}
            <button type="button" className="text-action" onClick={()=>{setChallenge(null);setCode("");setError("");}}>Start sign-in again</button>
          </section>:<form onSubmit={handleSubmit} className="space-y-5">
            <div>
              <label htmlFor="login-email" className="block text-sm font-medium text-gray-700 mb-1.5">Email</label>
              <input
                id="login-email"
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
              <label htmlFor="login-password" className="block text-sm font-medium text-gray-700 mb-1.5">Password</label>
              <input
                id="login-password"
                name="password"
                autoComplete="current-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                required
                className="w-full border border-gray-200 rounded-xl px-4 py-3 text-sm text-gray-900 placeholder-gray-400 focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="spar-button w-full"
            >
              {busy ? "Signing in…" : "Log In"}
            </button>
          </form>}
          <Link className="text-action block mt-4" to="/forgot-password">Forgot your password?</Link>

          <div className="flex items-center justify-between mt-8">
            <p className="text-sm text-gray-500">
              No account?{" "}
              <Link to={registrationPath(purpose)} state={state} className="font-semibold text-primary hover:underline">
                Sign up
              </Link>
            </p>
          </div>
    </AuthLayout>
  )
}
