import "../styles/public-character.css"
import "../styles/registration.css"
import SageLandscape from "./SageLandscape"
import { Link } from "react-router-dom"
import Brand from "./Brand"
import PolicyLinks from "./PolicyLinks"
import { validRegistrationIntent } from "../utils/registration"

const stories = {
  learner: {
    eyebrow: 'A little practice goes a long way',
    lead: 'Prepare for your',
    emphasis: 'next',
    ending: ' interview',
    description: 'Practice technical and behavioral questions, solve coding exercises, and revisit your feedback.',
    art: ['Find your voice.', 'Build your approach.'],
    steps: ['Prepare', 'Practice', 'Reflect'],
  },
  company: {
    eyebrow: 'Good hiring starts with a clear brief',
    lead: 'A clearer path to',
    emphasis: 'your next',
    ending: ' hire',
    description: 'Share your role and evaluation criteria, receive applications from verified interviewers, and review candidate feedback in one place.',
    art: ['Set the brief.', 'Find your people.'],
    steps: ['Share your role', 'Book interviews', 'Review feedback'],
  },
  college: {
    eyebrow: 'Give every student a clear next step',
    lead: 'Bring your next',
    emphasis: 'placement',
    ending: ' closer',
    description: 'Connect with companies, coordinate student interviews, and keep track of each student’s progress with their sharing choices respected.',
    art: ['Open opportunities.', 'Move forward together.'],
    steps: ['Connect', 'Coordinate', 'Track progress'],
  },
  interviewer: {
    eyebrow: 'Your experience can open doors',
    lead: 'Help great talent',
    emphasis: 'show up',
    ending: '',
    description: 'Get your professional profile verified, apply for company interview work, and give candidates clear, useful feedback against an agreed brief.',
    art: ['Ask thoughtfully.', 'Make feedback count.'],
    steps: ['Get verified', 'Apply for work', 'Give feedback'],
  },
}

export default function AuthLayout({ children, purpose, className = '' }) {
  const intent = validRegistrationIntent(purpose)
  const story = stories[intent]
  return (
    <main className={`auth-page ${className}`} data-purpose={intent}>
      <section className="auth-story">
        <Brand />
        <div className="auth-story-copy">
          <p className="auth-story-eyebrow"><span aria-hidden="true">✳</span> {story.eyebrow}</p>
          <h2>{story.lead}<br/><em>{story.emphasis}</em>{story.ending}<span className="auth-heading-dot">.</span></h2>
          <p>{story.description}</p>
          <div className="auth-landscape-wrap"><SageLandscape/><span className="auth-art-label">{story.art[0]}<br/>{story.art[1]}</span></div>
          <div className="auth-story-steps" aria-label="Your journey">{story.steps.map((step, index) => <span key={step}><i>{String(index + 1).padStart(2, '0')}</i>{step}</span>)}</div>
        </div>
      </section>
      <section className="auth-form-area">
        <div className="auth-form-wrap">
          <div className="flex items-center justify-between gap-4 mb-10">
            <span className="md:hidden"><Brand /></span>
            <Link className="text-sm text-gray-600 hover:underline md:ml-auto" to="/">← Back to home</Link>
          </div>
          {children}
          <div className="mt-8 border-t border-gray-200 pt-5"><PolicyLinks /></div>
        </div>
      </section>
    </main>
  )
}
