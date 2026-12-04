import ServiceStatus from './ServiceStatus';
import {WorkflowSettings} from './ReleaseTools';
import BookingList from './BookingList';
import {PricingForm} from './Finance';
import AuditTrail from './AuditTrail';
import {QualitySummary} from './QualityReview';
import {Field,Form,Note,ResourceStatus} from './shared';
import {dateLabel,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {OrganizationReviews,QuotationQueue} from './OrganizationApproval';
import {PartnershipOversight} from './Partners';
import '../../styles/role-flow.css';

export default function Administration({revision,onRefresh,onOpen,userId}) {
  const [params,setParams]=useSearchParams();
  const sections=[['organizations','Companies & colleges'],['interviewers','Interviewers'],['interviews','Interviews & quotes'],['support','Support cases'],['settings','Settings & records']];
  const section=sections.some(([key])=>key===params.get('section'))?params.get('section'):'organizations';
  const resource=useResource(['organizations','interviews'].includes(section)?null:'/admin',revision);
  const changeSection=next=>setParams(current=>{const query=new URLSearchParams(current);query.set('section',next);return query;});
  return <>
    <nav className="page-tabs" aria-label="Administration workflow">{sections.map(([key,label])=><button type="button" key={key} aria-current={section===key?'page':undefined} onClick={()=>changeSection(key)}>{label}</button>)}</nav>
    {section==='organizations' && <>
      <OrganizationReviews revision={revision} onRefresh={onRefresh}/>
      <details className="recruit-panel recruit-disclosure"><summary>Company–college partnership oversight</summary><PartnershipOversight revision={revision} onRefresh={onRefresh}/></details>
    </>}
    {section==='interviews' && <QuotationQueue revision={revision} onOpen={onOpen}/>}
    {section==='interviews' && <section className="recruit-panel"><h2>All recruitment interviews</h2><p className="recruit-help">Open an interview to review its schedule, evaluation or test financial records.</p><BookingList path="/admin/bookings" revision={revision} onOpen={onOpen}/></section>}
    <ResourceStatus resource={resource}/>
    {resource.data && <>
      {section==='interviewers' && <><section className="recruit-panel"><h2>Interviewer verification</h2>
        <p>Check identity and professional evidence before approving an interviewer. You cannot approve your own application.</p>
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
      </section><details className="recruit-panel recruit-disclosure"><summary>Interviewer quality reviews</summary><QualitySummary admin revision={revision}/></details></>}
      {section==='settings' && <>
      <ServiceStatus/>
      <WorkflowSettings revision={revision} onRefresh={onRefresh}/>
      <details className="recruit-panel recruit-disclosure"><summary>Configure test pricing</summary><PricingForm onRefresh={onRefresh}/>
      <section className="recruit-panel"><h2>Current test pricing versions</h2>
        {!resource.data.policies.length && <p>No pricing is configured. Enter an explicit test policy before creating quotations.</p>}
        <ul>{resource.data.policies.map(policy=><li key={policy._id}>{policy.name} · {policy.currency} · {dateLabel(policy.created_at)} · TEST</li>)}</ul>
      </section></details>
      <AuditTrail revision={revision}/>
      </>}
      {section==='support' && <section className="recruit-panel"><h2>Complaints, disputes and refunds</h2>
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
      </section>}
    </>}
  </>;
}
import {useSearchParams} from 'react-router-dom';
