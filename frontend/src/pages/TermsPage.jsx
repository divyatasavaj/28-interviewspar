import { Link } from 'react-router-dom';
import PolicyPage, { PolicySection } from '../components/PolicyPage';

export default function TermsPage() {
  return <PolicyPage title="Terms of use" kind="terms" introduction="These terms explain how to use InterviewSpar for personal practice and the human interview recruitment pilot.">
    <PolicySection title="Practice and hiring are different">
      <p>Practice exercises and AI-assisted feedback support learning. They can contain mistakes and are not a job offer, certification, or promise of employment. Companies make their own hiring decisions after reviewing the available evidence.</p>
      <p>Recruitment interviews use a company-provided meeting link. The company and meeting provider control that call. InterviewSpar does not currently host or record recruitment video calls.</p>
    </PolicySection>
    <PolicySection title="Responsibilities for each participant">
      <p><strong>Candidates:</strong> provide accurate information, share only material you are entitled to share, attend agreed interviews, and follow the stated rules on outside help and AI tools.</p>
      <p><strong>Companies:</strong> provide clear role requirements, authorized candidate invitations, accurate meeting details, and fair, evidence-based review. Use candidate information only for the agreed recruitment purpose. Release feedback intentionally; candidates see feedback only after the company releases it.</p>
      <p><strong>Interviewers:</strong> represent your experience honestly, complete platform verification, disclose conflicts of interest, protect confidential information, and evaluate only what you observed. Accept an assignment only when you can attend and understand its scope.</p>
      <p><strong>Colleges:</strong> obtain the student’s separate permission before sharing their identity or referring them to an employer. Placement access does not include private meeting links or internal interviewer notes.</p>
    </PolicySection>
    <PolicySection title="Charges, earnings, and cancellations">
      <p>The recruitment finance workflow is in test mode. Quotations, collections, refunds, statements, and interviewer earnings are simulations. No real money is collected, transferred, or paid out, and test statements are not tax invoices.</p>
      <p>Pricing and commissions are shown in the relevant quote; there is no universal fixed rate. Do not treat simulated earnings as money owed or a confirmed payout date. Real payments require a provider and approved commercial, tax, cancellation, refund, no-show, and payout policies first.</p>
      <p>If you cannot attend, request a change or cancellation promptly. The pilot does not promise an automatic refund percentage or no-show fee. Use the interview’s support case flow for assignment, simulated finance, or evaluation disputes.</p>
    </PolicySection>
    <PolicySection title="Confidentiality and acceptable use">
      <p>Keep candidate information, meeting links, proprietary questions, and internal evaluation notes private. Use submitted material only for the agreed service. These terms do not transfer ownership of your work to another participant.</p>
      <p>Do not impersonate someone, leak private information, submit malicious code, harass others, manipulate evaluations, or bypass access controls. Access or assignments may be restricted while reported abuse, conflicts, or verification issues are reviewed. Contact support to challenge an action.</p>
    </PolicySection>
    <PolicySection title="Permissions, changes, and help">
      <p>Agreeing to these terms does not authorize every use of your data. Resume storage, saved practice, optional AI assistance, camera/microphone use, and recruitment sharing have their own controls where those features are offered. Read the <Link className="underline" to="/privacy">Privacy Notice</Link> before sharing information.</p>
      <p>Your signup records the accepted terms version, privacy notice version, and acceptance time. Material changes should be explained before any new permissions or commercial obligations are requested. Nothing here removes rights or remedies available under applicable law.</p>
      <p>Use <Link className="underline" to="/contact">Contact</Link> for product help or a <Link className="underline" to="/privacy/requests">private data or grievance request</Link> for personal information matters. Do not share sensitive information publicly.</p>
    </PolicySection>
  </PolicyPage>;
}
