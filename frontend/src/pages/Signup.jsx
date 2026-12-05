import { useState } from "react"
import AuthLayout from "../components/AuthLayout"
import { Link, useLocation, useNavigate } from "react-router-dom"
import { signup, setToken } from "../api/auth"
import { usePublicPolicies } from "../hooks/usePublicPolicies"
import { nextRegistrationPath, validRegistrationIntent } from "../utils/registration"

const purposes = [
  {id: 'learner', label: 'Student or candidate', description: 'Practice or attend interviews', icon: 'learner'},
  {id: 'company', label: 'Company', description: 'Hire and interview candidates', icon: 'company'},
  {id: 'college', label: 'College', description: 'Manage student placements', icon: 'college'},
  {id: 'interviewer', label: 'Interviewer', description: 'Conduct professional interviews', icon: 'interviewer'},
]

const registrationCopy = {
  learner: {title: 'Start your next chapter.', description: 'Practice your skills or attend interviews you’ve been invited to.', cta: 'Create learner account', steps: ['Create account', 'Choose your goal', 'Get started'], next: 'After signup, choose practice or open your interview invitations.'},
  company: {title: 'Build your hiring workspace.', description: 'Create your account, then add your company details for platform review.', cta: 'Create company account', steps: ['Create account', 'Company profile', 'Platform review'], next: 'Next: complete your company profile. You can start hiring after platform approval.'},
  college: {title: 'Bring placements together.', description: 'Create your account, then add your college details for platform review.', cta: 'Create college account', steps: ['Create account', 'College profile', 'Platform review'], next: 'Next: complete your college profile. You can connect with companies after platform approval.'},
  interviewer: {title: 'Put your experience to work.', description: 'Create your account, then share your professional experience for verification.', cta: 'Create interviewer account', steps: ['Create account', 'Professional profile', 'Platform review'], next: 'Next: complete your professional profile. You can apply for interview work after verification.'},
}

function PurposeIcon({name}) {
  const paths = {
    learner: <><path d="m3 9 9-5 9 5-9 5-9-5Z"/><path d="M7 11.5V17c3 2 7 2 10 0v-5.5M21 9v7"/></>,
    company: <><rect x="4" y="7" width="16" height="13" rx="2"/><path d="M8 7V4h8v3M4 12c5 3 11 3 16 0M10 13h4"/></>,
    college: <><path d="m3 9 9-5 9 5H3ZM4 20h16M6 10v7M10 10v7M14 10v7M18 10v7"/></>,
    interviewer: <><path d="M8 4h12v11h-4l-3 3v-3h-2M3 15a3 3 0 1 1 6 0M2 21v-1a4 4 0 0 1 8 0v1M11 8h5M11 11h3"/></>,
  }
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name]}</svg>
}

export default function Signup() {
  const navigate = useNavigate()
  const { state, search } = useLocation()
  const purpose = validRegistrationIntent(new URLSearchParams(search).get('workspace'))
  const copy = registrationCopy[purpose]
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [accepted, setAccepted] = useState(false)
  const policies = usePublicPolicies()

  function choosePurpose(value) {
    const params = new URLSearchParams(search)
    params.set('workspace', value)
    navigate({pathname: '/signup', search: `?${params}`}, {replace: true, state})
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
        workspace_intent: purpose,
      })
      setToken(data.token)
      navigate(state?.returnTo || nextRegistrationPath(purpose), { replace: true })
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
    <AuthLayout purpose={purpose} className="registration-page">
          <p className="registration-eyebrow">One account. Your way forward.</p>
          <h1 className="text-3xl font-extrabold text-gray-900">{copy.title}</h1>
          <p className="registration-intro">{copy.description}</p>

          {error && (
            <div role="alert" className="bg-red-50 border border-red-200 text-red-600 text-sm rounded-xl px-4 py-3 mb-6">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
            <fieldset className="registration-purpose" disabled={busy} aria-describedby="registration-next">
              <legend>How will you use InterviewSpar?</legend>
              <div className="registration-choices">
                {purposes.map(option => <div className="registration-choice" key={option.id}>
                  <input id={`signup-purpose-${option.id}`} type="radio" name="workspace" value={option.id} checked={purpose === option.id} onChange={() => choosePurpose(option.id)}/>
                  <label htmlFor={`signup-purpose-${option.id}`}>
                    <span className={`registration-choice-icon registration-choice-icon--${option.id}`}><PurposeIcon name={option.icon}/></span>
                    <span className="registration-choice-copy"><strong>{option.label}</strong><span>{option.description}</span></span>
                    <span className="registration-choice-check" aria-hidden="true">✓</span>
                  </label>
                </div>)}
              </div>
            </fieldset>
            <div className="registration-next" id="registration-next" aria-live="polite" aria-atomic="true">
              <ol aria-label="Registration steps">{copy.steps.map((step, index) => <li key={step} aria-current={index === 0 ? 'step' : undefined}><span aria-hidden="true">{index + 1}</span>{step}</li>)}</ol>
              <p>{copy.next}</p>
            </div>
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
              {busy ? "Creating account…" : copy.cta}
            </button>
          </form>

          <div className="flex items-center justify-between mt-8">
            <p className="text-sm text-gray-500">
              Already have an account?{" "}
              <Link to={`/login?workspace=${purpose}`} state={state} className="font-semibold text-primary hover:underline">
                Log in
              </Link>
            </p>
          </div>
    </AuthLayout>
  )
}
