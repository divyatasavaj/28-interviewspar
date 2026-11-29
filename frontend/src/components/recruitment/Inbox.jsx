import {AvailabilityFields,Form,ResourceStatus} from './shared';
import {dateLabel,readWindow,request} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import BookingList from './BookingList';

export function InvitationReview({invitationId,token,revision,onDone}) {
  const resource=useResource('/invitations/'+invitationId,revision);
  const invitation=resource.data;
  return <section className="recruit-panel"><h2>Review your invitation</h2><ResourceStatus resource={resource}/>
    {invitation && <>
      <p><strong>{invitation.org_name}</strong> · {invitation.kind==='team'?'Team membership':invitation.kind==='college'?'Placement coordination':'Company recruitment interview'}</p>
      {invitation.interview && <><h3>{invitation.interview.job_snapshot.title}</h3><p>{invitation.interview.job_snapshot.description}</p><p>{invitation.interview.job_snapshot.instructions}</p></>}
      <p>Expires {dateLabel(invitation.expires_at)}. This invitation is bound to your verified email address.</p>
      <Form submit={form=>request('/invitations/'+invitationId+'/accept',{
        ...(token?{token}:{}),consent:form.has('consent'),
        availability:invitation.kind==='candidate'?readWindow(form):[],
        share_with_employers:form.has('employer_sharing'),
      })} onDone={result=>onDone(result,invitation,true)} button="Accept invitation">
        {invitation.kind==='candidate' && <>
          <h3>Your availability</h3><AvailabilityFields/>
          <p>Your name, invitation details, attendance confirmations and interview evaluation are shared with the hiring company and assigned interviewer. Feedback is released by the company. Private practice history is separate.</p>
          {invitation.interview?.college_id && <p>Your referring college can see placement progress. If the company explicitly releases reviewed feedback to that college, it can also see the rubric, supporting evidence, strengths, development areas and recommendation. Internal hiring notes and meeting links stay private.</p>}
        </>}
        {invitation.kind==='college' && <><p>The placement team will manage screening and placement coordination for this roster and see consented placement progress. Any company interview requires a separate invitation explaining who can access its information and feedback.</p>
          <label className="recruit-checkbox"><input type="checkbox" name="employer_sharing"/>Allow this college to share my name and email with its partner employers after screening.</label></>}
        <label className="recruit-checkbox"><input type="checkbox" name="consent" required/>{invitation.kind==='candidate'?'I understand this is a company recruitment interview and consent to the stated information sharing.':'I agree to join this organization or placement workflow as described.'}</label>
      </Form>
      <Form submit={()=>request('/invitations/'+invitationId+'/decline',{})} onDone={result=>onDone(result,invitation,false)} button="Decline invitation"/>
    </>}
  </section>;
}

export default function Inbox({workspace,onOpen,onInvitation,revision=workspace}) {
  return <>
    <section className="recruit-panel"><h2>My invitations</h2>
      {!workspace.invitations.length && <p>No pending invitations. A company or college can invite your verified email address.</p>}
      <ul className="recruit-list">{workspace.invitations.map(invitation=><li key={invitation._id}><div><strong>{invitation.org_name}</strong><small>{invitation.kind} · Expires {dateLabel(invitation.expires_at)}</small></div>
        <button type="button" className="text-action" onClick={()=>onInvitation(invitation._id)}>Review invitation</button></li>)}</ul>
    </section>
    <section className="recruit-panel"><h2>My recruitment interviews</h2><p>These are company recruitment interviews. Your personal practice sessions remain in the practice dashboard.</p>
      <BookingList path="/my-bookings?role=candidate" revision={revision} onOpen={onOpen}/></section>
    {!!workspace.college_memberships.length && <section className="recruit-panel"><h2>My college placement participation</h2>
      <ul>{workspace.college_memberships.map(item=><li key={item._id}>{item.college_name || 'College placement'} · Screening: {item.screening.replaceAll('_',' ')} · Employer-sharing consent: {item.share_with_employers?'given':'not given'}</li>)}</ul></section>}
  </>;
}
