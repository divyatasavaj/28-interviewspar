import {useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {parseCandidatesCsv} from '../../utils/recruitmentCsv';
import {OwnershipHandover} from './ReleaseTools';
import AuditTrail from './AuditTrail';
import {Field,Form,InvitationLink,ResourceStatus} from './shared';
import OrganizationApproval from './OrganizationApproval';
import OrganizationPartners from './Partners';
import CompanyInterviewerOpportunities,{EvaluationRubric} from './InterviewerOpportunities';
import CollegeStudents from './CollegeStudents';
import {dateLabel,names,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {BookingTable,BookingFilters,BookingPagination} from './BookingList';
import {useBookingList} from './useBookingList';
import '../../styles/role-flow.css';
export {BookingTable} from './BookingList';

function OrganizationFields({organization,defaultKind='company',fixedKind}) {
  return <>
    <div className="recruit-fields">
      <Field label="Organization name" name="name" minLength={2} maxLength={160} defaultValue={organization?.name}/>
      {!organization && (fixedKind?<><input type="hidden" name="kind" value={fixedKind}/><p className="recruit-help">Organization type: {fixedKind==='college'?'College / placement team':'Hiring company'}</p></>:<Field label="Organization type"><select name="kind" defaultValue={defaultKind}><option value="company">Hiring company</option><option value="college">College / placement team</option></select></Field>)}
      <Field label="Website (HTTPS)" name="website" type="url" required={false} maxLength={300} defaultValue={organization?.website}/>
    </div>
    <details className="recruit-disclosure"><summary>Billing & tax details (optional)</summary><div className="recruit-fields">
      <Field label="Legal billing name (optional)" name="legal_name" required={false} maxLength={200} defaultValue={organization?.legal_name}/>
      <Field label="GSTIN, if applicable" name="gstin" required={false} maxLength={15} defaultValue={organization?.gstin}/>
      <Field label="State code (optional)" name="state_code" required={false} maxLength={10} defaultValue={organization?.state_code}/>
    </div>
    <Field label="Billing address (optional)"><textarea name="address" maxLength={1000} rows={2} defaultValue={organization?.address}/></Field>
    </details>
  </>;
}

function organizationValues(form,organization) {
  return {
      name:text(form,'name'),kind:organization?.kind || text(form,'kind'),website:text(form,'website'),
      legal_name:text(form,'legal_name'),address:text(form,'address'),gstin:text(form,'gstin'),state_code:text(form,'state_code'),
  };
}

export function OrganizationCreator({onCreated,defaultKind='company',initiallyOpen=false,fixedKind}) {
  const kind=['company','college'].includes(fixedKind)?fixedKind:null;
  const label=kind?`Submit ${kind} application`:'Create organization';
  return <details className="recruit-panel recruit-disclosure" open={initiallyOpen}>
    <summary>{kind?`${kind==='college'?'College':'Company'} details`:'Create an organization'}</summary>
    <Form submit={form=>request('/organizations',{...organizationValues(form),...(kind?{kind,registration_application:true,review_message:text(form,'review_message')}:{})})} onDone={onCreated} button={label}>
      <OrganizationFields defaultKind={defaultKind} fixedKind={kind}/>
      {kind && <Field label="Tell us about your organization"><textarea name="review_message" required minLength={20} maxLength={2000} rows={3} placeholder="Describe your organization, your role and how our team can confirm your connection."/></Field>}
    </Form>
  </details>;
}

function OrganizationProfile({organization,onRefresh}) {
  if(!['owner','admin'].includes(organization.access))return null;
  return <details className="recruit-panel recruit-disclosure"><summary>Organization and billing details</summary>
    <Form key={organization.version} submit={form=>request('/organizations/'+organization._id,{
      ...organizationValues(form,organization),version:organization.version,
    },'PUT')} onDone={onRefresh} button="Save organization details">
      <OrganizationFields organization={organization}/>
      <p className="recruit-help">Changes apply to future quotations. Changes to a verified profile require another organization review.</p>
    </Form>
  </details>;
}

function Team({organization,onRefresh}) {
  const [link,setLink]=useState(null);
  if(!['owner','admin'].includes(organization.access))return null;
  return <details className="recruit-panel recruit-disclosure">
    <summary>Team access</summary>
    <ul className="recruit-list">{organization.members.map(member=><li key={member.user_id}>
      <div><strong>{member.name}</strong><small>{member.email} · {member.role}</small></div>
      {member.role!=='owner' && <Form submit={()=>request('/organizations/'+organization._id+'/members/'+member.user_id,undefined,'DELETE')} onDone={onRefresh} button="Remove access"/>}
    </li>)}</ul>
    <Form title="Invite a teammate" submit={form=>request('/organizations/'+organization._id+'/team-invitations',{
      email:text(form,'email'),role:text(form,'role'),
    })} onDone={result=>{setLink(result);onRefresh();}} button="Create team invitation">
      <div className="recruit-fields"><Field label="Work email" name="email" type="email"/>
      <Field label="Permission"><select name="role"><option value="recruiter">Recruiter — manage interviews</option><option value="viewer">Viewer — read only</option></select></Field></div>
      <p className="recruit-help">Only the verified recipient can accept. Owners retain team management and quotation approval.</p>
    </Form>
    <InvitationLink result={link}/>
  </details>;
}

function PendingInvitations({organization,onRefresh}) {
  const [link,setLink]=useState(null);
  if(!organization.pending_invitations?.length)return null;
  return <details className="recruit-panel recruit-disclosure">
    <summary>Pending invitations ({organization.pending_invitations.length})</summary>
    <ul className="recruit-list">{organization.pending_invitations.map(invitation=><li key={invitation._id}>
      <div><strong>{invitation.email}</strong><small>{invitation.kind} · Expires {dateLabel(invitation.expires_at)}</small></div>
      <div className="recruit-inline-actions">
        <Form submit={()=>request('/invitations/'+invitation._id+'/renew',{})} onDone={result=>{setLink(result);onRefresh();}} button="Renew / copy link"/>
        <Form submit={()=>request('/invitations/'+invitation._id+'/send',{})} button="Send email"/>
      </div>
    </li>)}</ul>
    <InvitationLink result={link}/>
  </details>;
}

function CriteriaFields({criteria=[]}) {
  const [rows,setRows]=useState(()=>criteria.length?criteria:[{id:crypto.randomUUID()}]);
  return <section className="recruit-criteria"><h3>Evaluation scorecard for interviewers</h3>
    <p>Tell the interviewer exactly what to assess: name each job-related skill, set its maximum score and describe the evidence you expect. This scorecard is shared in your work posting and used in the candidate evaluation.</p>
    {rows.map((row,index)=><section className="recruit-rating" key={row.id}>
      <input type="hidden" name="criterion_id" value={row.id}/>
      <div className="recruit-fields">
        <Field label={'Criterion '+(index+1)+' · name'} name="criterion_label" maxLength={120} minLength={2} defaultValue={row.label} placeholder="e.g. API reasoning"/>
        <Field label="Maximum score" name="criterion_max" type="number" min={1} max={100} step={1} defaultValue={row.max_score}/>
      </div>
      <Field label="What evidence should support this rating?"><textarea name="criterion_guidance" required minLength={5} maxLength={1000} rows={2} defaultValue={row.guidance} placeholder="e.g. Explain retry behavior and support the approach with an example."/></Field>
      {rows.length>1 && <button type="button" className="text-action" onClick={()=>setRows(current=>current.filter(item=>item.id!==row.id))}>Remove criterion {index+1}</button>}
    </section>)}
    {rows.length<12 && <button type="button" className="text-action" onClick={()=>setRows(current=>[...current,{id:crypto.randomUUID()}])}>Add evaluation criterion</button>}
  </section>;
}

function OpeningForm({orgId,onRefresh,job,templates=[],initiallyOpen=false}) {
  const [templateId,setTemplateId]=useState('');
  const preset=job || templates.find(item=>item._id===templateId)?.opening;
  return <details className="recruit-panel recruit-disclosure" open={initiallyOpen}>
    <summary>{job?'Edit opening for future invitations':'Create a hiring opening'}</summary>
    {!job && !!templates.length && <Field label="Start with a saved template"><select value={templateId} onChange={event=>setTemplateId(event.target.value)}>
      <option value="">Start from a blank opening</option>{templates.map(item=><option value={item._id} key={item._id}>{item.name}</option>)}
    </select></Field>}
    {!job && <p className="recruit-help">Describe the role and the skills your interviewer should assess. Use a saved template to save time.</p>}
    <Form key={job?job._id+':'+job.version:templateId} submit={form=>{
      const labels=form.getAll('criterion_label'),maxima=form.getAll('criterion_max'),guidance=form.getAll('criterion_guidance');
      const criteria=form.getAll('criterion_id').map((id,index)=>({id,label:labels[index].trim(),max_score:Number(maxima[index]),guidance:guidance[index].trim()}));
      return request(job?'/openings/'+job._id:'/organizations/'+orgId+'/openings',{
        title:text(form,'title'),domain:text(form,'domain'),experience:text(form,'experience'),
        skills:names(text(form,'skills')),description:text(form,'description'),instructions:text(form,'instructions'),
        criteria,partner_college_ids:job?.partner_college_ids || [],...(job?{version:job.version}:{}),
      },job?'PUT':'POST');
    }} onDone={onRefresh} button={job?'Save opening changes':'Create opening'}>
      <div className="recruit-fields">
        <Field label="Position title" name="title" minLength={2} maxLength={160} defaultValue={preset?.title}/>
        <Field label="Interview domain" name="domain" minLength={2} maxLength={80} placeholder="e.g. Backend" defaultValue={preset?.domain}/>
        <Field label="Experience expectations" name="experience" minLength={2} maxLength={200} defaultValue={preset?.experience}/>
        <Field label="Required skills (comma separated)" name="skills" maxLength={1000} defaultValue={preset?.skills.join(', ')}/>
      </div>
      <Field label="Role and responsibilities"><textarea required name="description" minLength={20} maxLength={10000} rows={4} defaultValue={preset?.description}/></Field>
      <Field label="Interview format and instructions"><textarea name="instructions" maxLength={4000} rows={3} defaultValue={preset?.instructions} placeholder="e.g. 30 minutes: Python/API discussion, one coding task, then questions. Explain every score using observed evidence."/></Field>
      <CriteriaFields criteria={preset?.criteria}/>
      <p className="recruit-help">Define job-related criteria. Each invitation keeps its own copy, so later openings cannot change an agreed rubric.</p>
      <p className="recruit-help">To interview college students, use Partners to connect with a verified college and agree a request for this opening.</p>
    </Form>
  </details>;
}

function TemplateLibrary({organization,resource,offset,setOffset,onRefresh}) {
  return <details className="recruit-panel recruit-disclosure"><summary>Saved role and evaluation templates</summary>
    <p>Only this company can access these starting points. Candidate details, partner access, and interview records are never copied. Choose a saved template in “Create a hiring opening”.</p>
    <ResourceStatus resource={resource}/>
    {resource.data && <>
      {!resource.data.items.length && <p>Save a hiring opening below as your first reusable template.</p>}
      <ul className="recruit-list">{resource.data.items.map(item=><li key={item._id}>
        <div><strong>{item.name}</strong><small>{item.opening.title} · {item.opening.criteria.length} evaluation criteria</small></div>
        {organization.access!=='viewer' && <Form submit={()=>request('/organizations/'+organization._id+'/templates/'+item._id,undefined,'DELETE')} onDone={onRefresh} button="Remove template"/>}
      </li>)}</ul>
      <nav className="recruit-inline-actions" aria-label="Template pages">
        <span>{resource.data.total} saved templates</span>
        <button type="button" className="text-action" disabled={resource.loading || !offset} onClick={()=>setOffset(value=>Math.max(0,value-25))}>Previous templates</button>
        <button type="button" className="text-action" disabled={resource.loading || !resource.data.has_more} onClick={()=>setOffset(value=>value+25)}>Next templates</button>
      </nav>
    </>}
  </details>;
}

function SaveTemplate({organization,job,onRefresh}) {
  return <details className="recruit-disclosure"><summary>Save this role and rubric as a template</summary>
    <Form submit={form=>request('/organizations/'+organization._id+'/templates',{
      name:text(form,'template_name'),opening:{
        title:job.title,domain:job.domain,experience:job.experience,skills:job.skills,
        description:job.description,instructions:job.instructions,criteria:job.criteria,partner_college_ids:[],
      },
    })} onDone={onRefresh} button="Save reusable template">
      <Field label="Template name" name="template_name" minLength={2} maxLength={120} defaultValue={job.title.slice(0,120)}/>
      <p className="recruit-help">Saves role details and evaluation criteria. Existing interviews keep their agreed rubric.</p>
    </Form>
  </details>;
}

function CandidateInvites({job,onRefresh}) {
  const [links,setLinks]=useState([]);
  const [csv,setCsv]=useState('');
  const [fileError,setFileError]=useState('');
  async function loadFile(event){
    const file=event.target.files?.[0];
    if(!file)return;
    setFileError('');
    try{
      if(file.size>256000)throw new Error('CSV must be smaller than 256 KB.');
      setCsv(await file.text());
    }catch(error){setFileError(error.message);}
  }
  const done=result=>{setLinks(result.invitations);onRefresh();};
  return <section className="recruit-panel">
    <h3>Invite candidates · {job.title}</h3>
    {job.status!=='open' ? <p>This opening is closed.</p> : <>
      <Form submit={form=>request('/openings/'+job._id+'/candidates',{candidates:[{
        name:text(form,'name'),email:text(form,'email'),round_label:text(form,'round_label'),
      }]})} onDone={done} button="Invite candidate">
        <div className="recruit-fields">
          <Field label="Candidate name" name="name" maxLength={120}/>
          <Field label="Candidate email" name="email" type="email"/>
          <Field label="Interview round" name="round_label" defaultValue="Technical round" maxLength={100}/>
        </div>
      </Form>
      <details className="recruit-disclosure"><summary>Import candidates from CSV</summary>
        <p>Use name,email headers and an optional round column. Import up to 100 rows. Duplicates are rejected before invitations are created.</p>
        <Field label="CSV file"><input type="file" accept=".csv,text/csv" onChange={loadFile}/></Field>
        {fileError && <p role="alert">{fileError}</p>}
        <Form submit={()=>request('/openings/'+job._id+'/candidates',{candidates:parseCandidatesCsv(csv)})} onDone={done} button="Import and create invitations">
          <Field label="CSV content"><textarea required value={csv} onChange={event=>setCsv(event.target.value)} rows={5} maxLength={256000} placeholder={'name,email,round\nCandidate Name,candidate@example.com,Technical round'}/></Field>
        </Form>
      </details>
    </>}
    {links.map(result=><InvitationLink key={result.id} result={result}/>)}
  </section>;
}

function Comparison({items,job}) {
  const evaluated=items.filter(item=>item.job_id===job?._id && item.evaluation);
  if(!evaluated.length)return null;
  const comparable=evaluated.filter(item=>JSON.stringify(item.job_snapshot.criteria)===JSON.stringify(job.criteria));
  return <details className="recruit-panel recruit-disclosure"><summary>Compare submitted evaluations · {job.title}</summary>
    <p>Compares evaluated candidates on the current interview page only. Search or change pages above to review other candidates. The company makes the final decision.</p>
    {comparable.length<evaluated.length && <p>{evaluated.length-comparable.length} evaluations use an earlier rubric. Open those interviews individually to review their agreed criteria.</p>}
    <div className="recruit-table-wrap" role="region" aria-label="Candidate comparison" tabIndex={0}>
      <table className="recruit-table"><thead><tr><th>Candidate</th>{job.criteria.map(row=><th key={row.id}>{row.label} / {row.max_score}</th>)}<th>Recommendation</th><th>Evidence</th></tr></thead>
        <tbody>{comparable.map(item=><tr key={item._id}><td>{item.candidate_name}</td>
          {job.criteria.map(criterion=><td key={criterion.id}>{item.evaluation.ratings.find(row=>row.criterion_id===criterion.id)?.score ?? 'Not observed'}</td>)}
          <td>{statusLabel(item.evaluation.recommendation)}</td>
          <td><details><summary>Read evidence</summary>{item.evaluation.ratings.map(row=><p key={row.criterion_id}>{row.evidence}</p>)}</details></td>
        </tr>)}</tbody></table>
    </div>
  </details>;
}

export default function Organizations({organization,revision,onRefresh,onOpen}) {
  const [params,setParams]=useSearchParams();
  const section=['work','partners','interviewers','settings'].includes(params.get('section'))?params.get('section'):'work';
  const work=section==='work';
  const company=organization.kind==='company';
  const changeSection=next=>setParams(current=>{const query=new URLSearchParams(current);query.set('section',next);if(next==='interviewers' && job)query.set('opening',job._id);['status','q','offset','sort'].forEach(key=>query.delete(key));return query;});
  const [openingPage,setOpeningPage]=useState({offset:0,q:'',status:'all'});
  const jobs=useResource(work && company?'/organizations/'+organization._id+'/openings?'+new URLSearchParams({...openingPage,limit:'25'}):null,revision);
  const {resource:bookings,filters,setFilters}=useBookingList(work && company?'/organizations/'+organization._id+'/bookings':null,revision);
  const [templateOffset,setTemplateOffset]=useState(0);
  const templates=useResource(work && company?'/organizations/'+organization._id+'/templates?offset='+templateOffset:null,revision);
  const jobId=params.get('opening') || '';
  const setJobId=id=>setParams(current=>{const query=new URLSearchParams(current);query.set('opening',id);return query;});
  const writable=organization.access!=='viewer' && organization.verification==='approved';
  const job=jobs.data?.items.find(item=>item._id===jobId) || jobs.data?.items[0];
  const items=bookings.data?.items || [];
  const stage=['roles','invite','interviews'].includes(params.get('stage'))?params.get('stage'):(jobs.data && !jobs.data.items.length?'roles':'interviews');
  const changeStage=next=>setParams(current=>{const query=new URLSearchParams(current);query.set('section','work');query.set('stage',next);['status','q','offset','sort'].forEach(key=>query.delete(key));return query;});
  const createdOpening=result=>{
    setOpeningPage({offset:0,q:'',status:'all'});
    setParams(current=>{const query=new URLSearchParams(current);query.set('opening',result._id);query.set('stage','invite');['status','q','offset','sort'].forEach(key=>query.delete(key));return query;});
    onRefresh(result);
  };
  return <>
    <header className="recruit-org-heading"><h2>{organization.name}</h2><p>{company?'Company workspace':'College placements'} · {statusLabel(organization.access)} · {organization.verification==='approved'?'Verified organization':statusLabel(organization.verification)}</p></header>
    <nav className="page-tabs" aria-label="Organization workflow">{[['work',company?'Hiring':'Students'],['partners','Partners'],...(company?[['interviewers','Interviewer postings']]:[]),['settings','Settings & team']].map(([key,label])=><button key={key} type="button" aria-current={section===key?'page':undefined} onClick={()=>changeSection(key)}>{label}</button>)}</nav>
    {work && organization.verification!=='approved' && <OrganizationApproval organization={organization} onRefresh={onRefresh}/>}
    {section==='partners' && <OrganizationPartners organization={organization} revision={revision} onRefresh={onRefresh}/>}
    {section==='interviewers' && company && <CompanyInterviewerOpportunities organization={organization} revision={revision} onRefresh={onRefresh}/>}
    {work && (!company ? <CollegeStudents organization={organization} revision={revision} onRefresh={onRefresh} onOpen={onOpen}/> : <>
      <nav className="role-flow-stages" aria-label="Hiring steps">{[['roles','1','Choose a role','Define the work and skills'],['invite','2','Invite candidates','Directly or through a college'],['interviews','3','Interview & decide','Book, review and release feedback']].map(([key,number,label,help])=><button type="button" key={key} aria-current={stage===key?'step':undefined} onClick={()=>changeStage(key)}><span className="role-flow-number">{number}</span><span><strong>{label}</strong><small>{help}</small></span></button>)}</nav>
      <ResourceStatus resource={jobs}/>
      {stage!=='interviews' && !!jobs.data?.items.length && <section className="recruit-panel role-flow-role-picker">
        <Field label="Working on role"><select value={job?._id || ''} onChange={event=>setJobId(event.target.value)}>{jobs.data.items.map(item=><option key={item._id} value={item._id}>{item.title} · {statusLabel(item.status)}</option>)}</select></Field>
        <details className="recruit-disclosure"><summary>Find another role · {jobs.data.total} total</summary>
          <form className="recruit-inline-actions" aria-label="Search openings" onSubmit={event=>{event.preventDefault();const q=new FormData(event.currentTarget).get('opening_search').trim();setOpeningPage(value=>({...value,q,offset:0}));}}>
            <Field label="Search opening title" name="opening_search" type="search" required={false} maxLength={120}/><button className="text-action" type="submit" disabled={jobs.loading}>Search openings</button>
          </form>
          <Field label="Opening status"><select value={openingPage.status} onChange={event=>setOpeningPage(value=>({...value,status:event.target.value,offset:0}))}><option value="all">All openings</option><option value="open">Open</option><option value="closed">Closed</option></select></Field>
          <nav className="recruit-inline-actions" aria-label="Opening pages"><button type="button" className="text-action" disabled={jobs.loading || !openingPage.offset} onClick={()=>setOpeningPage(value=>({...value,offset:Math.max(0,value.offset-25)}))}>Previous openings</button><button type="button" className="text-action" disabled={jobs.loading || !jobs.data.has_more} onClick={()=>setOpeningPage(value=>({...value,offset:value.offset+25}))}>Next openings</button></nav>
        </details>
      </section>}
      {jobs.data && !jobs.data.items.length && <div className="role-flow-next"><div><strong>{openingPage.q || openingPage.status!=='all'?'No roles match this search':'Create your first hiring role'}</strong><p>{openingPage.q || openingPage.status!=='all'?'Clear the search to see your roles.':'Add the role once, then invite candidates to it.'}</p></div>{(openingPage.q || openingPage.status!=='all') && <button type="button" className="text-action" onClick={()=>setOpeningPage({offset:0,q:'',status:'all'})}>Show all roles</button>}{stage!=='roles' && <button type="button" className="text-action" onClick={()=>changeStage('roles')}>Create role</button>}</div>}
      {stage==='roles' && <>
        {writable && <OpeningForm orgId={organization._id} templates={templates.data?.items || []} onRefresh={createdOpening} initiallyOpen={!jobs.data?.items.length}/>}
        {job && <section className="recruit-panel"><h3>{job.title}</h3><p>{job.description}</p><p className="recruit-help">{job.domain} · {job.experience} · {job.skills.join(', ')}</p><EvaluationRubric criteria={job.criteria} instructions={job.instructions}/><div className="recruit-inline-actions"><button type="button" className="spar-button primary" onClick={()=>changeSection('interviewers')}>Post interview work</button><button type="button" className="text-action" onClick={()=>changeStage('invite')}>Invite candidates</button></div></section>}
        {job && writable && <details className="recruit-panel recruit-disclosure"><summary>Edit role and evaluation scorecard</summary>
          {job.status==='open' && <OpeningForm key={job._id+':'+job.version} orgId={organization._id} job={job} onRefresh={onRefresh}/>}
          <SaveTemplate key={job._id+':'+job.version} organization={organization} job={job} onRefresh={onRefresh}/>
          {job.status==='open' && <Form submit={()=>request('/openings/'+job._id+'/close',{version:job.version})} onDone={onRefresh} button="Close opening"/>}
        </details>}
        <TemplateLibrary organization={organization} resource={templates} offset={templateOffset} setOffset={setTemplateOffset} onRefresh={onRefresh}/>
      </>}
      {stage==='invite' && job && <>
        {writable && <CandidateInvites key={job._id} job={job} onRefresh={onRefresh}/>}
        <div className="role-flow-next"><div><strong>Hiring from a college?</strong><p>Connect with a college and agree on this role. The college can then refer eligible students.</p></div><button type="button" className="text-action" onClick={()=>changeSection('partners')}>Find college partners</button></div>
        <div className="role-flow-next"><div><strong>Invitations sent?</strong><p>Candidates accept and share availability. Open their interview to assign an interviewer and book a shared time.</p></div><button type="button" className="spar-button primary" onClick={()=>changeStage('interviews')}>View candidate interviews</button></div>
        <PendingInvitations organization={organization} onRefresh={onRefresh}/>
      </>}
      {stage==='interviews' && <>
        <section className="recruit-panel"><div className="role-flow-panel-heading"><div><h3>All candidate interviews</h3><p className="recruit-help">Search by candidate or role. Use each candidate's action to book, review or make a decision.</p></div>{writable && <button type="button" className="text-action" onClick={()=>changeStage('invite')}>Invite candidates</button>}</div><ResourceStatus resource={bookings}/>
          <BookingFilters filters={filters} setFilters={setFilters} loading={bookings.loading}/>
          {bookings.data && <BookingTable items={items} onOpen={onOpen}/>}
          <BookingPagination resource={bookings} filters={filters} setFilters={setFilters}/>
        </section>
        <Comparison job={job} items={items}/>
      </>}
    </>)}
    {section==='settings' && <>
      <OrganizationApproval organization={organization} onRefresh={onRefresh}/>
      <OrganizationProfile organization={organization} onRefresh={onRefresh}/>
      <Team organization={organization} onRefresh={onRefresh}/>
      <PendingInvitations organization={organization} onRefresh={onRefresh}/>
      <OwnershipHandover organization={organization} revision={revision} onRefresh={onRefresh}/>
      <AuditTrail orgId={organization._id} revision={revision}/>
    </>}
  </>;
}
