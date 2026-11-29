import { Link } from 'react-router-dom';
import PolicyPage, { PolicySection } from '../components/PolicyPage';

export default function PrivacyPage() {
  return <PolicyPage title="Privacy notice" kind="privacy" introduction="Here is what InterviewSpar processes, why it is needed, and how you can ask for access, corrections, or deletion.">
    <PolicySection title="Information used to provide the service">
      <p><strong>Your account:</strong> name, email, password hash, profile, verification and security records, and the policy versions and time accepted at signup. Sign-in tokens are kept in your browser.</p>
      <p><strong>Preparation:</strong> extracted resume text and analysis, job descriptions you submit, saved plans, practice answers and code, feedback, bookmarks, and reminder preferences. These support your chosen preparation features. Avoid uploading unnecessary sensitive information.</p>
      <p><strong>Recruitment:</strong> invitations, your separately confirmed availability and sharing permissions, professional verification evidence, attendance declarations, evaluations, company decisions, support cases, and test financial and audit records. These support scheduling, review, dispute handling, and controlled access.</p>
      <p><strong>Private requests:</strong> your request type, message, status, and the operator’s response history. These support access, correction, deletion, withdrawal, and complaint handling.</p>
    </PolicySection>
    <PolicySection title="Camera, microphone, and AI">
      <p>Your browser asks for device permissions. Practice can record derived observations such as speaking pace, face visibility, and tab changes with the submitted answer; those measurements have limits and are not proof of honesty or employability. Recruitment does not reuse practice camera observations as a hiring score.</p>
      <p>The guided demo’s camera clip stays in that tab and is not saved to interview history. Spoken and coding drafts can be kept in this tab’s browser storage for recovery and are cleared on logout. The recruitment pilot does not host or record video calls; the company’s meeting provider may have separate terms and recording controls.</p>
      <p>Optional AI-assisted review can send the relevant answer, question, and feedback context to the configured AI provider. Coding execution can send submitted code and test inputs to the configured isolated execution service. Browser speech services and configured voice services may process speech or question text. Review the feature’s permission text before using it.</p>
      <p>Signup acceptance is separate from device permissions, optional AI assistance, resume storage, saved practice, and candidate data-sharing consent. You can stop your camera or microphone and choose the available text or coding flow where offered.</p>
    </PolicySection>
    <PolicySection title="Who can see recruitment information">
      <p>Authorized company team members and the assigned interviewer see the information needed for their work. Candidates see their own booking and feedback explicitly released by the company; private internal evaluation notes are excluded. College access is limited to authorized, consented placement progress and any separately shared feedback.</p>
      <p>Authorized platform administrators can review operational, verification, support, test finance, and audit information. Access controls reduce exposure, but do not make public meeting links or information you share outside InterviewSpar private. Do not put confidential information into public issue reports.</p>
    </PolicySection>
    <PolicySection title="Your choices and requests">
      <p>You can update your profile, remove saved resumes, and delete individual practice interviews using the account and report controls. Recruitment sharing requires separate permission. To request an explanation, access, correction, account or recruitment deletion, withdrawal, or a complaint review, <Link className="underline" to="/privacy/requests">send a private request</Link>. A request is reviewed by an operator and is not an automatic erasure confirmation.</p>
      <p>Purpose-specific permissions can affect which features remain available. A request concerning a company-controlled meeting or information already shared with an employer may also require that organization’s involvement. The operator should explain any information that must be retained.</p>
      <p>This notice is written for the current Indian pilot. India’s <a className="underline" href="https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf" target="_blank" rel="noreferrer">official data protection rules</a> have phased commencement. Publishing this notice does not certify legal compliance; the operator must complete the applicable launch review.</p>
    </PolicySection>
  </PolicyPage>;
}
