import {useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {BookingTable,BookingFilters,BookingPagination} from './BookingList';
import {useBookingList} from './useBookingList';
import {AvailabilityFields,Field,Form,ResourceStatus,WindowList} from './shared';
import {QualitySummary} from './QualityReview';
import {InterviewerOpportunityBoard} from './InterviewerOpportunities';
import {money,names,readWindow,request,statusLabel,text} from '../../utils/recruitment';
import '../../styles/role-flow.css';

function ProfessionalProfile({profile,onRefresh}) {
  return <section className="recruit-panel">
      <h2>{profile?.status==='approved'?'Interviewer profile & availability':'Professional interviewer application'}</h2>
      {profile?.status!=='approved' && <p>Share your experience. Our team verifies your profile before you can accept interviews.</p>}
      {profile && <p>Application status: <strong>{statusLabel(profile.status)}</strong> · {profile.headline}</p>}
      {profile?.status==='approved' && <div aria-label="Professional background">
        <dl className="recruit-fields">
          <div><dt><strong>Relevant experience</strong></dt><dd>{profile.experience_years} years</dd></div>
          <div><dt><strong>Interview domains</strong></dt><dd>{profile.expertise.join(', ')}</dd></div>
        </dl>
        {profile.professional_url && <p><a className="text-action" href={profile.professional_url} target="_blank" rel="noopener noreferrer">Professional profile</a></p>}
        <h3>Experience and interviewing background</h3><p>{profile.evidence}</p>
      </div>}
      {profile?.verification_note && <div className="role-flow-next"><div><strong>Review from our team</strong><p>{profile.verification_note}</p></div></div>}
      {(!profile || ['pending','rejected'].includes(profile.status)) && <Form submit={form=>request('/professional',{
        headline:text(form,'headline'),experience_years:Number(text(form,'experience')),
        expertise:names(text(form,'expertise')),professional_url:text(form,'url'),evidence:text(form,'evidence'),
        availability:readWindow(form),
      })} onDone={onRefresh} button={profile?'Resubmit application':'Apply for verification'}>
        <div className="recruit-fields">
          <Field label="Professional headline" name="headline" minLength={5} maxLength={200} defaultValue={profile?.headline}/>
          <Field label="Years of relevant experience" name="experience" type="number" min={0} max={60} step={1} defaultValue={profile?.experience_years}/>
          <Field label="Interview domains (comma separated)" name="expertise" maxLength={1600} placeholder="Backend, Software Engineering" defaultValue={profile?.expertise.join(', ')}/>
          <Field label="Professional profile link (HTTPS)" name="url" type="url" maxLength={300} defaultValue={profile?.professional_url}/>
        </div>
        <Field label="Evidence of experience and interviewing suitability"><textarea required name="evidence" minLength={30} maxLength={4000} rows={4} defaultValue={profile?.evidence}/></Field>
        <AvailabilityFields windows={profile?.availability}/>
        <p className="recruit-help">Choose domains you can interview in, such as Backend or HR. Our team reviews your evidence.</p>
      </Form>}
      {profile && <details className="recruit-disclosure"><summary>Manage availability</summary>
        <WindowList windows={profile.availability}/>
        <Form submit={form=>request('/professional/availability',{availability:readWindow(form)},'PUT')} onDone={onRefresh} button="Replace availability windows">
          <AvailabilityFields windows={profile.availability}/>
          <p className="recruit-help">Existing appointments must remain within your availability until they are rescheduled or cancelled.</p>
        </Form>
      </details>}
    </section>;
}

function Assignments({onOpen,revision}) {
  const {resource,filters,setFilters}=useBookingList('/my-bookings?role=interviewer',revision);
  const interviews=resource.data?.items || [];
  return <>
    <section className="recruit-panel"><h2>Assigned interviews</h2>
      <p className="recruit-help">Open an offer to accept it. For a booked interview, join the meeting, confirm attendance, then submit your evaluation.</p>
      <BookingFilters filters={filters} setFilters={setFilters} loading={resource.loading}/><ResourceStatus resource={resource}/>
      {resource.data && <BookingTable items={interviews} onOpen={onOpen}/>}
      <BookingPagination resource={resource} filters={filters} setFilters={setFilters}/>
    </section>
  </>;
}

function Earnings({onOpen,revision,profile}) {
  const {resource,filters,setFilters}=useBookingList('/my-bookings?role=interviewer',revision);
  const interviews=resource.data?.items || [];
  const [qualityOpen,setQualityOpen]=useState(false);
  return <>
    <section className="recruit-panel"><h2>Earnings</h2>
      <p className="recruit-help">Test records only. No real money is transferred. Completed work awaits company review and settlement.</p>
      <BookingFilters filters={filters} setFilters={setFilters} loading={resource.loading}/><ResourceStatus resource={resource}/>
      {!interviews.some(item=>item.quote) && <p>Your quoted compensation will appear after an assignment has a quotation.</p>}
      <div className="recruit-table-wrap" role="region" aria-label="Interviewer test earnings" tabIndex={0}><table className="recruit-table">
        <thead><tr><th>Interview</th><th>Agreed compensation</th><th>Net payable</th><th>Work status</th><th>Test payout</th></tr></thead>
        <tbody>{interviews.filter(item=>item.quote).map(item=><tr key={item._id}>
          <td><button className="text-action" onClick={()=>onOpen(item._id)}>{item.job_snapshot.title} · {item.candidate_name}</button></td>
          <td>{money(item.quote.interviewer_compensation_minor,item.quote.currency,item.quote.currency_decimals)}</td>
          <td>{money(item.quote.interviewer_net_minor,item.quote.currency,item.quote.currency_decimals)}</td>
          <td>{statusLabel(item.status)}</td><td>{statusLabel(item.finance?.payout_status)}</td>
        </tr>)}</tbody>
      </table></div>
      <BookingPagination resource={resource} filters={filters} setFilters={setFilters}/>
    </section>
    {profile?.status==='approved' && <details className="recruit-panel recruit-disclosure" onToggle={event=>setQualityOpen(event.currentTarget.open)}><summary>Company reviews of your work</summary>{qualityOpen && <QualitySummary revision={revision}/>}</details>}
  </>;
}

export default function ProfessionalWork({workspace,onRefresh,onOpen,revision=workspace,applicationOnly=false}) {
  const profile=workspace.professional;
  const [params,setParams]=useSearchParams();
  const sections=[['assignments','My interviews'],['opportunities','Find work'],['profile','Profile & availability'],['earnings','Earnings & reviews']];
  const tab=sections.some(([key])=>key===params.get('section'))?params.get('section'):'assignments';
  const changeTab=section=>setParams(current=>{const query=new URLSearchParams(current);query.set('section',section);['status','q','offset','sort'].forEach(key=>query.delete(key));return query;});
  if(applicationOnly)return <ProfessionalProfile profile={profile} onRefresh={onRefresh}/>;
  return <><nav className="page-tabs" aria-label="Interviewer workflow">{sections.map(([key,label])=><button key={key} type="button" aria-current={tab===key?'page':undefined} onClick={()=>changeTab(key)}>{label}</button>)}</nav>
    {tab==='assignments' && <>
      {profile?.status!=='approved' && <div className="role-flow-next"><div><strong>{profile?'Your profile is '+statusLabel(profile.status):'Start with your interviewer profile'}</strong><p>Verification is needed before accepting interviews.</p></div><button type="button" className="text-action" onClick={()=>changeTab('profile')}>{profile?'View application':'Complete profile'}</button></div>}
      <Assignments onOpen={onOpen} revision={revision}/>
    </>}
    {tab==='opportunities' && <InterviewerOpportunityBoard revision={revision} onRefresh={onRefresh} professional={profile || {status:'unverified'}}/>}
    {tab==='profile' && <ProfessionalProfile profile={profile} onRefresh={onRefresh}/>}
    {tab==='earnings' && <Earnings onOpen={onOpen} revision={revision} profile={profile}/>}
  </>;
}
