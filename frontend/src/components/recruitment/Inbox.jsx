import {AvailabilityFields,Form,ResourceStatus} from './shared';
import {dateLabel,readWindow,request} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {PlacementControls} from './ReleaseTools';
import BookingList from './BookingList';
import {Link} from 'react-router-dom';

const invitationLabel=kind=>kind==='college'?'College placement invitation':kind==='team'?'Team invitation':'Company interview invitation';

export function InvitationReview({invitationId,token,revision,onDone}) {
  const resource=useResource('/invitations/'+invitationId,revision);
  const invitation=resource.data;
  return <section className="recruit-panel"><h2>Review your invitation</h2><ResourceStatus resource={resource}/>
    {invitation && <>
      <p><strong>{invitation.org_name}</strong> · {invitation.kind==='team'?'Team membership':invitation.kind==='college'?'Placement coordination':'Company recruitment interview'}</p>
      {invitation.interview && <><h3>{invitation.interview.job_snapshot.title}</h3><details className="recruit-disclosure"><summary>Role details & interview instructions</summary><p>{invitation.interview.job_snapshot.description}</p><p>{invitation.interview.job_snapshot.instructions}</p></details></>}
      <p>Accept before {dateLabel(invitation.expires_at)} using the email this invitation was sent to.</p>
      <Form submit={form=>request('/invitations/'+invitationId+'/accept',{
        ...(token?{token}:{}),consent:form.has('consent'),
        availability:invitation.kind==='candidate'?readWindow(form):[],
        share_with_employers:form.has('employer_sharing'),
      })} onDone={result=>onDone(result,invitation,true)} button="Accept invitation">
        {invitation.kind==='candidate' && <>
          <h3>When can you attend?</h3><p>Share a future time window. The company will propose a time with an interviewer; accepting this invitation does not book a time yet.</p><AvailabilityFields/>
          <p>The company and assigned interviewer can see your name, interview details, attendance and evaluation. The company chooses when to release feedback.</p>
          {invitation.interview?.college_id && <p>Your referring college can see placement progress and any feedback the company explicitly releases to it.</p>}
          <details className="recruit-disclosure"><summary>Full information-sharing details</summary><p>Your private practice history stays separate. Released college feedback can include rubric scores, evidence, strengths, development areas and the recommendation. Internal hiring notes and meeting links stay private.</p></details>
        </>}
        {invitation.kind==='college' && <><p>The placement team will manage screening and placement coordination for this roster and see consented placement progress. Any company interview requires a separate invitation explaining who can access its information and feedback.</p>
          <label className="recruit-checkbox"><input type="checkbox" name="employer_sharing"/>Allow this college to share my name and email with its partner employers after screening.</label></>}
        <label className="recruit-checkbox"><input type="checkbox" name="consent" required/>{invitation.kind==='candidate'?'I understand this is a company recruitment interview and consent to the stated information sharing.':'I agree to join this organization or placement workflow as described.'}</label>
      </Form>
      <Form submit={()=>request('/invitations/'+invitationId+'/decline',{})} onDone={result=>onDone(result,invitation,false)} button="Decline invitation"/>
    </>}
  </section>;
}

export default function Inbox({workspace,onOpen,onInvitation,revision=workspace,onRefresh}) {
  return <>
    <section className="recruit-panel"><h2>My invitations</h2>
      {!workspace.invitations.length && <p>No new invitations. Your company or college can invite the email on your account.</p>}
      <ul className="recruit-list">{workspace.invitations.map(invitation=><li key={invitation._id}><div><strong>{invitation.org_name}</strong><small>{invitationLabel(invitation.kind)} · Expires {dateLabel(invitation.expires_at)}</small></div>
        <button type="button" className="text-action" onClick={()=>onInvitation(invitation._id)}>Review invitation</button></li>)}</ul>
    </section>
    <section className="recruit-panel"><h2>My recruitment interviews</h2><p>Open an interview to share times, check the booking, join the meeting or read released feedback. Looking to prepare? <Link className="text-action" to="/dashboard">Go to personal practice</Link>.</p>
      <BookingList path="/my-bookings?role=candidate" revision={revision} onOpen={onOpen}/></section>
    {!!workspace.college_memberships.length && <section className="recruit-panel"><h2>My college placement participation</h2>
      {workspace.college_memberships.map(item=><PlacementControls key={item._id} item={item} onRefresh={onRefresh}/>)}</section>}
  </>;
}
