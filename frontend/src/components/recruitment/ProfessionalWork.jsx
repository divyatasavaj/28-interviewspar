import {useState} from 'react';
import {BookingTable,BookingFilters,BookingPagination} from './BookingList';
import {useBookingList} from './useBookingList';
import {AvailabilityFields,Field,Form,ResourceStatus,WindowList} from './shared';
import {QualitySummary} from './QualityReview';
import {InterviewerOpportunityBoard} from './InterviewerOpportunities';
import {money,names,readWindow,request,statusLabel,text} from '../../utils/recruitment';

function ProfessionalProfile({profile,onRefresh}) {
  return <section className="recruit-panel">
      <h2>{profile?.status==='approved'?'Interviewer profile & availability':'Professional interviewer application'}</h2>
      {profile?.status!=='approved' && <p>Provide your experience and expertise for manual review. Approval is required before companies can assign work.</p>}
      {profile && <p>Application status: <strong>{statusLabel(profile.status)}</strong> · {profile.headline}</p>}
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
        <p className="recruit-help">Use domain names that describe your expertise. For example, a Backend opening matches a verified Backend interviewer. Your application does not automatically grant verified status.</p>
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

function Assignments({workspace,onRefresh,onOpen,revision}) {
  const profile=workspace.professional;
  const {resource,filters,setFilters}=useBookingList('/my-bookings?role=interviewer',revision);
  const interviews=resource.data?.items || [];
  const [qualityOpen,setQualityOpen]=useState(false);
  return <>
    <section className="recruit-panel"><h2>Assigned interviews</h2>
      <BookingFilters filters={filters} setFilters={setFilters} loading={resource.loading}/><ResourceStatus resource={resource}/>
      {resource.data && <BookingTable items={interviews} onOpen={onOpen}/>}
      <BookingPagination resource={resource} filters={filters} setFilters={setFilters}/>
    </section>
    <details className="recruit-panel recruit-disclosure"><summary>Profile & availability</summary><ProfessionalProfile profile={profile} onRefresh={onRefresh}/></details>
    <details className="recruit-panel recruit-disclosure"><summary>Earnings & test payout status</summary>
      <p>Compensation for the current interview page is shown below. Use the search and page controls above to find older earnings. Completed work awaits company review and administrator settlement. No real money is transferred.</p>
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
    </details>
    {profile?.status==='approved' && <details className="recruit-panel recruit-disclosure" onToggle={event=>setQualityOpen(event.currentTarget.open)}><summary>Company reviews of your work</summary>{qualityOpen && <QualitySummary revision={revision}/>}</details>}
  </>;
}

export default function ProfessionalWork({workspace,onRefresh,onOpen,revision=workspace,applicationOnly=false}) {
  const profile=workspace.professional;
  const [tab,setTab]=useState('assignments');
  if(applicationOnly)return <ProfessionalProfile profile={profile} onRefresh={onRefresh}/>;
  return <><nav className="page-tabs" aria-label="Interviewer workflow"><button type="button" aria-current={tab==='assignments'?'page':undefined} onClick={()=>setTab('assignments')}>My assignments & profile</button><button type="button" aria-current={tab==='opportunities'?'page':undefined} onClick={()=>setTab('opportunities')}>Find interview work</button></nav>
    {tab==='opportunities'?<InterviewerOpportunityBoard revision={revision} onRefresh={onRefresh} professional={profile || {status:'unverified'}}/>:
      !workspace.has_interviewer_bookings && profile?.status!=='approved'?<ProfessionalProfile profile={profile} onRefresh={onRefresh}/>:<Assignments workspace={workspace} onRefresh={onRefresh} onOpen={onOpen} revision={revision}/>}</>;
}
