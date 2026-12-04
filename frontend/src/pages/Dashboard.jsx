import SageLandscape from "../components/SageLandscape"
import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { getMe, listSessions, getLatestResumeAnalysis, getLatestMatch, getInterviewFeedback } from "../api/auth"
import DashboardNavbar from "../components/DashboardNavbar"
import UiIcon from "../components/UiIcon"
import LearnerInterviews from "../components/LearnerInterviews"

import LoadingCards from "../components/LoadingCards"
import { recommendedAnswer, questionPracticeLink } from "../utils/practice"

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" })

const practiceOptions = [
  { tone: "coral", title: "Practice coding", detail: "Write code and check test cases in a short or full session.", icon: "code", to: "/interview/start?track=coding" },
  { tone: "blue", title: "Technical practice", detail: "Explain your approach or add a coding round.", icon: "mic", to: "/interview/start" },
  { tone: "lilac", title: "HR practice", detail: "Rehearse behavioral interview questions.", icon: "chat", to: "/interview/start?persona=hr" },
]

function interviewName(session) {
  const label = session.target_role || session.domain
  if (session.coding_only) return `${label} coding practice`
  return session.interview_type === "hr" ? `${session.target_role ? session.target_role + " · " : ""}HR + behavioral` : label
}

export default function Dashboard() {
  const navigate = useNavigate()
  const [revision, setRevision] = useState(0)
  const [latestFeedback, setLatestFeedback] = useState(null)
  const [feedbackError, setFeedbackError] = useState("")
  const [user, setUser] = useState(null)
  const [sessions, setSessions] = useState([])
  const [resume, setResume] = useState(null)
  const [match, setMatch] = useState(null)
  const [loading, setLoading] = useState(true)
  const [accountError, setAccountError] = useState("")
  const [historyError, setHistoryError] = useState("")
  const [resumeError, setResumeError] = useState("")

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setAccountError("")
    setHistoryError("")
    setResumeError("")
    setFeedbackError("")
    setLatestFeedback(null)
    getMe().then(async account => {
      if (controller.signal.aborted) return
      setUser(account)
      await Promise.allSettled([
        listSessions().then(data => {
          if (!controller.signal.aborted) {
            setSessions(data)
            const latest = data.find(session => session.status === "completed")
            if (latest) return getInterviewFeedback(latest.id).then(report => {
              if (!controller.signal.aborted) setLatestFeedback(report)
            }).catch(error => {
              if (!controller.signal.aborted) setFeedbackError(error.message)
            })
          }
        }).catch(error => {
          if (!controller.signal.aborted) setHistoryError(error.message)
        }),
        getLatestResumeAnalysis().then(data => {
          if (!controller.signal.aborted) setResume(data)
        }).catch(error => {
          if (!controller.signal.aborted && error.status !== 404) setResumeError(error.message)
        }),
        getLatestMatch().then(data => {
          if (!controller.signal.aborted) setMatch(data)
        }).catch(error => {
          if (!controller.signal.aborted) setResumeError(error.message)
        }),
      ])
      if (!controller.signal.aborted) setLoading(false)
    }).catch(error => {
      if (controller.signal.aborted) return
      if (error.status === 401) navigate("/login", { replace: true })
      else setAccountError(error.message)
    })
    return () => controller.abort()
  }, [navigate, revision])

  if (!user) return <main className="workspace-page">
    {accountError ? <p role="alert">{accountError} <button className="text-action" onClick={() => setRevision(value => value + 1)}>Retry</button></p>
      : <LoadingCards label="Loading your workspace"/>}
  </main>

  const active = sessions.find(session => session.status === "active")
  const completed = sessions.filter(session => session.status === "completed")
  const latestReport = completed[0]
  const hasResume = Boolean(resume || user.resume_status === "present")
  const nextAnswer = recommendedAnswer(latestFeedback)
  const coverage = match?.assessment_mode === "job_description" && Number.isFinite(match.score)

  return (
    <div className="min-h-screen">
      <DashboardNavbar name={user.name} />
      <main className="workspace-page dashboard-page page-enter">
        <header className="dashboard-heading">
          <div><p className="section-kicker">Your practice space</p><h1>Welcome, <em>{user.name.split(" ")[0]}</em></h1><p className="dashboard-subtitle">Find your next challenge. Make it your own.</p></div>
        </header>

        {loading ? <LoadingCards label="Loading practice progress"/> : !historyError && <section className="progress-overview" aria-label="Practice progress">
          <div className="practice-metric" data-tone="blue"><UiIcon name="check" className="metric-glyph"/><strong>{completed.length}</strong><span>Completed sessions</span></div>
          <div className="practice-metric" data-tone="coral"><UiIcon name="chat" className="metric-glyph"/><strong>{completed.reduce((sum, session) => sum + (session.answered_count || 0), 0)}</strong><span>Answers practiced</span></div>
          <div className="practice-plan-metric" data-tone="lilac"><UiIcon name="file" className="metric-glyph"/><h2>Keep the momentum.</h2><Link className="text-action" to="/preparation">Open preparation plan →</Link><span>Schedule practice and revisit saved questions</span></div>
          <p>Based on your latest {sessions.length} saved sessions.</p>
        </section>}

        <div className="dashboard-overview">
          <section id="practice" className="dashboard-welcome" aria-labelledby="next-practice-title">
            <SageLandscape/>
            <div className="practice-card-top"><span className="tile-icon"><UiIcon name={active ? "mic" : "arrow"} /></span><span className="practice-card-label">Your next session</span></div>
            <h2 id="next-practice-title">{active ? "Pick up where you left off" : "Start a practice round"}</h2>
            <p>{active ? `${interviewName(active)} · Question ${active.progress.current} of ${active.progress.total}`
              : "Choose a track and set up your next interview."}</p>
            <div className="dashboard-hero-actions">
              <Link className="spar-button" to={active ? `/interview/${active.id}` : "/interview/start"}>
                {active ? "Resume interview" : "Start practice"} <UiIcon name="arrow" />
              </Link>
              {latestReport && <Link className="text-action" to={`/interview/${latestReport.id}/report`}>View latest report</Link>}
            </div>
          </section>

          <section id="resume-tools" className="dashboard-resume-tools" aria-labelledby="dashboard-resume-title">
            <span className="tile-icon"><UiIcon name="file" /></span>
            <h2 id="dashboard-resume-title">Resume Intelligence</h2>
            {resumeError && <p className="text-red-700" role="alert">{resumeError} <button onClick={() => setRevision(value => value + 1)}>Retry</button></p>}
            <p>{hasResume ? "Compare your skills and projects with a role or job description."
              : "Upload a PDF or DOCX to review your skills and projects."}</p>
            {hasResume && match && <p className="dashboard-match">
              {coverage ? `Latest job description coverage · ${match.score}%`
                : match.target_role_title ? `Latest role review · ${match.target_role_title}`
                  : "Latest job description review available"}
            </p>}
            <div className="dashboard-resume-actions">
              <Link className="text-action" to={hasResume ? "/resume-intelligence" : "/account?tab=resume"}>
                {hasResume ? "Open Resume Intelligence" : "Upload resume"} <UiIcon name="arrow" />
              </Link>
              {hasResume && <Link className="text-action" to="/account?tab=resume">Manage resume</Link>}
            </div>
          </section>
        </div>

        {latestFeedback && nextAnswer && <section className="next-practice preparation-card" aria-labelledby="recommended-title">
          <h2 id="recommended-title">Recommended next practice</h2>
          <p>{nextAnswer.evaluation.feedback}</p>
          <div className="section-actions">
            <Link className="text-action" to={questionPracticeLink(latestFeedback,nextAnswer)}>Practice {nextAnswer.skill_topic?.replaceAll('-', ' ') || latestFeedback.domain}</Link>
            <Link className="text-action" to={`/interview/${latestFeedback.session_id}/report`}>Review the feedback</Link>
          </div>
          <small>Based on your latest report’s {nextAnswer.hands_on ? 'coding feedback' : Number.isFinite(nextAnswer.evaluation.correctness_score) ? 'technical evaluation' : 'answer structure feedback'}.</small>
        </section>}
        {feedbackError && <p role="alert">Couldn’t load the practice recommendation. <button className="text-action" onClick={() => setRevision(value => value + 1)}>Retry</button></p>}

        {!sessions.length && !loading && <section className="demo-entry">
          <div><h2>See how one interview answer works</h2><p>The guided demo walks you from a question to feedback in about two minutes.</p></div>
          <Link className="spar-button secondary" to="/demo">Try the guided demo</Link>
        </section>}
        <section id="practice-options" className="dashboard-tracks" aria-labelledby="practice-options-title">
          <h2 id="practice-options-title">Practice tracks</h2>
          <div className="practice-options">
            {practiceOptions.map(option => (
              <Link to={option.to} key={option.to} data-tone={option.tone}>
                <span className="tile-icon"><UiIcon name={option.icon} /></span>
                <div><strong>{option.title}</strong><p>{option.detail}</p></div>
                <UiIcon name="arrow" className="track-arrow" />
              </Link>
            ))}
          </div>
        </section>

        <LearnerInterviews revision={revision}/>

        <section id="recent-interviews" className="dashboard-history" aria-labelledby="recent-interviews-title">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="recent-interviews-title">Recent interviews</h2>
            <Link className="text-action" to="/account?tab=reports">All interviews <UiIcon name="arrow" /></Link>
          </div>
          {historyError && <p className="mt-4 text-sm text-red-700" role="alert">{historyError} <button onClick={() => setRevision(value => value + 1)}>Retry</button></p>}
          {loading && !historyError && <p className="mt-4 text-sm text-gray-600" role="status">Loading interviews…</p>}
          {!loading && !historyError && sessions.length === 0 && <p className="history-empty"><UiIcon name="chart" /> Your interviews and reports will appear here.</p>}
          <ul className="mt-2 divide-y divide-gray-100">
            {sessions.slice(0, 5).map(session => {
              const inProgress = session.status === "active"
              const date = new Date(session.created_at)
              return <li key={session.id} className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div>
                  <h3 className="text-sm font-semibold">{interviewName(session)}</h3>
                  <p className="mt-1 text-xs text-gray-600">
                    {Number.isFinite(date.getTime()) && `${dateFormat.format(date)} · `}
                    {inProgress ? `Question ${session.progress.current} of ${session.progress.total}` : "Completed"}
                    {!inProgress && (session.coding_only
                      ? Number.isFinite(session.coding_score) ? ` · Coding tests ${session.coding_score}/100` : ' · Coding tests ungraded'
                      : Number.isFinite(session.overall_score) && ` · Text structure ${session.overall_score}/100`)}
                  </p>
                </div>
                <Link className="spar-button secondary" to={`/interview/${session.id}${inProgress ? "" : "/report"}`}>
                  {inProgress ? "Resume interview" : "View report"}
                </Link>
              </li>
            })}
          </ul>
        </section>

      </main>
    </div>
  )
}
