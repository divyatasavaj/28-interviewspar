import {useState} from 'react';
import {Field,Form,Note,ResourceStatus} from './shared';
import {dateLabel,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {BookingTable} from './BookingList';

export default function OrganizationApproval({organization,onRefresh}) {
  const status=organization.verification;
  return <section className="recruit-panel" aria-label="Platform connection">
    <h2>{status==='approved'?'Connected to the platform':'Connect your organization to the platform'}</h2>
    <p><strong>{statusLabel(status)}</strong>{organization.verified_at && <> · Reviewed {dateLabel(organization.verified_at)}</>}</p>
    {status==='approved'?<p>Find a verified partner in Partners, agree an interview request, then invite or refer candidates. A connection does not share private student data.</p>:
      <p>Complete organization details → Request approval → Administrator reviews → Start partner and interview work.</p>}
    {organization.verification_note && status!=='approved' && <p>Review response: {organization.verification_note}</p>}
    {status==='pending' && <p role="status">Your request is waiting for platform administration. You can return here to check its status.</p>}
    {status==='suspended' && <p>New partnerships and interview assignments are paused. Contact support for review; existing records remain available.</p>}
    {['owner','admin'].includes(organization.access) && ['unverified','rejected'].includes(status) && <Form
      submit={form=>request('/organizations/'+organization._id+'/approval-request',{version:organization.version,message:text(form,'message')})}
      onDone={onRefresh} button="Request platform approval">
      <Field label="Organization identity and contact evidence"><textarea name="message" required minLength={20} maxLength={2000} rows={3} placeholder="Explain who you represent and how the platform team can verify your organization."/></Field>
      <p className="recruit-help">A platform administrator reviews this evidence. Sending a request does not grant approval.</p>
    </Form>}
  </section>;
}

export function OrganizationReviews({revision,onRefresh}) {
  const [filters,setFilters]=useState({q:'',kind:'all',status:'all',offset:0});
  const [copied,setCopied]=useState('');
  const resource=useResource('/organization-reviews?'+new URLSearchParams(filters),revision);
  const update=values=>setFilters(current=>({...current,...values,offset:0}));
  async function copy(kind){
    try{await navigator.clipboard.writeText(window.location.origin+'/signup?workspace='+kind);setCopied('Signup link copied. The organization owner creates an account, then requests platform approval.');}
    catch{setCopied('Signup address: '+window.location.origin+'/signup?workspace='+kind);}
  }
  return <section className="recruit-panel"><h2>Company & college onboarding</h2>
    <p>Share signup → Owner creates organization → Owner requests approval → Verify evidence → Approve or send a reason. An administrator cannot approve their own organization.</p>
    <div className="recruit-inline-actions"><button type="button" className="text-action" onClick={()=>copy('company')}>Copy company signup link</button><button type="button" className="text-action" onClick={()=>copy('college')}>Copy college signup link</button></div>
    {copied && <p role="status">{copied}</p>}
    <form className="recruit-inline-actions" aria-label="Find organizations" onSubmit={event=>{event.preventDefault();update({q:new FormData(event.currentTarget).get('q').trim()});}}>
      <Field label="Find company or college" name="q" type="search" required={false} maxLength={120}/><button type="submit" className="text-action">Search</button>
    </form>
    <div className="recruit-fields"><Field label="Organization type"><select value={filters.kind} onChange={event=>update({kind:event.target.value})}><option value="all">Companies & colleges</option><option value="company">Companies</option><option value="college">Colleges</option></select></Field>
      <Field label="Platform status"><select value={filters.status} onChange={event=>update({status:event.target.value})}>{['all','pending','unverified','approved','rejected','suspended'].map(status=><option key={status} value={status}>{statusLabel(status)}</option>)}</select></Field></div>
    <ResourceStatus resource={resource}/>
    {resource.data && <>
      {!resource.data.items.length && <p>No matching organizations. Share a signup link to begin onboarding.</p>}
      {resource.data.items.map(org=><details key={org._id} className="recruit-disclosure"><summary>{org.name} · {org.kind} · {statusLabel(org.verification)}</summary>
        <p>{org.legal_name || org.name} · {org.address || 'Address not provided'}</p>
        {org.website && <p><a href={org.website} className="text-action" target="_blank" rel="noopener noreferrer">Organization website</a></p>}
        {org.approval_request && <p>Approval request: {org.approval_request.message} · {dateLabel(org.approval_request.requested_at)}</p>}
        {org.verification_note && <p>Previous review: {org.verification_note}</p>}
        <Form key={org.version} submit={form=>request('/organizations/'+org._id+'/verification',{version:org.version,status:text(form,'status'),note:text(form,'note')})} onDone={onRefresh} button="Save platform review">
          <Field label="Review outcome"><select name="status" required defaultValue=""><option value="">Choose after verifying evidence</option><option value="approved">Approve platform connection</option><option value="rejected">Reject with a reason</option><option value="suspended">Suspend new work</option></select></Field><Note label="Evidence and review reason" minLength={10}/>
        </Form>
      </details>)}
      <nav className="recruit-inline-actions" aria-label="Organization review pages"><span>{resource.data.total} organizations</span><button type="button" disabled={!filters.offset || resource.loading} onClick={()=>setFilters(current=>({...current,offset:Math.max(0,current.offset-25)}))}>Previous</button><button type="button" disabled={!resource.data.has_more || resource.loading} onClick={()=>setFilters(current=>({...current,offset:current.offset+25}))}>Next</button></nav>
    </>}
  </section>;
}

export function QuotationQueue({revision,onOpen}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource('/quote-queue?offset='+offset,revision);
  return <section className="recruit-panel"><h2>Assignments awaiting quotation</h2><p>Open an offered assignment, prepare its test quotation, then the company owner approves the total and the interviewer accepts the offer.</p><ResourceStatus resource={resource}/>
    {resource.data && <><BookingTable items={resource.data.items} onOpen={onOpen}/><nav className="recruit-inline-actions" aria-label="Quotation pages"><span>{resource.data.total} awaiting quotation</span><button type="button" disabled={!offset || resource.loading} onClick={()=>setOffset(value=>Math.max(0,value-25))}>Previous</button><button type="button" disabled={!resource.data.has_more || resource.loading} onClick={()=>setOffset(value=>value+25)}>Next</button></nav></>}
  </section>;
}
