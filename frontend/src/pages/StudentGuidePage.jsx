import { useState } from "react"
import { Link } from "react-router-dom"
import Navbar from "../components/Navbar"

const guidePhases = [
  {
    phase: "Phase 01",
    title: "Resume & Project Presentation",
    tag: "Pre-Interview",
    summary: "How to explain your university projects with clear, truthful evidence. No ATS result is guaranteed.",
    tips: [
      {
        heading: "Quantify Impact Over Generic Task Descriptions",
        detail: "Describe what you built, your contribution, and the measurements you actually collected. Include a concurrency or latency figure only if you can explain its test setup and evidence; do not invent metrics.",
      },
      {
        heading: "Know Every Library You Imported",
        detail: "Recruiters frequently ask freshers: 'Why did you use Redux instead of Context API?' or 'Why Axios instead of fetch?'. Be prepared to defend the necessity of every third-party package on your GitHub.",
      },
      {
        heading: "Highlight Academic Capstone & Open Source",
        detail: "If you have limited corporate internship experience, elevate your final year capstone project or pull requests to open-source libraries. Detail your individual contribution clearly.",
      },
    ],
  },
  {
    phase: "Phase 02",
    title: "Mastering the STAR Behavioral Method",
    tag: "HR & Culture Round",
    summary: "Structure your answers cleanly: Situation, Task, Action, Result. Keep answers between 90 and 120 seconds.",
    tips: [
      {
        heading: "Situation & Task (20% of your time)",
        detail: "Briefly set the context. Explain the college team setup, the problem faced, and your specific role or assignment within the group.",
      },
      {
        heading: "Action (60% of your time)",
        detail: "Explain your own contribution while crediting collaborators. Describe how you diagnosed the issue, what tools you evaluated, and the steps you took.",
      },
      {
        heading: "Result (20% of your time)",
        detail: "Always conclude with a measurable outcome or key learning. Even if the project didn't win the hackathon, discuss what metric you improved or how the architecture became resilient.",
      },
    ],
  },
  {
    phase: "Phase 03",
    title: "Cracking Technical & System Rounds",
    tag: "Core Technical",
    summary: "Interviewers care more about your problem-solving process and trade-off reasoning than instant memorized code.",
    tips: [
      {
        heading: "Think Out Loud & Clarify Constraints",
        detail: "Never start coding immediately. Clarify edge cases: 'Are negative integers possible?', 'Can the array fit entirely in memory?', 'Is this read-heavy or write-heavy?'. This proves engineering maturity.",
      },
      {
        heading: "Start With Brute Force, Then Optimize",
        detail: "State the naive O(N²) approach first to establish a baseline. Then discuss where the bottleneck is (redundant scans, lack of indexing) and propose an optimized O(N log N) or O(N) strategy.",
      },
      {
        heading: "Articulate Trade-Offs Transparently",
        detail: "Engineering is all about trade-offs. Explicitly mention: 'Using an in-memory hash set gives us O(1) lookups, but incurs an extra O(N) auxiliary space overhead.'",
      },
    ],
  },
  {
    phase: "Phase 04",
    title: "Day-of-Interview Protocol",
    tag: "Execution & Presence",
    summary: "Tactical guidelines for managing nerves, vocal pacing, and video presence.",
    tips: [
      {
        heading: "Regulate Speaking Pacing",
        detail: "Nervous candidates tend to speak too fast. Aim for a measured 130-150 words per minute. Pausing for 2-3 seconds to collect your thoughts before answering is considered a sign of composure, not hesitation.",
      },
      {
        heading: "Ask Thoughtful Reverse Questions",
        detail: "When the interviewer asks 'Do you have questions for us?', avoid trivial questions. Ask: 'What does a typical day look like for a new-grad software engineer in your squad during their first 90 days?'.",
      },
      {
        heading: "Maintain Camera Gaze & Lighting",
        detail: "Look directly into the camera lens when answering to simulate natural eye contact. Ensure your face is illuminated from the front rather than backlit by a window.",
      },
    ],
  },
]

const faqs = [
  {
    q: "How do I start a coding, technical, or HR interview?",
    a: "Select Start practicing, then choose your track. Coding opens the JavaScript or Python editor. Technical asks you to explain your approach aloud, with an optional coding round. HR and behavioral practice focuses on your experience, teamwork, and decisions. Choose a role, level, and 10, 15, or 30-minute target before opening the device check.",
  },
  {
    q: "How do I send an answer or code solution?",
    a: "For spoken questions, use Chrome or Edge and allow microphone access. Speak, select Review transcript, then Send spoken answer. For coding, read the prompt and samples, write your solution, select Run samples, then Submit solution. You can skip a question when you want to move on.",
  },
  {
    q: "How do I finish an interview early?",
    a: "Select End interview at the top of the interview. Choose Save answer & finish to include your current draft, or Finish & view feedback when you have already submitted your answers. Submitted answers stay in your report. You can also return to the dashboard to resume an unfinished session later.",
  },
  {
    q: "What happens when my selected time is up?",
    a: "The selected duration gives you a smaller or fuller question set and a visible time guide while practicing. When time is up, you can review your submitted answers or continue practicing. Your current answer is never submitted automatically.",
  },
  {
    q: "How many mock interviews should I take before campus placement week?",
    a: "We recommend at least 4 to 6 sessions: 2 HR/STAR rounds to iron out pacing and vocal clarity, and 3 to 4 technical rounds to practice explaining curated questions in your own words.",
  },
  {
    q: "Can I practice if I don't have a completed resume yet?",
    a: "Yes. Choose a practice track and begin with the available questions. A resume is optional and can be added later to practice discussing your own projects and skills.",
  },
  {
    q: "What if the AI asks a question I don't know the answer to?",
    a: "Do not guess or fabricate information. Be honest: 'I haven't worked with that specific message broker in production, but conceptually I understand pub/sub architecture and would approach it by...'. Explain what you know and what you would need to verify; automated feedback is not a guarantee of correctness.",
  },
  {
    q: "Can I share my scorecards with my university placement cell?",
    a: "You can use 'Print / Save PDF' on a report and choose Save as PDF in your browser. Review the personal information before sharing, and include the report’s limitations.",
  },
]

export default function StudentGuidePage() {
  const [openFaq, setOpenFaq] = useState(null)

  return (
    <div className="min-h-screen font-sans">
      <Navbar />

      <main className="public-page pt-32 pb-24 px-4 sm:px-6 md:px-8 max-w-5xl mx-auto">
        {/* Header */}
        <div className="text-center mb-16">
          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold tracking-[0.18em] text-primary uppercase bg-[var(--wash)] border border-[var(--line)] px-3.5 py-1.5 rounded-full mb-4">
            University Placement Playbook
          </span>
          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold text-gray-900 tracking-tight leading-[1.1]">
            Your interview <span className="text-primary">preparation guide.</span>
          </h1>
          <p className="mt-5 text-base sm:text-lg text-gray-600 max-w-2xl mx-auto leading-relaxed">
            A comprehensive roadmap engineered for university students and fresh graduates preparing for campus recruitments and off-campus tech drives.
          </p>
        </div>

        {/* Phase Breakdown */}
        <div className="space-y-12 mb-20">
          {guidePhases.map((phase) => (
            <div
              key={phase.phase}
              className="bg-white rounded-3xl p-6 sm:p-10 border border-gray-100 shadow-sm hover:shadow-lg transition-shadow"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4 pb-4 border-b border-gray-100">
                <div className="flex items-center gap-3">
                  <span className="text-xs font-black tracking-widest text-primary uppercase bg-[var(--wash)] px-3 py-1 rounded-full">
                    {phase.phase}
                  </span>
                  <h2 className="text-2xl font-bold text-gray-900">{phase.title}</h2>
                </div>
                <span className="text-[10px] font-bold uppercase tracking-wider text-gray-400 bg-gray-50 border border-gray-200/60 px-2.5 py-1 rounded-full">
                  {phase.tag}
                </span>
              </div>

              <p className="text-sm text-gray-600 mb-6 italic">{phase.summary}</p>

              <div className="space-y-4">
                {phase.tips.map((tip, i) => (
                  <div key={i} className="bg-slate-50/70 rounded-2xl p-5 border border-gray-100">
                    <h3 className="text-sm font-bold text-gray-900 mb-1.5 flex items-center gap-2">
                      <span className="w-1.5 h-1.5 rounded-full bg-primary" />
                      <span>{tip.heading}</span>
                    </h3>
                    <p className="text-xs sm:text-sm text-gray-600 leading-relaxed pl-3.5">
                      {tip.detail}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>

        {/* FAQ Section */}
        <section className="bg-white rounded-3xl p-6 sm:p-10 border border-gray-100 shadow-sm mb-16">
          <div className="text-center max-w-xl mx-auto mb-8">
            <span className="text-[10px] font-bold uppercase tracking-wider text-primary bg-[var(--wash)] px-3 py-1 rounded-full">
              Frequently Asked Questions
            </span>
            <h3 className="text-2xl font-bold text-gray-900 mt-3">Campus Placement Queries</h3>
          </div>

          <div className="divide-y divide-gray-100">
            {faqs.map((faq, i) => {
              const isOpen = openFaq === i
              return (
                <div key={i} className="py-4">
                  <button
                    onClick={() => setOpenFaq(isOpen ? null : i)}
                    className="w-full text-left flex items-center justify-between gap-4 font-semibold text-sm sm:text-base text-gray-900 hover:text-primary transition-colors cursor-pointer"
                  >
                    <span>{faq.q}</span>
                    <svg
                      className={`w-4 h-4 text-gray-400 transform transition-transform duration-200 flex-shrink-0 ${
                        isOpen ? "rotate-180 text-primary" : ""
                      }`}
                      fill="none"
                      stroke="currentColor"
                      strokeWidth={2}
                      viewBox="0 0 24 24"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                    </svg>
                  </button>
                  {isOpen && (
                    <p className="mt-3 text-xs sm:text-sm text-gray-600 leading-relaxed pr-8 animate-fade-in">
                      {faq.a}
                    </p>
                  )}
                </div>
              )
            })}
          </div>
        </section>

        {/* Ready to practice CTA */}
        <div className="text-center bg-[var(--feature-panel)] text-[var(--ink)] rounded-3xl p-8 sm:p-12 border border-[var(--line)]">
          <h2 className="text-2xl sm:text-3xl font-extrabold mb-3">
            Put Theory Into Practice
          </h2>
          <p className="text-[var(--muted)] text-sm max-w-lg mx-auto mb-6 leading-relaxed">
            Reading guides builds knowledge, but simulation builds confidence. Take an AI mock round right now.
          </p>
          <Link
            to="/interview/start"
            className="inline-flex items-center gap-2 bg-white text-gray-950 hover:bg-gray-100 font-bold text-sm px-8 py-3.5 rounded-full shadow-lg transition-all hover:scale-105"
          >
            <span>Start Simulation Now</span>
            <svg className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth={2} viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" d="M14 5l7 7m0 0l-7 7m7-7H3" />
            </svg>
          </Link>
        </div>
      </main>
    </div>
  )
}
