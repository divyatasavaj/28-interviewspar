import {useState} from 'react';
import {Link,useSearchParams} from 'react-router-dom';
import {Field,Form,ResourceStatus,SimpleAction} from './shared';
import {useResource} from './useRecruitmentResource';
import {amountToMinor,money,names,request,statusLabel,text} from '../../utils/recruitment';

function Pages({resource,offset,setOffset,label}) {
  return resource.data && <nav className="recruit-inline-actions" aria-label={label}>
    <span>{resource.data.total} results</span>
    <button type="button" className="text-action" disabled={resource.loading || !offset} onClick={()=>setOffset(value=>Math.max(0,value-20))}>Previous</button>
    <button type="button" className="text-action" disabled={resource.loading || !resource.data.has_more} onClick={()=>setOffset(value=>value+20)}>Next</button>
  </nav>;
}

export function EvaluationRubric({criteria=[],instructions='',heading='How candidates will be evaluated'}) {
  if(!criteria.length)return <p className="recruit-help">Evaluation criteria are missing. Add a scorecard to the hiring role before publishing this work.</p>;
  return <section className="recruit-criteria" aria-label="Company evaluation scorecard"><h4>{heading}</h4>
    {instructions && <p>{instructions}</p>}
    <p className="recruit-help">Use these skill scores and record supporting evidence. Mark a skill not observed when it was not assessed.</p>
    <div className="recruit-table-wrap"><table className="recruit-table"><thead><tr><th>Skill to assess</th><th>Maximum score</th><th>Evidence the company expects</th></tr></thead>
      <tbody>{criteria.map(row=><tr key={row.id}><td><strong>{row.label}</strong></td><td>{row.max_score}</td><td>{row.guidance}</td></tr>)}</tbody></table></div>
  </section>;
}

export function OpportunityFields({opening}) {
  const [volume,setVolume]=useState(''),[fee,setFee]=useState('');
  let total=null;
  try{const count=Number(volume),amount=amountToMinor(fee);if(Number.isSafeInteger(count) && count>0 && count<=10000 && Number.isSafeInteger(count*amount))total=count*amount;}catch{/* Incomplete inputs have no budget preview. */}
  return <>
    <div className="recruit-fields">
      <Field label="Work posting title" name="title" minLength={3} maxLength={160} placeholder="e.g. Interview 20 junior backend candidates"/>
      <Field label="Interview domain from the hiring role" name="domain" minLength={2} maxLength={80} value={opening?.domain || ''} readOnly/>
      <Field label="Required verified expertise (comma separated)" name="expertise" maxLength={1600} placeholder="e.g. Backend" defaultValue={opening?.domain}/>
      <Field label="Minimum relevant experience (years)" name="experience" type="number" min={0} max={60} step={1}/>
      <Field label="Number of candidate interviews" name="volume" type="number" min={1} max={10000} step={1} value={volume} onChange={event=>setVolume(event.target.value)}/>
      <Field label="Offered compensation per interview (INR)" name="fee" type="number" min="0.01" max="1000000" step="0.01" value={fee} onChange={event=>setFee(event.target.value)} placeholder="e.g. 500"/>
    </div>
    <p role="status"><strong>Total offered compensation: {total===null?'enter the count and rate':money(total)}</strong>{total!==null && <> for {volume} interviews</>}</p>
    <Field label="Work expectations"><textarea name="description" required minLength={30} maxLength={4000} rows={4} placeholder="Describe the interview format, expected duration and feedback requirements. Keep candidate details private."/></Field>
  </>;
}

function CreateRequest({organization,onDone}) {
  const [params]=useSearchParams();
  const [search,setSearch]=useState(''),[offset,setOffset]=useState(0),[openingId,setOpeningId]=useState(params.get('opening') || '');
  const openings=useResource('/organizations/'+organization._id+'/openings?'+new URLSearchParams({status:'open',q:search,offset:String(offset),limit:'20'}));
  return <>
    <p>Choose the hiring role, candidate count and offered pay. Verified interviewers see this posting and its scorecard, then apply. Accept one application to allocate the work.</p>
    <form className="recruit-inline-actions" aria-label="Find a hiring role" onSubmit={event=>{
      event.preventDefault();setSearch(text(new FormData(event.currentTarget),'role_search'));setOffset(0);setOpeningId('');
    }}><Field label="Find a hiring role" name="role_search" type="search" required={false} maxLength={120}/><button className="text-action" type="submit">Find role</button></form>
    <ResourceStatus resource={openings}/><Pages resource={openings} offset={offset} setOffset={value=>{setOffset(value);setOpeningId('');}} label="Hiring role pages"/>
    <Form button="Publish interview work" submit={form=>request('/organizations/'+organization._id+'/interviewer-opportunities',{
      title:text(form,'title'),domain:text(form,'domain'),expertise:names(text(form,'expertise')),
      min_experience_years:Number(text(form,'experience')),planned_interviews:Number(text(form,'volume')),
      description:text(form,'description'),opening_id:openingId,fee_per_interview_minor:amountToMinor(text(form,'fee')),
    })} onDone={onDone}>
      <Field label="Hiring role and evaluation scorecard"><select required value={openingId} onChange={event=>setOpeningId(event.target.value)}>
        <option value="">Choose a role</option>{openings.data?.items.map(row=><option key={row._id} value={row._id}>{row.title} · {row.domain}</option>)}
      </select></Field>
      <OpportunityFields key={openingId} opening={openings.data?.items.find(row=>row._id===openingId)}/>
      {openingId && <EvaluationRubric criteria={openings.data?.items.find(row=>row._id===openingId)?.criteria} instructions={openings.data?.items.find(row=>row._id===openingId)?.instructions} heading="Scorecard shared with every applicant"/>}
      <p className="recruit-help">To change this scorecard, edit the hiring role before publishing. The posting keeps an agreed copy. These are gross compensation amounts; the company quotation may include applicable charges and taxes. Financial test mode: no real money moves.</p>
      <Link className="text-action" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'work',stage:'roles',...(openingId?{opening:openingId}:{})})}>Manage role and scoring criteria</Link>
    </Form>
  </>;
}

export function OpportunitySummary({opportunity}) {
  return <><h3>{opportunity.title}</h3><p>{opportunity.company_name}{opportunity.company_verified && ' · Platform approved'}</p>
    <p>{opportunity.domain} · {opportunity.min_experience_years}+ years · {opportunity.planned_interviews} candidate interviews · {statusLabel(opportunity.status)}</p>
    {opportunity.terms_complete ? <p><strong>{money(opportunity.fee_per_interview_minor,opportunity.currency,opportunity.currency_decimals)} per interview · {money(opportunity.total_fee_minor,opportunity.currency,opportunity.currency_decimals)} total offered compensation</strong></p> : <p className="recruit-help">This older posting has no agreed compensation or scorecard. The company must close it and publish a complete posting before accepting applications.</p>}
    <p>{opportunity.expertise?.join(', ')}</p><p>{opportunity.description}</p>
    {opportunity.opening_title && <p>Hiring role: {opportunity.opening_title}</p>}
    {opportunity.terms_complete && <details className="recruit-disclosure"><summary>Evaluation criteria and interview instructions</summary><EvaluationRubric criteria={opportunity.evaluation_criteria} instructions={opportunity.evaluation_instructions}/></details>}
    {opportunity.status==='allocated' && <div className="role-flow-next"><div><strong>Work allocated to {opportunity.allocated_interviewer_name}</strong><p>{opportunity.booked_interviews || 0} of {opportunity.planned_interviews} candidate interviews booked. Accepted compensation and scorecard stay attached to this work.</p></div></div>}
    {opportunity.terms_complete && <p className="recruit-help">Gross compensation before configured deductions. Completed interviews determine earnings. Financial test mode · No real payments or payouts.</p>}</>;
}

function Applicants({opportunity,writable,canAccept,revision,onDone}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource('/interviewer-opportunities/'+opportunity._id+'/applications?offset='+offset,revision);
  return <section className="recruit-panel"><h3>Applicants · {opportunity.title}</h3>
    <p>Accept one applicant to allocate this posting's interview count, offered compensation and scorecard to them. Candidate meetings are scheduled afterward with that interviewer.</p>
    <ResourceStatus resource={resource}/>
    {resource.data && !resource.data.items.length && <p>No applications yet. Verified interviewers can find this request in their Opportunities section.</p>}
    {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}>
      <h4>{row.professional?.name}</h4><p>{row.professional?.headline} · {statusLabel(row.status)}</p>
      <p>{row.professional?.experience_years} years · {row.professional?.expertise?.join(', ')}</p>
      {row.professional?.professional_url && <a className="text-action" href={row.professional.professional_url} target="_blank" rel="noopener noreferrer">Professional profile</a>}
      <p>{row.note}</p>
      {!row.currently_eligible && <p className="recruit-help">This applicant is not currently eligible. Verification, relevant expertise and independence are checked again before booking.</p>}
      {writable && ['applied','shortlisted'].includes(row.status) && <div className="recruit-inline-actions">
        {canAccept && row.currently_eligible && opportunity.status==='open' && opportunity.terms_complete && <SimpleAction path={'/interviewer-applications/'+row._id+'/actions'} body={{version:row.version,action:'accept'}} label="Accept & allocate work" onDone={onDone}/>}
        {!canAccept && opportunity.status==='open' && <p className="recruit-help">The company owner accepts the offered compensation and allocates the work.</p>}
        <SimpleAction path={'/interviewer-applications/'+row._id+'/actions'} body={{version:row.version,action:'decline'}} label="Decline application" onDone={onDone}/>
      </div>}
    </article>)}
    <Pages resource={resource} offset={offset} setOffset={setOffset} label="Interviewer applicant pages"/>
  </section>;
}

export default function CompanyInterviewerOpportunities({organization,revision=0,onRefresh}) {
  const [local,setLocal]=useState(0),[offset,setOffset]=useState(0),[selected,setSelected]=useState(''),[creating,setCreating]=useState(false);
  const resource=useResource(organization.verification==='approved'?'/organizations/'+organization._id+'/interviewer-opportunities?offset='+offset:null,revision+':'+local);
  const writable=['owner','recruiter','admin'].includes(organization.access);
  const opportunity=resource.data?.items.find(row=>row._id===selected);
  const changed=result=>{setLocal(value=>value+1);onRefresh?.(result);};
  return <section className="recruit-panel"><h2>Recruit interviewers</h2>
    <p>Post count, pay and scorecard → Interviewers apply → Accept an applicant → Schedule their interviews.</p>
    {organization.verification!=='approved'?<p>Submit your organization for platform approval before publishing interviewer work.</p>:<>
      {writable && <details className="recruit-disclosure" onToggle={event=>setCreating(event.currentTarget.open)}><summary>Post interview work</summary>{creating && <CreateRequest organization={organization} onDone={result=>{changed(result);setOffset(0);setSelected(result._id);}}/>}</details>}
      <ResourceStatus resource={resource}/>
      {resource.data && !resource.data.items.length && <p>No interviewer requests yet. Create one to invite applications from verified professionals.</p>}
      {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}><OpportunitySummary opportunity={row}/>
        <div className="recruit-inline-actions"><button type="button" className="text-action" aria-expanded={selected===row._id} onClick={()=>setSelected(value=>value===row._id?'':row._id)}>{selected===row._id?'Hide applicants':'View applicants'}</button>
        {writable && row.status!=='allocated' && <SimpleAction path={'/interviewer-opportunities/'+row._id+'/status'} body={{version:row.version,status:row.status==='open'?'closed':'open'}} label={row.status==='open'?'Close request':'Reopen request'} onDone={changed}/>}</div>
        {row.status==='allocated' && <Link className="spar-button secondary" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'work',stage:'interviews',opening:row.opening_id,allocation:row._id})}>Schedule allocated interviews</Link>}
      </article>)}
      <Pages resource={resource} offset={offset} setOffset={value=>{setOffset(value);setSelected('');}} label="Interviewer request pages"/>
      {opportunity && <Applicants key={opportunity._id} opportunity={opportunity} writable={writable} canAccept={organization.access==='owner'} revision={revision+':'+local} onDone={changed}/>}
    </>}
  </section>;
}

function MyApplications({revision,onDone}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource('/interviewer-applications/mine?offset='+offset,revision);
  return <section className="recruit-panel"><h2>My work applications</h2><ResourceStatus resource={resource}/>
    {resource.data && !resource.data.items.length && <p>Your applications and company responses will appear here.</p>}
    {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}><h3>{row.opportunity_title}</h3><p>{row.company_name} · {statusLabel(row.status)}</p>
      {row.status==='accepted' && <><p><strong>This work is allocated to you.</strong> The company will schedule candidate meetings within your availability. Review each appointment offer in My interviews.</p>{row.allocation_snapshot && <><p>{row.allocation_snapshot.planned_interviews} interviews · {money(row.allocation_snapshot.fee_per_interview_minor,row.allocation_snapshot.currency,row.allocation_snapshot.currency_decimals)} each · {money(row.allocation_snapshot.total_fee_minor,row.allocation_snapshot.currency,row.allocation_snapshot.currency_decimals)} total offered gross compensation. Completed work and configured deductions determine earnings.</p><details className="recruit-disclosure"><summary>Your agreed evaluation scorecard</summary><EvaluationRubric criteria={row.allocation_snapshot.evaluation_criteria} instructions={row.allocation_snapshot.evaluation_instructions}/></details></>}<Link className="text-action" to="/recruitment?view=professional&section=assignments">Open my scheduled interviews</Link></>}
      {row.status==='shortlisted' && <p>This is an older shortlist. The company must publish complete work terms and accept an application to allocate work.</p>}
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
      <p>Review the candidate count, offered compensation and company scorecard. Apply for suitable work; the company accepts one applicant and allocates the posting to them.</p>
      {!approved?<p>Complete platform interviewer verification before applying for work.</p>:<>
        <form className="recruit-inline-actions" aria-label="Search interviewer opportunities" onSubmit={event=>{event.preventDefault();setQuery(text(new FormData(event.currentTarget),'work_search'));setOffset(0);}}>
          <Field label="Search company, domain or expertise" name="work_search" type="search" maxLength={120} required={false}/><button className="text-action" type="submit">Find opportunities</button>
        </form><ResourceStatus resource={resource}/>
        {resource.data && !resource.data.items.length && <p>No matching interviewer requests yet. Try another search or check back when companies publish work.</p>}
        {resource.data?.items.map(row=><article className="recruit-disclosure" key={row._id}><OpportunitySummary opportunity={row}/>
          {row.my_application && <p>Your application: {statusLabel(row.my_application.status)}</p>}
          {row.matches_requirements===false && <p className="recruit-help">Your current verified profile does not match all required expertise or experience for this request.</p>}
          {row.terms_complete && row.matches_requirements!==false && (!row.my_application || row.my_application.status==='withdrawn') && <details className="recruit-disclosure"><summary>Apply for this work</summary>
            <Form button="Submit work application" submit={form=>request('/interviewer-opportunities/'+row._id+'/applications',{
              note:text(form,'note'),conflict_clear:form.has('conflict'),share_consent:form.has('share'),version:row.my_application?.version ?? null,
              accept_terms:form.has('terms'),opportunity_version:row.version,
            })} onDone={changed}>
              <Field label="Relevant interviewing experience"><textarea required name="note" minLength={20} maxLength={2000} rows={3}/></Field>
              <label className="recruit-checkbox"><input name="conflict" type="checkbox" required/>I am independent of this company and have no conflict of interest.</label>
              <label className="recruit-checkbox"><input name="share" type="checkbox" required/>Share my professional profile and this application note with this company’s authorized team.</label>
              <label className="recruit-checkbox"><input name="terms" type="checkbox" required/>I accept the stated interview count, offered compensation and evaluation scorecard. This is a test-only financial workflow.</label>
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
