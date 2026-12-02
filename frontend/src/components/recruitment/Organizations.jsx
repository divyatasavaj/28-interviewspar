import {useState} from 'react';
import {parseCandidatesCsv} from '../../utils/recruitmentCsv';
import AuditTrail from './AuditTrail';
import {Field,Form,InvitationLink,Note,ResourceStatus} from './shared';
import {dateLabel,names,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {BookingTable,BookingFilters,BookingPagination} from './BookingList';
import {useBookingList} from './useBookingList';
export {BookingTable} from './BookingList';

function OrganizationFields({organization}) {
  return <>
    <div className="recruit-fields">
      <Field label="Organization name" name="name" minLength={2} maxLength={160} defaultValue={organization?.name}/>
      {!organization && <Field label="Organization type"><select name="kind"><option value="company">Hiring company</option><option value="college">College / placement team</option></select></Field>}
      <Field label="Website (HTTPS)" name="website" type="url" required={false} maxLength={300} defaultValue={organization?.website}/>
      <Field label="Legal billing name (optional)" name="legal_name" required={false} maxLength={200} defaultValue={organization?.legal_name}/>
      <Field label="GSTIN, if applicable" name="gstin" required={false} maxLength={15} defaultValue={organization?.gstin}/>
      <Field label="State code (optional)" name="state_code" required={false} maxLength={10} defaultValue={organization?.state_code}/>
    </div>
    <Field label="Billing address (optional)"><textarea name="address" maxLength={1000} rows={2} defaultValue={organization?.address}/></Field>
  </>;
}

function organizationValues(form,organization) {
  return {
      name:text(form,'name'),kind:organization?.kind || text(form,'kind'),website:text(form,'website'),
      legal_name:text(form,'legal_name'),address:text(form,'address'),gstin:text(form,'gstin'),state_code:text(form,'state_code'),
  };
}

export function OrganizationCreator({onCreated}) {
  return <details className="recruit-panel recruit-disclosure">
    <summary>Create an organization</summary>
    <Form submit={form=>request('/organizations',organizationValues(form))} onDone={onCreated} button="Create organization">
      <OrganizationFields/>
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
  return <section className="recruit-criteria"><h3>Evaluation criteria</h3>
    <p>Choose the skills to observe, the score scale, and the evidence the interviewer should collect.</p>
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

function OpeningForm({orgId,colleges,onRefresh,job,templates=[]}) {
  const [templateId,setTemplateId]=useState('');
  const preset=job || templates.find(item=>item._id===templateId)?.opening;
  return <details className="recruit-panel recruit-disclosure">
    <summary>{job?'Edit opening for future invitations':'Create a hiring opening'}</summary>
    {!job && !!templates.length && <Field label="Start with a saved template"><select value={templateId} onChange={event=>setTemplateId(event.target.value)}>
      <option value="">Start from a blank opening</option>{templates.map(item=><option value={item._id} key={item._id}>{item.name}</option>)}
    </select></Field>}
    {!job && <p className="recruit-help">Create role → Invite candidates → Book → Review → Decide. Templates fill the form below; review and edit everything before creating the opening.</p>}
    <Form key={job?job._id+':'+job.version:templateId} submit={form=>{
      const labels=form.getAll('criterion_label'),maxima=form.getAll('criterion_max'),guidance=form.getAll('criterion_guidance');
      const criteria=form.getAll('criterion_id').map((id,index)=>({id,label:labels[index].trim(),max_score:Number(maxima[index]),guidance:guidance[index].trim()}));
      return request(job?'/openings/'+job._id:'/organizations/'+orgId+'/openings',{
        title:text(form,'title'),domain:text(form,'domain'),experience:text(form,'experience'),
        skills:names(text(form,'skills')),description:text(form,'description'),instructions:text(form,'instructions'),
        criteria,partner_college_ids:form.getAll('college'),...(job?{version:job.version}:{}),
      },job?'PUT':'POST');
    }} onDone={onRefresh} button={job?'Save opening changes':'Create opening'}>
      <div className="recruit-fields">
        <Field label="Position title" name="title" minLength={2} maxLength={160} defaultValue={preset?.title}/>
        <Field label="Interview domain" name="domain" minLength={2} maxLength={80} placeholder="e.g. Backend" defaultValue={preset?.domain}/>
        <Field label="Experience expectations" name="experience" minLength={2} maxLength={200} defaultValue={preset?.experience}/>
        <Field label="Required skills (comma separated)" name="skills" maxLength={1000} defaultValue={preset?.skills.join(', ')}/>
      </div>
      <Field label="Role and responsibilities"><textarea required name="description" minLength={20} maxLength={10000} rows={4} defaultValue={preset?.description}/></Field>
      <Field label="Candidate/interviewer instructions"><textarea name="instructions" maxLength={4000} rows={3} defaultValue={preset?.instructions}/></Field>
      <CriteriaFields criteria={preset?.criteria}/>
      <p className="recruit-help">Define job-related criteria. Each invitation keeps its own copy, so later openings cannot change an agreed rubric.</p>
      {!!colleges.length && <fieldset className="recruit-checkboxes"><legend>Partner colleges (optional)</legend>
        {colleges.map(college=><label key={college._id}><input type="checkbox" name="college" value={college._id} defaultChecked={job?.partner_college_ids.includes(college._id)}/>{college.name}</label>)}
      </fieldset>}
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

function College({organization,revision,onRefresh,onOpen}) {
  const roster=useResource('/organizations/'+organization._id+'/students',revision);
  const partners=useResource('/organizations/'+organization._id+'/partner-openings',revision);
  const progress=useResource('/organizations/'+organization._id+'/placement-progress',revision);
  const [link,setLink]=useState(null);
  const writable=organization.access!=='viewer';
  return <>
    {writable && <section className="recruit-panel"><Form title="Invite a student to placement coordination"
      submit={form=>request('/organizations/'+organization._id+'/students',{name:text(form,'name'),email:text(form,'email')})}
      onDone={result=>{setLink(result);onRefresh();}} button="Invite student">
      <div className="recruit-fields"><Field label="Student name" name="name" maxLength={120}/><Field label="Student email" name="email" type="email"/></div>
    </Form><InvitationLink result={link}/></section>}
    <ResourceStatus resource={roster}/>
    <section className="recruit-panel"><h3>Student screening</h3>
      {!roster.data?.items.length && <p>Accepted student invitations appear here for screening.</p>}
      {roster.data?.items.map(student=><details key={student._id} className="recruit-disclosure">
        <summary>{student.name} · {statusLabel(student.screening)} · {student.status}</summary>
        <p>{student.email} · Employer sharing consent: {student.share_with_employers?'given':'not given'}</p>
        {writable && student.status==='accepted' && <>
          <Form submit={form=>request('/students/'+student._id+'/screening',{
            version:student.version,outcome:text(form,'outcome'),note:text(form,'note'),
          })} onDone={onRefresh} button="Save screening">
            <Field label="Screening outcome"><select name="outcome" defaultValue={student.screening}><option value="pending">Pending</option><option value="passed">Passed</option><option value="not_selected">Not selected</option></select></Field><Note label="Screening evidence"/>
          </Form>
          {student.screening==='passed' && student.share_with_employers && <>
            <ResourceStatus resource={partners}/>
            {partners.data && !partners.data.items.length && <p className="recruit-help">No partner opening is available yet. Ask the hiring company to add this college to an open hiring role, then refresh the workspace.</p>}
            {!!partners.data?.items.length && <Form submit={form=>request('/openings/'+text(form,'job')+'/referrals',{student_id:student._id,round_label:text(form,'round')})} onDone={onRefresh} button="Refer to partner company">
            <Field label="Partner opening"><select name="job" required><option value="">Choose an authorized opening</option>{partners.data?.items.map(job=><option key={job._id} value={job._id}>{job.title}</option>)}</select></Field>
            <Field label="Interview round" name="round" defaultValue="Technical round" maxLength={100}/>
          </Form>}</>}
        </>}
      </details>)}
    </section>
    <section className="recruit-panel"><h3>Consented placement progress</h3><ResourceStatus resource={progress}/><BookingTable items={progress.data?.items} onOpen={onOpen}/></section>
  </>;
}

export default function Organizations({organization,revision,onRefresh,onOpen}) {
  const [openingPage,setOpeningPage]=useState({offset:0,q:'',status:'all'});
  const jobs=useResource(organization.kind==='company'?'/organizations/'+organization._id+'/openings?'+new URLSearchParams({...openingPage,limit:'25'}):null,revision);
  const {resource:bookings,filters,setFilters}=useBookingList(organization.kind==='company'?'/organizations/'+organization._id+'/bookings':null,revision);
  const directory=useResource(organization.kind==='company' && organization.access!=='viewer'?'/directory':null,revision);
  const [templateOffset,setTemplateOffset]=useState(0);
  const templates=useResource(organization.kind==='company'?'/organizations/'+organization._id+'/templates?offset='+templateOffset:null,revision);
  const [jobId,setJobId]=useState('');
  const writable=organization.access!=='viewer';
  const job=jobs.data?.items.find(item=>item._id===jobId) || jobs.data?.items[0];
  const items=bookings.data?.items || [];
  return <>
    <header className="recruit-org-heading"><h2>{organization.name}</h2><p>{organization.kind} · Access: {organization.access} · Verification: {organization.verification}</p></header>
    {organization.kind==='college' ? <College organization={organization} revision={revision} onRefresh={onRefresh} onOpen={onOpen}/> : <>
      {writable && <><ResourceStatus resource={directory}/><OpeningForm orgId={organization._id} colleges={directory.data?.colleges || []} templates={templates.data?.items || []} onRefresh={onRefresh}/></>}
      <section className="recruit-panel"><h3>Hiring openings</h3>
        <form className="recruit-inline-actions" aria-label="Search openings" onSubmit={event=>{
          event.preventDefault();const q=new FormData(event.currentTarget).get('opening_search').trim();setOpeningPage(value=>({...value,q,offset:0}));
        }}>
          <Field label="Search opening title" name="opening_search" type="search" required={false} maxLength={120}/><button className="text-action" type="submit" disabled={jobs.loading}>Search openings</button>
        </form>
        <Field label="Opening status"><select value={openingPage.status} onChange={event=>setOpeningPage(value=>({...value,status:event.target.value,offset:0}))}><option value="all">All openings</option><option value="open">Open</option><option value="closed">Closed</option></select></Field>
        {jobs.data && <nav className="recruit-inline-actions" aria-label="Opening pages"><span>{jobs.data.total} openings</span>
          <button type="button" className="text-action" disabled={jobs.loading || !openingPage.offset} onClick={()=>setOpeningPage(value=>({...value,offset:Math.max(0,value.offset-25)}))}>Previous openings</button>
          <button type="button" className="text-action" disabled={jobs.loading || !jobs.data.has_more} onClick={()=>setOpeningPage(value=>({...value,offset:value.offset+25}))}>Next openings</button>
        </nav>}
      </section>
      <ResourceStatus resource={jobs}/>
      {!!jobs.data?.items.length && <section className="recruit-panel">
        <Field label="Hiring opening"><select value={job?._id || ''} onChange={event=>setJobId(event.target.value)}>{jobs.data.items.map(item=><option key={item._id} value={item._id}>{item.title} · {item.status}</option>)}</select></Field>
        <p>{job.description}</p><small>{job.domain} · {job.experience} · {job.skills.join(', ')}</small>
        <details className="recruit-disclosure"><summary>Agreed evaluation criteria</summary><ul>{job.criteria.map(row=><li key={row.id}><strong>{row.label} / {row.max_score}</strong><p>{row.guidance}</p></li>)}</ul></details>
      </section>}
      {job && writable && <CandidateInvites key={job._id} job={job} onRefresh={onRefresh}/>}
      <section className="recruit-panel"><h3>Candidate interviews</h3><ResourceStatus resource={bookings}/>
        <BookingFilters filters={filters} setFilters={setFilters} loading={bookings.loading}/>
        {bookings.data && <BookingTable items={items} onOpen={onOpen}/>}
        <BookingPagination resource={bookings} filters={filters} setFilters={setFilters}/>
      </section>
      <Comparison job={job} items={items}/>
      {job && writable && <details className="recruit-panel recruit-disclosure"><summary>Opening settings & templates</summary>
        {job.status==='open' && <OpeningForm key={job._id+':'+job.version} orgId={organization._id} colleges={directory.data?.colleges || []} job={job} onRefresh={onRefresh}/>}
        <SaveTemplate key={job._id+':'+job.version} organization={organization} job={job} onRefresh={onRefresh}/>
        {job.status==='open' && <Form submit={()=>request('/openings/'+job._id+'/close',{version:job.version})} onDone={onRefresh} button="Close opening"/>}
      </details>}
      <TemplateLibrary organization={organization} resource={templates} offset={templateOffset} setOffset={setTemplateOffset} onRefresh={onRefresh}/>
    </>}
    <PendingInvitations organization={organization} onRefresh={onRefresh}/>
    {['owner','admin'].includes(organization.access) && <details className="recruit-panel recruit-disclosure"><summary>Organization settings & team</summary>
      <OrganizationProfile organization={organization} onRefresh={onRefresh}/>
      <Team organization={organization} onRefresh={onRefresh}/>
    </details>}
    <AuditTrail orgId={organization._id} revision={revision}/>
  </>;
}
