import {useState} from 'react';
import {Link} from 'react-router-dom';
import {Field,Form,InvitationLink,Note,ResourceStatus} from './shared';
import {dateLabel,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {CollegeImport} from './ReleaseTools';
import BookingList from './BookingList';
import '../../styles/role-flow.css';

export function studentStatusPath(orgId,filters) {
  return '/organizations/'+encodeURIComponent(orgId)+'/student-status?'+new URLSearchParams({
    offset:String(filters.offset),limit:'25',q:filters.q,
    participation:filters.participation,screening:filters.screening,
  });
}

export function CollegeCohortSummary({summary={},interviews={}}) {
  return <section className="recruit-panel" aria-label="Whole college placement summary">
    <h2>Placement overview</h2>
    <p className="recruit-help">Your whole college roster. Filters only change the student list. Interview counts include consented recruitment activity.</p>
    <dl className="recruit-quality-dimensions">
      {[[summary.students,'Students'],[summary.accepted,'Joined placements'],[summary.invited,'Awaiting consent'],
        [summary.screened_passed,'Passed screening'],[summary.employer_sharing,'Employer sharing allowed'],
        [interviews.total,'Recruitment interviews'],[interviews.scheduled ?? 0,'Scheduled'],[interviews.reviewed ?? 0,'Reviewed']].map(([value,label])=><div key={label}><dt>{label}</dt><dd>{value ?? '—'}</dd></div>)}
    </dl>
  </section>;
}

function Referral({student,organization,revision,onRefresh}) {
  const partners=useResource('/organizations/'+organization._id+'/partner-openings',revision);
  return <section>
    <h3>Refer to a company interview</h3><ResourceStatus resource={partners}/>
    {partners.data && !partners.data.items.length && <div className="role-flow-next"><div><strong>Agree on a company role first</strong><p>Choose a connected company and send an interview request. You can refer this student after the company accepts.</p></div><Link className="text-action" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'partners'})}>Open company partners</Link></div>}
    {!!partners.data?.items.length && <Form submit={form=>request('/openings/'+text(form,'job')+'/referrals',{
      student_id:student._id,round_label:text(form,'round'),
    })} onDone={onRefresh} button="Refer student">
      <Field label="Agreed company opening"><select name="job" required defaultValue=""><option value="">Choose an opening</option>{partners.data.items.map(job=><option key={job._id} value={job._id}>{job.title}</option>)}</select></Field>
      <Field label="Interview round" name="round" defaultValue="Technical round" maxLength={100}/>
      <p className="recruit-help">After your referral, the student accepts the invitation and the company books the interview. Private practice stays private.</p>
    </Form>}
  </section>;
}

function StudentRow({student,writable,organization,revision,onRefresh,onOpen}) {
  const [open,setOpen]=useState(false);
  const interview=student.latest_interview;
  return <>
    <tr>
      <td><strong>{student.name}</strong><small className="block">{student.email}</small></td>
      <td>{student.status==='accepted'?'Joined':statusLabel(student.status)}</td>
      <td>{statusLabel(student.screening)}</td>
      <td>{student.share_with_employers?'Allowed':'Not allowed'}</td>
      <td>{student.interview_count ?? 0}</td>
      <td>{interview?statusLabel(interview.status):'No interview yet'}{interview?.feedback_released && <small className="block">Released outcome: {statusLabel(interview.decision)}</small>}</td>
      <td><button type="button" className="text-action" aria-expanded={open} aria-controls={'student-status-'+student._id} onClick={()=>setOpen(value=>!value)}>{open?'Close':'View student'}</button><small className="block">{student.status!=='accepted'?'Awaiting student consent':student.screening==='pending'?'Next: screening':student.screening==='passed' && student.share_with_employers?'Ready for referral':student.screening==='passed'?'Awaiting sharing consent':'Screening complete'}</small></td>
    </tr>
    {open && <tr><td colSpan={7}><div id={'student-status-'+student._id} className="recruit-disclosure">
      <h3>{student.name}</h3>
      <p>Placement participation: {student.status==='accepted'?'consented':statusLabel(student.status)} · Employer-sharing consent: {student.share_with_employers?'given':'not given'}</p>
      {interview && <div><p>Latest interview: {interview.job_snapshot?.title} · {statusLabel(interview.status)} · {dateLabel(interview.start)}</p>
        {!interview.feedback_released && <p className="recruit-help">The company has not released feedback to this college.</p>}
      </div>}
      {student.interview_count>0 && <section><h4>Recruitment interview history</h4><BookingList path={'/organizations/'+organization._id+'/placement-progress?student_id='+encodeURIComponent(student._id)} revision={revision} onOpen={onOpen}/></section>}
      {student.status!=='accepted' && <p className="recruit-help">The student must accept placement coordination before screening or referrals.</p>}
      {writable && student.status==='accepted' && <>
        <Form key={student._id+':'+student.version} title="College screening" submit={form=>request('/students/'+student._id+'/screening',{
          version:student.version,outcome:text(form,'outcome'),note:text(form,'note'),
        })} onDone={onRefresh} button="Save screening">
          <Field label="Screening result"><select name="outcome" defaultValue={student.screening}><option value="pending">Pending</option><option value="passed">Passed</option><option value="not_selected">Not selected</option></select></Field>
          <Note label="Screening evidence"/>
        </Form>
        {student.screening==='passed' && student.share_with_employers
          ? <Referral student={student} organization={organization} revision={revision} onRefresh={onRefresh}/>
          : <p className="recruit-help">Referrals need passed screening and the student's employer-sharing consent.</p>}
      </>}
      <p className="recruit-help">Private practice reports, resumes, company notes and meeting links are not part of this college view.</p>
    </div></td></tr>}
  </>;
}

export function StudentStatusTable({items=[],...props}) {
  return <div className="recruit-table-wrap" role="region" aria-label="Student placement status" tabIndex={0}>
    <table className="recruit-table"><thead><tr><th>Student</th><th>Participation</th><th>Screening</th><th>Employer sharing</th><th>Interviews</th><th>Latest interview status</th><th>Action</th></tr></thead>
      <tbody>{items.map(student=><StudentRow key={student._id} student={student} {...props}/>)}</tbody>
    </table>
  </div>;
}

export default function CollegeStudents({organization,revision,onRefresh,onOpen}) {
  const [filters,setFilters]=useState({q:'',participation:'all',screening:'all',offset:0});
  const [invitation,setInvitation]=useState(null);
  const students=useResource(studentStatusPath(organization._id,filters),revision);
  const writable=organization.access!=='viewer' && organization.verification==='approved';
  return <>
    <div className="role-flow-next"><div><strong>Invite → Screen → Refer → Track</strong><p>Students join and choose sharing permissions. Screen joined students, agree a role with a company, then refer and follow their status below.</p></div><Link className="text-action" to={'/recruitment?'+new URLSearchParams({view:'organizations',org:organization._id,section:'partners'})}>Company partners & requests</Link></div>
    {organization.verification!=='approved' && <p className="recruit-help">Platform verification is required before inviting, screening or referring students.</p>}
    {writable && <details className="recruit-panel recruit-disclosure"><summary>Add students to your roster</summary><div className="recruit-creation-tools"><section><h3>Invite one student</h3>
      <Form submit={form=>request('/organizations/'+organization._id+'/students',{name:text(form,'name'),email:text(form,'email')})}
        onDone={result=>{setInvitation(result);onRefresh(result);}} button="Create placement invitation">
        <div className="recruit-fields"><Field label="Student name" name="name" maxLength={120}/><Field label="Student email" name="email" type="email"/></div>
        <p className="recruit-help">The student chooses whether to join and whether this college may share their details with employers.</p>
      </Form><InvitationLink result={invitation}/>
    </section>
    <CollegeImport organization={organization} onRefresh={onRefresh}/></div></details>}
    {students.data && <CollegeCohortSummary summary={students.data.summary} interviews={students.data.interviews}/>}
    <section className="recruit-panel"><h2>Students & placement status</h2>
      <div className="role-flow-shortcuts" aria-label="Student progress shortcuts">{[['all','All students'],['pending','Needs screening'],['passed','Passed screening']].map(([value,label])=><button key={value} type="button" className="text-action" aria-pressed={filters.screening===value} onClick={()=>setFilters(current=>({...current,screening:value,participation:value==='pending'?'accepted':'all',offset:0}))}>{label}</button>)}</div>
      <form className="recruit-inline-actions" aria-label="Search college students" onSubmit={event=>{event.preventDefault();const q=text(new FormData(event.currentTarget),'student_search');setFilters(current=>({...current,q,offset:0}));}}>
        <Field label="Search student name or email" name="student_search" type="search" maxLength={120} required={false}/><button className="text-action" type="submit" disabled={students.loading}>Search students</button>
      </form>
      <div className="recruit-fields"><Field label="Placement participation"><select value={filters.participation} onChange={event=>setFilters(current=>({...current,participation:event.target.value,offset:0}))}><option value="all">All students</option><option value="invited">Invited</option><option value="accepted">Joined</option><option value="declined">Declined</option><option value="withdrawn">Left placements</option></select></Field>
        <Field label="Screening result"><select value={filters.screening} onChange={event=>setFilters(current=>({...current,screening:event.target.value,offset:0}))}><option value="all">All results</option><option value="pending">Pending</option><option value="passed">Passed</option><option value="not_selected">Not selected</option></select></Field></div>
      <ResourceStatus resource={students}/>
      {students.data && <>
        {!students.data.items.length?<p>No students match these filters.</p>:<StudentStatusTable items={students.data.items} writable={writable} organization={organization} revision={revision} onRefresh={onRefresh} onOpen={onOpen}/>}
        <nav className="recruit-inline-actions" aria-label="Student pages"><span>{students.data.total} matching students</span>
          <button type="button" className="text-action" disabled={students.loading || !filters.offset} onClick={()=>setFilters(current=>({...current,offset:Math.max(0,current.offset-25)}))}>Previous students</button>
          <button type="button" className="text-action" disabled={students.loading || !students.data.has_more} onClick={()=>setFilters(current=>({...current,offset:current.offset+25}))}>Next students</button>
        </nav>
      </>}
    </section>
  </>;
}
