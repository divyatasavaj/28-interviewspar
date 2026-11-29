import {BookingTable} from './Organizations';
import {PricingForm} from './Finance';
import AuditTrail from './AuditTrail';
import {QualitySummary} from './QualityReview';
import {Field,Form,Note,ResourceStatus} from './shared';
import {dateLabel,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';

export default function Administration({revision,onRefresh,onOpen,userId}) {
  const resource=useResource('/admin',revision);
  return <>
    <ResourceStatus resource={resource}/>
    {resource.data && <>
      <section className="recruit-panel"><h2>Interviewer verification</h2>
        <p>Review the applicant's professional evidence and identity outside this platform before recording approval. Applicants cannot approve themselves.</p>
        {!resource.data.professionals.length && <p>No professional applications yet.</p>}
        {resource.data.professionals.map(profile=><details className="recruit-disclosure" key={profile._id}>
          <summary>{profile.name} · {statusLabel(profile.status)} · {profile.expertise.join(', ')}</summary>
          <p>{profile.email} · {profile.headline} · {profile.experience_years} years</p><p>{profile.evidence}</p>
          <a href={profile.professional_url} target="_blank" rel="noopener noreferrer" className="text-action">Open professional evidence link</a>
          {profile.verification_note && <p>Previous verification record: {profile.verification_note}</p>}
          {profile._id!==userId && <Form submit={form=>request('/professionals/'+profile._id+'/verification',{status:text(form,'status'),note:text(form,'note')})} onDone={onRefresh} button="Record verification decision">
            <Field label="Verification decision"><select required name="status"><option value="">Choose after review</option><option value="approved">Approve</option><option value="rejected">Reject</option><option value="suspended">Suspend</option></select></Field>
            <Note label="Verification evidence and decision record" minLength={10}/>
          </Form>}
        </details>)}
      </section>
      <section className="recruit-panel"><h2>Organization oversight</h2>
        {resource.data.organizations.map(org=><details key={org._id} className="recruit-disclosure"><summary>{org.name} · {org.kind} · {org.verification}</summary>
          <p>{org.legal_name} · {org.address} · GSTIN: {org.gstin || 'not provided'}</p>
          <Form submit={form=>request('/organizations/'+org._id+'/verification',{status:text(form,'status'),note:text(form,'note')})} onDone={onRefresh} button="Record organization review">
            <Field label="Review outcome"><select required name="status"><option value="">Choose after review</option><option value="approved">Approve</option><option value="rejected">Reject</option><option value="suspended">Suspend</option></select></Field>
            <Note label="Review evidence" minLength={10}/>
          </Form>
        </details>)}
      </section>
      <PricingForm onRefresh={onRefresh}/>
      <section className="recruit-panel"><h2>Current test pricing versions</h2>
        {!resource.data.policies.length && <p>No pricing is configured. Enter an explicit test policy before creating quotations.</p>}
        <ul>{resource.data.policies.map(policy=><li key={policy._id}>{policy.name} · {policy.currency} · {dateLabel(policy.created_at)} · TEST</li>)}</ul>
      </section>
      <section className="recruit-panel"><h2>Interview oversight and test finance</h2><BookingTable items={resource.data.bookings} onOpen={onOpen}/></section>
      <section className="recruit-panel"><h2>Complaints, disputes and refunds</h2>
        {!resource.data.cases.length && <p>No cases filed.</p>}
        {resource.data.cases.map(item=><details className="recruit-disclosure" key={item._id}>
          <summary>{statusLabel(item.kind)} · {item.status} · {dateLabel(item.created_at)}</summary><p>{item.message}</p>
          <button type="button" className="text-action" onClick={()=>onOpen(item.booking_id)}>Open related interview</button>
          {item.resolution && <p>Resolution: {item.resolution}</p>}
          {item.status==='open' && <Form submit={form=>request('/cases/'+item._id+'/resolve',{version:item.version,status:text(form,'status'),note:text(form,'note')})} onDone={onRefresh} button="Save case resolution">
            <Field label="Resolution outcome"><select name="status"><option value="resolved">Resolved</option><option value="dismissed">Dismissed with explanation</option></select></Field>
            <Note label="Resolution record" minLength={10}/>
          </Form>}
        </details>)}
      </section>
      <AuditTrail revision={revision}/>
      <QualitySummary admin revision={revision}/>
    </>}
  </>;
}
