import {useState} from 'react';
import {useSearchParams} from 'react-router-dom';
import {ActionReason,AvailabilityFields,Field,Form,ResourceStatus,SimpleAction,WindowList} from './shared';
import {dateLabel,iso,localInput,money,readWindow,request,statusLabel,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';
import {CaseForm,FinancialControls,QuoteBreakdown,Statement} from './Finance';
import QualityReview from './QualityReview';
import '../../styles/role-flow.css';

export function Assignment({booking,allocations=[],preferredAllocationId='',onRefresh}) {
  const [chosenAllocation,setChosenAllocation]=useState(booking.allocation_id || preferredAllocationId);
  const available=allocations.filter(item=>item.currently_eligible!==false && (item.remaining_interviews>0 || item._id===booking.allocation_id));
  const allocationId=available.some(item=>item._id===chosenAllocation)?chosenAllocation:available.length===1?available[0]._id:'';
  const allocation=available.find(item=>item._id===allocationId);
  const [start,setStart]=useState(localInput(booking.start));
  const [end,setEnd]=useState(localInput(booking.end));
  const [duration,setDuration]=useState(30);
  const [requested,setRequested]=useState(false);
  const slots=useResource(requested && allocationId?'/bookings/'+booking._id+'/slots?allocation_id='+encodeURIComponent(allocationId)+'&duration_minutes='+duration:null,booking.version);
  const professional=allocation?.interviewer_profile;
  const timeZone=Intl.DateTimeFormat().resolvedOptions().timeZone;
  const selectedSlot=slots.data?.items.findIndex(slot=>localInput(slot.start)===start && localInput(slot.end)===end);
  return <details className="recruit-disclosure" open={!booking.interviewer_id}><summary>{booking.interviewer_id?'Reschedule using accepted work':'Book from accepted interview work'}</summary>
    <p>The interviewer comes from an application your company accepted. Choose the agreed batch and a shared time; the interviewer confirms the appointment.</p>
    {!available.length ? <p className="recruit-help">No accepted batch with available capacity for this role. <a className="text-action" href={'/recruitment?'+new URLSearchParams({view:'organizations',org:booking.org_id,section:'interviewers',opening:booking.job_id})}>Post interview work and accept an application</a> before booking students.</p> : <>
    <div className="recruit-fields"><section><h4>Candidate availability</h4><WindowList windows={booking.availability}/></section>
      {professional && <section><h4>{professional.name} · availability</h4><WindowList windows={professional.availability}/></section>}</div>
    <Form submit={form=>request('/bookings/'+booking._id+'/assignment',{
      version:booking.version,allocation_id:allocationId,start:iso(text(form,'start')),end:iso(text(form,'end')),meeting_url:text(form,'meeting_url'),
    })} onDone={onRefresh} button="Offer interview assignment">
      <Field label="Accepted interview batch"><select required value={allocationId} onChange={event=>{setChosenAllocation(event.target.value);setRequested(false);}}><option value="">Choose accepted work</option>{available.map(item=><option key={item._id} value={item._id}>{item.title} · {item.allocated_interviewer_name} · {item.remaining_interviews} places remaining</option>)}</select></Field>
      {allocation && <p>Allocated to <strong>{allocation.allocated_interviewer_name}</strong> · Agreed compensation {money(allocation.allocation_snapshot.fee_per_interview_minor,'INR',2)} per interview. The batch’s company scorecard is used for this interview.</p>}
      <div className="recruit-fields"><Field label="Suggested interview length"><select value={duration} onChange={event=>{setDuration(Number(event.target.value));setRequested(false);}}>{[10,15,30,45,60,90,120].map(minutes=><option value={minutes} key={minutes}>{minutes} minutes</option>)}</select></Field>
        <div><button type="button" className="spar-button secondary" disabled={!allocationId || slots.loading} onClick={()=>requested?slots.retry():setRequested(true)}>{slots.loading?'Finding shared times…':'Find available times'}</button></div></div>
      {requested && <>
        <ResourceStatus resource={slots}/>
        {slots.data && (slots.data.items.length ? <Field label="Choose a shared time"><select value={selectedSlot>=0?selectedSlot:''} onChange={event=>{
          if(event.target.value==='')return;
          const slot=slots.data.items[Number(event.target.value)];
          if(slot){setStart(localInput(slot.start));setEnd(localInput(slot.end));}
        }}><option value="">Choose an available slot</option>{slots.data.items.map((slot,index)=><option key={slot.start} value={index}>{dateLabel(slot.start)} – {dateLabel(slot.end)}</option>)}</select></Field>:
          <p role="status">No shared {duration}-minute time was found in the next 30 days. Ask both participants to add availability, try a shorter duration, or enter another agreed time below.</p>)}
      </>}
      <p className="recruit-help">Times are shown in {timeZone}. Suggested slots exclude current conflicts; availability is checked again when you send the offer.</p>
      <div className="recruit-fields"><Field label="Interview start (your local time)" name="start" type="datetime-local" value={start} onChange={event=>setStart(event.target.value)}/><Field label="Interview end (your local time)" name="end" type="datetime-local" value={end} onChange={event=>setEnd(event.target.value)}/></div>
      <Field label="Company meeting link (HTTPS)" name="meeting_url" type="url" maxLength={2000} defaultValue={booking.meeting_url}/>
    </Form>
    </>}
  </details>;
}

export function CalendarDownload({booking}) {
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  async function download(){
    if(busy)return;
    setBusy(true);setError('');
    try{
      const result=await request('/bookings/'+booking._id+'/calendar',undefined,'GET');
      const url=URL.createObjectURL(new Blob([result.content],{type:'text/calendar;charset=utf-8'}));
      const link=document.createElement('a');link.href=url;link.download=result.filename;
      document.body.append(link);link.click();link.remove();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(failure){setError(failure.message);}
    finally{setBusy(false);}
  }
  return <div className="recruit-calendar"><button type="button" className="text-action" disabled={busy} onClick={download}>{busy?'Preparing calendar…':booking.status==='cancelled'?'Download cancelled event (.ics)':'Add to calendar (.ics)'}</button>
    <p className="recruit-help">{booking.status==='cancelled'?'Import this update into the same private calendar, or remove the cancelled appointment manually.':'Import into a private calendar. Download a fresh file after a schedule change; calendar updates are not automatic.'}</p>
    {error && <p role="alert" className="recruit-error">{error}</p>}
  </div>;
}

export function Attendance({booking,onRefresh}) {
  if(!['scheduled','in_progress'].includes(booking.status))return null;
  const participant=['candidate','interviewer'].includes(booking.access);
  const confirmed=booking.access==='candidate'?booking.candidate_joined_at:booking.interviewer_joined_at;
  return <>
    {participant && (confirmed ? <p role="status">Your attendance is confirmed.</p> :
      <SimpleAction path={'/bookings/'+booking._id+'/actions'} body={{version:booking.version,action:'join'}} label="Confirm I joined the interview" onDone={onRefresh}/>)}
    <p>Candidate attendance: {booking.candidate_joined_at?'confirmed':'not confirmed'} · Interviewer attendance: {booking.interviewer_joined_at?'confirmed':'not confirmed'}</p>
  </>;
}

export function ReleaseFeedback({booking,onRefresh}) {
  const revision=booking.evaluation?.revision;
  const updatedEvaluation=booking.feedback_released && booking.released_evaluation_revision!==revision;
  const releaseState=JSON.stringify([booking._id,booking.feedback_released,booking.released_evaluation_revision,booking.release_to_college]);
  return <section className="recruit-evaluation">
    <h3>Candidate feedback</h3>
    <p role="status">{booking.feedback_up_to_date?'Feedback is up to date. The candidate can see the latest released evaluation and company decision.':
      !booking.feedback_released?'The reviewed evaluation has not been released to the candidate.':
      updatedEvaluation?`Evaluation revision ${revision} has not been released. The candidate still sees revision ${booking.released_evaluation_revision}.`:
      'The latest company decision has not been released. The candidate still sees the previously released decision.'}</p>
    <details className="recruit-disclosure" open={!booking.feedback_up_to_date}>
      <summary>{booking.feedback_up_to_date?'Update feedback sharing':'Release reviewed feedback'}</summary>
      <Form key={releaseState} submit={form=>request('/bookings/'+booking._id+'/actions',{
        version:booking.version,action:'release_feedback',release_to_college:form.has('share_college'),
      })} onDone={onRefresh} button={booking.feedback_up_to_date?'Update released feedback':booking.feedback_released?'Release updated feedback':'Release feedback to candidate'}>
        <p>Releasing shares the rubric, evidence, strengths, development areas, recommendation and company decision. Internal notes stay private.</p>
        {booking.college_id && <label className="recruit-checkbox"><input type="checkbox" name="share_college" defaultChecked={Boolean(booking.release_to_college)}/>Also share released feedback with the consented referring college.</label>}
        {booking.feedback_released && booking.college_id && <p className="recruit-help">Keep this checked to retain the college's access. Unchecking removes the college's access to released feedback.</p>}
      </Form>
    </details>
  </section>;
}

function EvaluationForm({booking,onRefresh}) {
  return <Form title="Submit professional evaluation" submit={form=>request('/bookings/'+booking._id+'/evaluation',{
    version:booking.version,ratings:booking.job_snapshot.criteria.map(criterion=>({
      criterion_id:criterion.id,score:text(form,'score-'+criterion.id)===''?null:Number(text(form,'score-'+criterion.id)),
      evidence:text(form,'evidence-'+criterion.id),
    })),strengths:text(form,'strengths'),improvements:text(form,'improvements'),
    recommendation:text(form,'recommendation'),internal_notes:text(form,'internal_notes'),
  })} onDone={onRefresh} button="Submit evaluation for company review">
    {booking.correction_note && <p className="recruit-test-banner">Correction requested: {booking.correction_note}</p>}
    {booking.job_snapshot.criteria.map(criterion=><section className="recruit-rating" key={criterion.id}>
      <h4>{criterion.label} / {criterion.max_score}</h4><p>{criterion.guidance}</p>
      <Field label="Observed score — leave blank if not observed" name={'score-'+criterion.id} type="number" required={false} min={0} max={criterion.max_score} step={1} defaultValue={booking.evaluation?.ratings.find(row=>row.criterion_id===criterion.id)?.score ?? ''}/>
      <Field label="Supporting evidence, or why it was not observed"><textarea required name={'evidence-'+criterion.id} minLength={10} maxLength={3000} rows={3} defaultValue={booking.evaluation?.ratings.find(row=>row.criterion_id===criterion.id)?.evidence}/></Field>
    </section>)}
    <Field label="Strengths"><textarea required name="strengths" minLength={10} maxLength={3000} defaultValue={booking.evaluation?.strengths}/></Field>
    <Field label="Areas to develop"><textarea required name="improvements" minLength={10} maxLength={3000} defaultValue={booking.evaluation?.improvements}/></Field>
    <Field label="Professional recommendation"><select required name="recommendation" defaultValue={booking.evaluation?.recommendation || ''}><option value="">Choose a recommendation</option><option value="advance">Advance to company review</option><option value="hold">Hold for more evidence</option><option value="do_not_advance">Do not advance</option></select></Field>
    <Field label="Internal notes — hidden from candidate/college"><textarea name="internal_notes" maxLength={3000} defaultValue={booking.evaluation?.internal_notes}/></Field>
  </Form>;
}

function EvaluationView({booking}) {
  const evaluation=booking.evaluation;
  if(!evaluation)return <p>{['candidate','college','invitee'].includes(booking.access)?'Feedback appears here only when the company releases it.':'No evaluation has been submitted yet.'}</p>;
  return <section className="recruit-evaluation">
    <h3>Professional evaluation · revision {evaluation.revision}</h3>
    <p>Recommendation: {statusLabel(evaluation.recommendation)} · {dateLabel(evaluation.submitted_at)}</p>
    <dl>{evaluation.ratings.map(row=>{
      const criterion=booking.job_snapshot.criteria.find(item=>item.id===row.criterion_id);
      return <div key={row.criterion_id}><dt>{criterion?.label || row.criterion_id} · {row.score==null?'Not observed':row.score+' / '+criterion.max_score}</dt><dd>{row.evidence}</dd></div>;
    })}</dl>
    <h4>Strengths</h4><p>{evaluation.strengths}</p><h4>Areas to develop</h4><p>{evaluation.improvements}</p>
    {evaluation.internal_notes && <details><summary>Internal hiring notes</summary><p>{evaluation.internal_notes}</p></details>}
    {!!booking.evaluation_history?.length && <details><summary>Previous submitted revisions ({booking.evaluation_history.length})</summary>
      {booking.evaluation_history.map(previous=><details className="recruit-disclosure" key={previous.revision}>
        <summary>Revision {previous.revision} · {dateLabel(previous.submitted_at)} · {statusLabel(previous.recommendation)}</summary>
        {previous.ratings.map(rating=><p key={rating.criterion_id}><strong>{booking.job_snapshot.criteria.find(item=>item.id===rating.criterion_id)?.label}: {rating.score ?? 'Not observed'}</strong> · {rating.evidence}</p>)}
        <p>Strengths: {previous.strengths}</p><p>Areas to develop: {previous.improvements}</p>
        {previous.internal_notes && <p>Internal notes: {previous.internal_notes}</p>}
      </details>)}</details>}
  </section>;
}

export default function InterviewDetail({bookingId,revision,onRefresh,onClose,isAdmin}) {
  const [params]=useSearchParams();
  const [allocationOffset,setAllocationOffset]=useState(0);
  const record=useResource('/bookings/'+bookingId,revision);
  const booking=record.data;
  const staff=booking && ['owner','recruiter','admin'].includes(booking.access);
  const oversight=isAdmin && booking?.access==='admin';
  const pool=useResource(staff?'/work-allocations?'+new URLSearchParams({org_id:booking.org_id,opening_id:booking.job_id,limit:'20',offset:String(allocationOffset)}):null,revision);
  const policies=useResource(oversight?'/pricing':null,revision);
  if(!booking)return <section className="recruit-panel"><ResourceStatus resource={record}/><button type="button" className="text-action" onClick={onClose}>Close details</button></section>;
  const path='/bookings/'+booking._id+'/actions';
  const canCancel=['owner','recruiter','admin','candidate','interviewer'].includes(booking.access) &&
    ['invited','awaiting_assignment','offered','declined','scheduled','in_progress'].includes(booking.status);
  return <section className="recruit-detail recruit-panel" aria-labelledby="recruit-detail-title">
    <header className="recruit-detail-heading"><div><p>{booking.org_name} · Recruitment interview</p>
      <h2 id="recruit-detail-title">{booking.job_snapshot.title}</h2>
      <p>{booking.candidate_name} · {booking.round_label} · {statusLabel(booking.status)}</p></div>
      <button type="button" className="text-action" onClick={onClose}>Close details</button></header>
    <ResourceStatus resource={record}/>
    <div className="role-flow-next"><div><strong>Your next step</strong><p>{nextStep(booking)}</p></div></div>
    <p>{dateLabel(booking.start)}{booking.end && ' – '+dateLabel(booking.end)} · {booking.interviewer_name || 'Interviewer not assigned'}</p>
    {(booking.calendar_available ?? (booking.start && booking.end && ['owner','recruiter','viewer','admin','candidate','interviewer'].includes(booking.access) && ['scheduled','in_progress','evaluated','reviewed','correction_requested','no_show'].includes(booking.status))) && <CalendarDownload booking={booking}/>}
    <details className="recruit-disclosure" open={booking.access==='interviewer' || staff}><summary>Company evaluation criteria & interview instructions</summary>
      <p>{booking.job_snapshot.description}</p><p>{booking.job_snapshot.instructions}</p>
      <p>Score each skill against the maximum shown and provide observed evidence. Leave a score blank when it was not observed.</p>
      <ul>{booking.job_snapshot.criteria.map(criterion=><li key={criterion.id}><strong>{criterion.label} / {criterion.max_score}</strong><p>{criterion.guidance}</p></li>)}</ul>
    </details>
    {booking.access==='candidate' && ['awaiting_assignment','offered','declined','scheduled'].includes(booking.status) && <details className="recruit-disclosure"><summary>Update my availability</summary>
      <Form key={'availability-'+JSON.stringify(booking.availability)} submit={form=>request('/bookings/'+booking._id+'/availability',{
        version:booking.version,availability:readWindow(form),
      },'PUT')} onDone={onRefresh} button="Save my availability">
        <AvailabilityFields windows={booking.availability}/>
        <p className="recruit-help">Keep any current appointment available until the company confirms a reschedule. Add other windows to offer alternatives.</p>
      </Form>
    </details>}
    {staff && ['awaiting_assignment','declined','offered','scheduled'].includes(booking.status) && <>
      <ResourceStatus resource={pool}/>{pool.data && <><Assignment key={JSON.stringify([booking._id,booking.allocation_id,booking.start,booking.end,booking.meeting_url,allocationOffset])} booking={booking} allocations={pool.data.items} preferredAllocationId={params.get('allocation') || ''} onRefresh={onRefresh}/>
        {(allocationOffset>0 || pool.data.has_more) && <nav className="recruit-inline-actions" aria-label="Accepted batch pages"><button type="button" className="text-action" disabled={pool.loading || !allocationOffset} onClick={()=>setAllocationOffset(value=>Math.max(0,value-20))}>Previous accepted batches</button><button type="button" className="text-action" disabled={pool.loading || !pool.data.has_more} onClick={()=>setAllocationOffset(value=>value+20)}>Next accepted batches</button></nav>}</>}
    </>}
    {booking.quote && <details className="recruit-disclosure" open={booking.status==='offered'}><summary>{booking.access==='interviewer'?'Agreed compensation':'Quotation & test payment status'}</summary>
      <p className="recruit-help">Test records only. Real payments and payouts are disabled.</p>
      <QuoteBreakdown quote={booking.quote}/>
      {booking.finance && <p>{'collection_status' in booking.finance && <>Test collection: {statusLabel(booking.finance.collection_status)} </>}{'payout_status' in booking.finance && <>Test payout: {statusLabel(booking.finance.payout_status)}</>}</p>}
    </details>}
    {['owner','admin'].includes(booking.access) && booking.quote && !booking.quote.approved_at &&
      <SimpleAction path={'/bookings/'+booking._id+'/quote/approve'} body={{version:booking.version}} label="Approve test quotation" onDone={onRefresh}/>}
    {booking.access==='interviewer' && booking.status==='offered' && <>
      {booking.quote?.approved_at ? <Form submit={form=>request(path,{version:booking.version,action:'accept_offer',conflict_clear:form.has('conflict')})} onDone={onRefresh} button="Accept interview offer">
        <label className="recruit-checkbox"><input type="checkbox" name="conflict" required/>I have no conflict of interest and understand this quotation is in financial test mode.</label>
      </Form> : <p>The company owner must approve a quotation before you accept this assignment.</p>}
      <ActionReason path={path} version={booking.version} action="decline_offer" label="Decline offer" onDone={onRefresh}/>
    </>}
    {booking.meeting_url && <div className="recruit-meeting"><a className="spar-button secondary" href={booking.meeting_url} target="_blank" rel="noopener noreferrer">Open company meeting</a>
      <p>The meeting is hosted by the company. Attendance below is a participant confirmation.</p></div>}
    <Attendance booking={booking} onRefresh={onRefresh}/>
    {booking.access==='interviewer' && ['in_progress','correction_requested'].includes(booking.status) && (
      booking.candidate_joined_at && booking.interviewer_joined_at ? <EvaluationForm key={booking._id+':'+(booking.evaluation?.revision || 0)} booking={booking} onRefresh={onRefresh}/>
        : <p>Both participants must confirm attendance before the evaluation is submitted.</p>)}
    {(booking.evaluation || ['evaluated','reviewed','correction_requested'].includes(booking.status)) && <EvaluationView booking={booking}/>}
    <QualityReview booking={booking} onRefresh={onRefresh}/>
    {staff && booking.status==='evaluated' && <SimpleAction path={path} body={{version:booking.version,action:'review'}} label="Approve evaluation review" onDone={onRefresh}/>}
    {staff && ['evaluated','reviewed'].includes(booking.status) && <ActionReason path={path} version={booking.version} action="request_correction" label="Request evaluation correction" minLength={10} onDone={onRefresh}/>}
    {staff && booking.status==='reviewed' && <>
      <Form title="Company decision" submit={form=>request(path,{version:booking.version,action:text(form,'decision'),note:text(form,'note')})} onDone={onRefresh} button="Save company decision">
        <Field label="Decision"><select required name="decision"><option value="">Choose a decision</option><option value="shortlist">Shortlist for final round</option><option value="hold">Hold</option><option value="reject">Do not proceed</option><option value="hire">Hire after company final review</option></select></Field>
        <Field label="Company notes"><textarea name="note" maxLength={2000}/></Field>
      </Form>
      <ReleaseFeedback booking={booking} onRefresh={onRefresh}/>
    </>}
    {booking.decision!=='pending' && <p>Company decision: {statusLabel(booking.decision)}</p>}
    {canCancel && <ActionReason path={path} version={booking.version} action="cancel" label="Cancel interview" onDone={onRefresh}/>}
    {booking.cancellation_note && <p>Cancellation reason: {booking.cancellation_note}</p>}
    {booking.no_show_note && <p>Attendance record: {booking.no_show_note}</p>}
    {booking.status==='declined' && booking.decline_note && <p>Offer declined: {booking.decline_note}</p>}
    {(staff || booking.access==='interviewer') && booking.end && new Date(booking.end)<new Date() && ['scheduled','in_progress'].includes(booking.status) &&
      <ActionReason path={path} version={booking.version} action="no_show" label="Record no-show" onDone={onRefresh}/>}
    {['owner','recruiter','interviewer','admin'].includes(booking.access) && booking.quote_id &&
      <Statement bookingId={booking._id} revision={revision}/>}
    {['owner','recruiter','candidate','interviewer','admin'].includes(booking.access) && <div className="role-flow-caution"><CaseForm bookingId={booking._id} onRefresh={onRefresh}/></div>}
    {oversight && <details className="recruit-disclosure" open={booking.status==='offered' && !booking.quote}><summary>Manage test quotation & settlement</summary><ResourceStatus resource={policies}/>{policies.data && <FinancialControls booking={booking} policies={policies.data.items} onRefresh={onRefresh}/>}</details>}
  </section>;
}

function nextStep(booking) {
  const staff=['owner','recruiter','admin'].includes(booking.access);
  if(booking.status==='invited')return 'The candidate must accept their verified-email invitation and share availability before scheduling.';
  if(['awaiting_assignment','declined'].includes(booking.status))return staff?'Book this student from an accepted interview batch. If none is available, publish interview work and accept an application first.':'The company will book your interview with the professional allocated to its interview batch.';
  if(booking.status==='offered')return booking.access==='interviewer'?'Review the role, rubric, schedule and approved compensation before accepting this offer.':!staff?'The company and professional are confirming this offer. Your schedule becomes confirmed after the professional accepts.':!booking.quote?'Next: a platform administrator creates an explicit test quotation for this assignment.':!booking.quote.approved_at?'Next: the company owner approves the test quotation.':'The professional must accept this offer to confirm the schedule.';
  if(['scheduled','in_progress'].includes(booking.status)){
    if(booking.access==='interviewer' && booking.interviewer_joined_at)return booking.candidate_joined_at?'Both participants confirmed attendance. Finish the call in the meeting app, then submit the professional evaluation below.':'Your attendance is confirmed. Wait for the candidate to confirm attendance before submitting the evaluation.';
    if(booking.access==='candidate' && booking.candidate_joined_at)return 'Your attendance is confirmed. End the call in the meeting app when finished. The interviewer submits the evaluation, and the company releases your feedback.';
    return staff?'The schedule is confirmed. Participants join through the company meeting link and confirm attendance. The assigned professional then submits the evaluation.':'Open the company meeting at the agreed time, then confirm your attendance here. End the call in the meeting app when finished.';
  }
  if(booking.status==='correction_requested')return booking.access==='interviewer'?'Revise the evaluation using the company correction note. The previous submitted revision stays in the record.':'The interviewer is revising the evaluation. Previously released feedback stays available.';
  if(booking.status==='evaluated')return staff?'Next: review the evidence, approve it or request a correction. Then record a decision and release feedback.':'The company is reviewing the submitted evaluation.';
  if(booking.status==='reviewed')return staff?(booking.feedback_up_to_date?'Reviewed feedback is released. You can record or update the company decision below; release feedback again after changing that decision.':'Record your final-round shortlist or hiring decision. Release the reviewed feedback when appropriate.'):'The interview is complete. Feedback is available when the company releases it.';
  return 'This interview has ended. Contact the company or raise a support case if the outcome needs review.';
}
