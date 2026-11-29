import {useState} from 'react';
import {dateLabel,request,text} from '../../utils/recruitment';
import {Field,Form,ResourceStatus} from './shared';
import {useResource} from './useRecruitmentResource';

const dimensions=[['evidence_quality','Evidence quality'],['job_relevance','Relevance to the role'],['professionalism','Professionalism']];

function ReviewContent({booking,onRefresh}) {
  const resource=useResource('/bookings/'+booking._id+'/quality-review',booking.version);
  const staff=['owner','recruiter','admin'].includes(booking.access);
  const revision=booking.evaluation?.revision;
  return <section className="recruit-panel"><h3>Interviewer quality review</h3>
    <p className="recruit-help">Review the interviewer’s work using specific evidence. These private reviews support coaching; they do not score the candidate.</p>
    <ResourceStatus resource={resource}/>
    {resource.data?.review && <><p>Recorded {dateLabel(resource.data.review.created_at)} · Evaluation revision {resource.data.review.evaluation_revision}</p>
      <dl className="recruit-quality-dimensions">{dimensions.map(([key,label])=><div key={key}><dt>{label}</dt><dd>{resource.data.review[key]} / 5</dd></div>)}</dl><p>{resource.data.review.note}</p></>}
    {resource.data && !resource.data.review && (staff && booking.status==='reviewed'?<Form key={revision} button="Save interviewer quality review" submit={form=>request('/bookings/'+booking._id+'/quality-review',{
      version:booking.version,evaluation_revision:revision,note:text(form,'note'),...Object.fromEntries(dimensions.map(([key])=>[key,Number(form.get(key))])),
    })} onDone={result=>{resource.retry();onRefresh?.(result);}}>
      <div className="recruit-fields">{dimensions.map(([key,label])=><Field key={key} label={label}><select name={key} required defaultValue=""><option value="">Choose from observed work</option>{[1,2,3,4,5].map(value=><option key={value} value={value}>{value} / 5</option>)}</select></Field>)}</div>
      <Field label="Evidence supporting these ratings"><textarea name="note" required minLength={20} maxLength={2000} rows={3}/></Field>
    </Form>:<p>No quality review has been recorded for this evaluation revision.</p>)}
  </section>;
}

export default function QualityReview({booking,onRefresh}) {
  if(!booking.evaluation || !['owner','recruiter','viewer','admin','interviewer'].includes(booking.access))return null;
  return <ReviewContent booking={booking} onRefresh={onRefresh}/>;
}

export function QualitySummary({admin=false,revision=0}) {
  const [offset,setOffset]=useState(0);
  const resource=useResource(admin?'/quality?offset='+offset:'/professional/quality',revision);
  return <section className="recruit-panel"><h2>{admin?'Interviewer quality oversight':'Your interviewer quality'}</h2>
    <p className="recruit-help">Latest company review per interview. Averages describe observed work and are not an automatic ranking.</p><ResourceStatus resource={resource}/>
    {resource.data && <>
      {!resource.data.items.length && <p>No company quality reviews yet.</p>}
      {resource.data.items.map(item=><article key={item._id} className="recruit-disclosure"><h3>{item.name}</h3><p>{item.review_count} reviewed interview{item.review_count===1?'':'s'} · Latest {dateLabel(item.last_review_at)}</p>
        <dl className="recruit-quality-dimensions">{dimensions.map(([key,label])=><div key={key}><dt>{label}</dt><dd>{Number(item[key]).toFixed(1)} / 5</dd></div>)}</dl></article>)}
      {admin && <nav className="recruit-inline-actions" aria-label="Quality review pages"><button className="text-action" disabled={!offset || resource.loading} onClick={()=>setOffset(value=>Math.max(0,value-20))}>Previous reviewers</button><button className="text-action" disabled={!resource.data.has_more || resource.loading} onClick={()=>setOffset(value=>value+20)}>Next reviewers</button></nav>}
    </>}
  </section>;
}
