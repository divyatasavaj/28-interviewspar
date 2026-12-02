import {useState} from 'react';
import {Field,Form,ResourceStatus,SimpleAction} from './shared';
import {useResource} from './useRecruitmentResource';
import {names,request,statusLabel,text} from '../../utils/recruitment';

function Pages({resource,offset,setOffset,label}) {
  return resource.data && <nav className="recruit-inline-actions" aria-label={label}>
    <span>{resource.data.total} results</span>
    <button type="button" className="text-action" disabled={resource.loading || !offset} onClick={()=>setOffset(value=>Math.max(0,value-20))}>Previous</button>
    <button type="button" className="text-action" disabled={resource.loading || !resource.data.has_more} onClick={()=>setOffset(value=>value+20)}>Next</button>
  </nav>;
}

export function OpportunityFields() {
  return <>
    <div className="recruit-fields">
      <Field label="Interviewer request title" name="title" minLength={3} maxLength={160} placeholder="e.g. Backend interviewer for graduate hiring"/>
      <Field label="Interview domain" name="domain" minLength={2} maxLength={80} placeholder="e.g. Backend"/>
      <Field label="Required verified expertise (comma separated)" name="expertise" maxLength={1600} placeholder="e.g. Backend"/>
      <Field label="Minimum relevant experience (years)" name="experience" type="number" min={0} max={60} step={1}/>
      <Field label="Expected number of interviews" name="volume" type="number" min={1} max={10000} step={1}/>
    </div>
    <Field label="Work and evaluation expectations"><textarea name="description" required minLength={30} maxLength={4000} rows={4} placeholder="Describe the interview work and evaluation skills needed. Keep candidate details private."/></Field>
  </>;
}

function CreateRequest({organization,onDone}) {
  const [search,setSearch]=useState(''),[offset,setOffset]=useState(0),[openingId,setOpeningId]=useState('');
  const openings=useResource('/organizations/'+organization._id+'/openings?'+new URLSearchParams({status:'open',q:search,offset:String(offset),limit:'20'}));
  return <>
    <p>Post the interviewing work you need. Approved professionals can apply; you review them before assigning any candidate.</p>
    <form className="recruit-inline-actions" aria-label="Find a hiring role" onSubmit={event=>{
      event.preventDefault();setSearch(text(new FormData(event.currentTarget),'role_search'));setOffset(0);setOpeningId('');
    }}><Field label="Find a hiring role to link (optional)" name="role_search" type="search" required={false} maxLength={120}/><button className="text-action" type="submit">Find role</button></form>
    <ResourceStatus resource={openings}/><Pages resource={openings} offset={offset} setOffset={value=>{setOffset(value);setOpeningId('');}} label="Hiring role pages"/>
    <Form button="Publish interviewer request" submit={form=>request('/organizations/'+organization._id+'/interviewer-opportunities',{
      title:text(form,'title'),domain:text(form,'domain'),expertise:names(text(form,'expertise')),
      min_experience_years:Number(text(form,'experience')),planned_interviews:Number(text(form,'volume')),
      description:text(form,'description'),opening_id:openingId || null,
    })} onDone={onDone}>
      <OpportunityFields/>
      <Field label="Linked candidate hiring role"><select value={openingId} onChange={event=>setOpeningId(event.target.value)}>
        <option value="">No linked role</option>{openings.data?.items.map(row=><option key={row._id} value={row._id}>{row.title} · {row.domain}</option>)}
      </select></Field>
      <p className="recruit-help">If linked, use that role’s domain. This post does not hire an employee or assign a candidate. Charges and interviewer compensation are agreed for each interview quotation.</p>
    </Form>
  </>;
}

export function OpportunitySummary({opportunity}) {
  return <><h3>{opportunity.title}</h3><p>{opportunity.company_name}{opportunity.company_verified && ' · Platform approved'}</p>
    <p>{opportunity.domain} · {opportunity.min_experience_years}+ years · {opportunity.planned_interviews} expected interviews · {statusLabel(opportunity.status)}</p>
    <p>{opportunity.expertise?.join(', ')}</p><p>{opportunity.description}</p>
    {opportunity.opening_title && <p>Hiring role: {opportunity.opening_title}</p>}</>;
}

function Applicants({opportunity,writable,revision,onDone,onSelectInterviewer}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource('/interviewer-opportunities/'+opportunity._id+'/applications?offset='+offset,revision);
  return <section className="recruit-panel"><h3>Applicants · {opportunity.title}</h3>
    <p>Shortlisting adds an interviewer to your preferred pool. Open a candidate interview to choose the professional and a shared time, then send an offer.</p>
    <ResourceStatus resource={resource}/>
    {resource.data && !resource.data.items.length && <p>No applications yet. Verified interviewers can find this request in their Opportunities section.</p>}
    {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}>
      <h4>{row.professional?.name}</h4><p>{row.professional?.headline} · {statusLabel(row.status)}</p>
      <p>{row.professional?.experience_years} years · {row.professional?.expertise?.join(', ')}</p>
      {row.professional?.professional_url && <a className="text-action" href={row.professional.professional_url} target="_blank" rel="noopener noreferrer">Professional profile</a>}
      <p>{row.note}</p>
      {!row.currently_eligible && <p className="recruit-help">This applicant is not currently eligible. Verification, relevant expertise and independence are checked again before booking.</p>}
      {writable && ['applied','shortlisted'].includes(row.status) && <div className="recruit-inline-actions">
        {row.status==='applied' && row.currently_eligible && opportunity.status==='open' && <SimpleAction path={'/interviewer-applications/'+row._id+'/actions'} body={{version:row.version,action:'shortlist'}} label="Shortlist interviewer" onDone={onDone}/>}
        {row.status==='shortlisted' && row.currently_eligible && onSelectInterviewer && <button type="button" className="text-action" onClick={()=>onSelectInterviewer(row.interviewer_id)}>Use for a candidate interview</button>}
        <SimpleAction path={'/interviewer-applications/'+row._id+'/actions'} body={{version:row.version,action:'decline'}} label="Decline application" onDone={onDone}/>
      </div>}
    </article>)}
    <Pages resource={resource} offset={offset} setOffset={setOffset} label="Interviewer applicant pages"/>
  </section>;
}

export default function CompanyInterviewerOpportunities({organization,revision=0,onRefresh,onSelectInterviewer}) {
  const [local,setLocal]=useState(0),[offset,setOffset]=useState(0),[selected,setSelected]=useState(''),[creating,setCreating]=useState(false);
  const resource=useResource(organization.verification==='approved'?'/organizations/'+organization._id+'/interviewer-opportunities?offset='+offset:null,revision+':'+local);
  const writable=['owner','recruiter','admin'].includes(organization.access);
  const opportunity=resource.data?.items.find(row=>row._id===selected);
  const changed=result=>{setLocal(value=>value+1);onRefresh?.(result);};
  return <section className="recruit-panel"><h2>Recruit interviewers</h2>
    <p>Publish request → Review applicants → Shortlist → Assign a candidate interview.</p>
    {organization.verification!=='approved'?<p>Submit your organization for platform approval before publishing interviewer work.</p>:<>
      {writable && <details className="recruit-disclosure" onToggle={event=>setCreating(event.currentTarget.open)}><summary>Create an interviewer request</summary>{creating && <CreateRequest organization={organization} onDone={result=>{changed(result);setOffset(0);setSelected(result._id);}}/>}</details>}
      <ResourceStatus resource={resource}/>
      {resource.data && !resource.data.items.length && <p>No interviewer requests yet. Create one to invite applications from verified professionals.</p>}
      {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}><OpportunitySummary opportunity={row}/>
        <div className="recruit-inline-actions"><button type="button" className="text-action" aria-expanded={selected===row._id} onClick={()=>setSelected(value=>value===row._id?'':row._id)}>{selected===row._id?'Hide applicants':'View applicants'}</button>
        {writable && <SimpleAction path={'/interviewer-opportunities/'+row._id+'/status'} body={{version:row.version,status:row.status==='open'?'closed':'open'}} label={row.status==='open'?'Close request':'Reopen request'} onDone={changed}/>}</div>
      </article>)}
      <Pages resource={resource} offset={offset} setOffset={value=>{setOffset(value);setSelected('');}} label="Interviewer request pages"/>
      {opportunity && <Applicants key={opportunity._id} opportunity={opportunity} writable={writable} revision={revision+':'+local} onDone={changed} onSelectInterviewer={onSelectInterviewer}/>}
    </>}
  </section>;
}

function MyApplications({revision,onDone}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource('/interviewer-applications/mine?offset='+offset,revision);
  return <section className="recruit-panel"><h2>My work applications</h2><ResourceStatus resource={resource}/>
    {resource.data && !resource.data.items.length && <p>Your applications and company responses will appear here.</p>}
    {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}><h3>{row.opportunity_title}</h3><p>{row.company_name} · {statusLabel(row.status)}</p>
      {row.status==='shortlisted' && <p>The company shortlisted you. An interview is confirmed only after you accept a separate candidate assignment and its quotation.</p>}
      {['applied','shortlisted'].includes(row.status) && <SimpleAction path={'/interviewer-applications/'+row._id+'/actions'} body={{version:row.version,action:'withdraw'}} label="Withdraw application" onDone={onDone}/>}
    </article>)}
    <Pages resource={resource} offset={offset} setOffset={setOffset} label="My application pages"/>
  </section>;
}

export function InterviewerOpportunityBoard({revision=0,onRefresh,professional}) {
  const [query,setQuery]=useState(''),[offset,setOffset]=useState(0),[local,setLocal]=useState(0);
  const approved=!professional || professional.status==='approved';
  const resource=useResource(approved?'/interviewer-opportunities?'+new URLSearchParams({q:query,offset:String(offset)}):null,revision+':'+local);
  const changed=result=>{setLocal(value=>value+1);onRefresh?.(result);};
  return <>
    <section className="recruit-panel"><h2>Interviewer opportunities</h2>
      <p>Find approved companies looking for interviewers. Applying shares your professional profile and application note. Candidate records are shared only through separately authorized interview assignments.</p>
      {!approved?<p>Complete platform interviewer verification before applying for work.</p>:<>
        <form className="recruit-inline-actions" aria-label="Search interviewer opportunities" onSubmit={event=>{event.preventDefault();setQuery(text(new FormData(event.currentTarget),'work_search'));setOffset(0);}}>
          <Field label="Search company, domain or expertise" name="work_search" type="search" maxLength={120} required={false}/><button className="text-action" type="submit">Find opportunities</button>
        </form><ResourceStatus resource={resource}/>
        {resource.data && !resource.data.items.length && <p>No matching interviewer requests yet. Try another search or check back when companies publish work.</p>}
        {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}><OpportunitySummary opportunity={row}/>
          {row.my_application && <p>Your application: {statusLabel(row.my_application.status)}</p>}
          {row.matches_requirements===false && <p className="recruit-help">Your current verified profile does not match all required expertise or experience for this request.</p>}
          {row.matches_requirements!==false && (!row.my_application || row.my_application.status==='withdrawn') && <details className="recruit-disclosure"><summary>Apply for this work</summary>
            <Form button="Submit work application" submit={form=>request('/interviewer-opportunities/'+row._id+'/applications',{
              note:text(form,'note'),conflict_clear:form.has('conflict'),share_consent:form.has('share'),version:row.my_application?.version ?? null,
            })} onDone={changed}>
              <Field label="Relevant interviewing experience"><textarea required name="note" minLength={20} maxLength={2000} rows={3}/></Field>
              <label className="recruit-checkbox"><input name="conflict" type="checkbox" required/>I am independent of this company and have no conflict of interest.</label>
              <label className="recruit-checkbox"><input name="share" type="checkbox" required/>Share my professional profile and this application note with this company’s authorized team.</label>
              <p className="recruit-help">Your verified expertise must include {row.domain} and {row.expertise?.join(', ')}; this request requires at least {row.min_experience_years} years of relevant experience.</p>
            </Form>
          </details>}
        </article>)}
        <Pages resource={resource} offset={offset} setOffset={setOffset} label="Interviewer opportunity pages"/>
      </>}
    </section>
    <MyApplications revision={revision+':'+local} onDone={changed}/>
  </>;
}
