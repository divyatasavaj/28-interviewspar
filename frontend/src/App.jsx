import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom"
import { lazy } from "react"
import ProtectedRoute from "./components/ProtectedRoute"
import RouteScreen from "./components/RouteScreen"
const DemoWorkspace = import.meta.env.VITE_DEMO_MODE === 'true'
  ? lazy(() => import("./components/DemoWorkspace")) : null
const GuidedDemo = lazy(() => import("./pages/GuidedDemo"))
const Home = lazy(() => import("./pages/Home"))
const FeaturesPage = lazy(() => import("./pages/FeaturesPage"))
const PracticeTracksPage = lazy(() => import("./pages/PracticeTracksPage"))
const StudentGuidePage = lazy(() => import("./pages/StudentGuidePage"))
const SubscriptionPage = lazy(() => import("./pages/SubscriptionPage"))
const ResourcesPage = lazy(() => import("./pages/ResourcesPage"))
const ContactPage = lazy(() => import("./pages/ContactPage"))
const TermsPage = lazy(() => import("./pages/TermsPage"))
const PrivacyPage = lazy(() => import("./pages/PrivacyPage"))
const PrivacyRequestsPage = lazy(() => import("./pages/PrivacyRequestsPage"))
const AccountEmail = lazy(() => import("./pages/AccountEmail"))
const Login = lazy(() => import("./pages/Login"))
const Signup = lazy(() => import("./pages/Signup"))
const Dashboard = lazy(() => import("./pages/Dashboard"))
const Recruitment = lazy(() => import("./pages/Recruitment"))
const Preparation = lazy(() => import("./pages/Preparation"))
const ResumeIntelligence = lazy(() => import("./pages/ResumeIntelligence"))
const AccountManagement = lazy(() => import("./pages/AccountManagement"))
const InterviewType = lazy(() => import("./pages/InterviewType"))
const InterviewComplete = lazy(() => import("./pages/InterviewComplete"))
const StartInterviewPage = lazy(() => import("./pages/StartInterviewPage"))
const InterviewPage = lazy(() => import("./pages/InterviewPage"))
const InterviewReportPage = lazy(() => import("./pages/InterviewReportPage"))

export default function App() {
  return (
    <BrowserRouter>
      <RouteScreen>
      {DemoWorkspace && <DemoWorkspace />}
      <Routes>
        <Route path="/preparation" element={<ProtectedRoute><Preparation /></ProtectedRoute>} />
        <Route path="/recruitment" element={<ProtectedRoute><Recruitment /></ProtectedRoute>} />
        <Route path="/" element={<Home />} />
        <Route path="/demo" element={<GuidedDemo />} />
        <Route path="/features" element={<FeaturesPage />} />
        <Route path="/practice-tracks" element={<PracticeTracksPage />} />
        <Route path="/student-guide" element={<StudentGuidePage />} />
        <Route path="/subscription" element={<SubscriptionPage />} />
        <Route path="/pricing" element={<SubscriptionPage />} />
        <Route path="/resources" element={<ResourcesPage />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="/terms" element={<TermsPage />} />
        <Route path="/privacy" element={<PrivacyPage />} />
        <Route path="/privacy/requests" element={<ProtectedRoute><PrivacyRequestsPage /></ProtectedRoute>} />
        <Route path="/forgot-password" element={<AccountEmail key="forgot-password" />} />
        <Route path="/reset-password" element={<AccountEmail key="reset-password" />} />
        <Route path="/verify-email" element={<AccountEmail key="verify-email" />} />
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <Dashboard />
            </ProtectedRoute>
          }
        />
        <Route
          path="/resume-intelligence"
          element={
            <ProtectedRoute>
              <ResumeIntelligence />
            </ProtectedRoute>
          }
        />
        <Route
          path="/account"
          element={
            <ProtectedRoute>
              <AccountManagement />
            </ProtectedRoute>
          }
        />
        <Route
          path="/interview-type"
          element={
            <ProtectedRoute>
              <InterviewType />
            </ProtectedRoute>
          }
        />
        <Route
          path="/interview/start"
          element={
            <ProtectedRoute>
              <StartInterviewPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/interview/:sessionId"
          element={
            <ProtectedRoute>
              <InterviewPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/interview/:sessionId/report"
          element={
            <ProtectedRoute>
              <InterviewReportPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/interview-complete"
          element={
            <ProtectedRoute>
              <InterviewComplete />
            </ProtectedRoute>
          }
        />
        <Route path="/interview" element={<Navigate to="/interview/start" replace />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </RouteScreen>
    </BrowserRouter>
  )
}
