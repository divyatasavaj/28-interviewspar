import "../styles/public-character.css"
import SageLandscape from "./SageLandscape"
import { Link } from "react-router-dom"
import Brand from "./Brand"
import PolicyLinks from "./PolicyLinks"

export default function AuthLayout({ children }) {
  return (
    <main className="auth-page">
      <section className="auth-story">
        <Brand />
        <div className="auth-story-copy">
          <p className="auth-story-eyebrow"><span aria-hidden="true">✳</span> A little practice goes a long way</p>
          <h2 aria-label="Prepare for your next interview.">Prepare for your<br/><em>next</em> interview<span className="auth-heading-dot">.</span></h2>
          <p>Practice technical and behavioral questions, solve coding exercises, and revisit your feedback.</p>
          <div className="auth-landscape-wrap"><SageLandscape/><span className="auth-art-label">Find your voice.<br/>Build your approach.</span></div>
          <div className="auth-story-steps" aria-label="Practice journey"><span><i>01</i> Prepare</span><span><i>02</i> Practice</span><span><i>03</i> Reflect</span></div>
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
