import {Field,ResourceStatus} from './shared';
import {useBookingList} from './useBookingList';
import {dateLabel,statusLabel} from '../../utils/recruitment';
import {bookingStatuses} from '../../utils/recruitmentListings';

export function bookingActionLabel(item) {
  const staff=['owner','recruiter','admin'].includes(item.access);
  if(staff && ['awaiting_assignment','declined'].includes(item.status))return 'Book accepted interview work';
  if(staff && item.status==='evaluated')return 'Review evaluation';
  if(staff && item.status==='reviewed')return item.feedback_up_to_date?'View decision':'Decide & release feedback';
  if(staff && item.status==='invited')return 'View invitation';
  if(staff && item.status==='offered')return !item.quote && item.access==='admin'?'Prepare quotation':item.quote && !item.quote.approved_at && item.access==='owner'?'Approve quotation':'View assignment status';
  if(item.access==='interviewer' && item.status==='offered')return 'Review interview offer';
  if(item.access==='interviewer' && item.status==='correction_requested')return 'Update evaluation';
  if(item.access==='interviewer' && item.status==='in_progress')return 'Submit evaluation';
  if(['candidate','interviewer'].includes(item.access) && item.status==='scheduled')return 'Join interview';
  if(['candidate','college'].includes(item.access) && item.feedback_released)return 'View released feedback';
  return 'Open interview';
}

export function BookingTable({items=[],onOpen}) {
  if(!items.length)return <p className="recruit-empty">No interviews in this view yet.</p>;
  return <div className="recruit-table-wrap" role="region" aria-label="Recruitment interviews" tabIndex={0}>
    <table className="recruit-table"><thead><tr><th>Candidate / opening</th><th>Progress</th><th>Schedule</th><th>Decision</th><th>Action</th></tr></thead>
      <tbody>{items.map(item=><tr key={item._id}>
        <td><strong>{item.candidate_name}</strong><small>{item.job_snapshot.title} · {item.round_label}</small></td>
        <td>{statusLabel(item.status)}</td><td>{dateLabel(item.start)}</td><td>{statusLabel(item.decision)}</td>
        <td><button type="button" className="text-action" onClick={()=>onOpen(item._id)}>{bookingActionLabel(item)}</button></td>
      </tr>)}</tbody>
    </table>
  </div>;
}

export function BookingFilters({filters,setFilters,loading=false}) {
  const update=values=>setFilters(current=>({...current,...values,offset:0}));
  return <div className="recruit-booking-filters">
    <form className="recruit-inline-actions" aria-label="Search interviews" onSubmit={event=>{
      event.preventDefault();update({q:new FormData(event.currentTarget).get('q').trim()});
    }}>
      <Field label="Search interviews" name="q" type="search" required={false} maxLength={120} defaultValue={filters.q} placeholder="Name, role, company, or round"/>
      <button type="submit" className="text-action" disabled={loading}>Search</button>
    </form>
    <div className="recruit-fields">
      <Field label="Filter progress"><select value={filters.status} onChange={event=>update({status:event.target.value})}>
        <option value="all">All interviews</option>{bookingStatuses.map(value=><option key={value} value={value}>{statusLabel(value)}</option>)}
      </select></Field>
      <Field label="Sort interviews"><select value={filters.sort} onChange={event=>update({sort:event.target.value})}>
        <option value="upcoming">Upcoming first</option><option value="newest">Recently created</option>
      </select></Field>
    </div>
  </div>;
}

export function BookingPagination({resource,filters,setFilters}) {
  if(!resource.data)return null;
  const {total,items,has_more}=resource.data;
  return <nav className="recruit-inline-actions" aria-label="Interview pages">
    <span role="status">{items.length?`${filters.offset+1}–${filters.offset+items.length} of ${total} interviews`:total?`${total} matching interviews; no results on this page`:'0 interviews'}</span>
    <button type="button" className="text-action" disabled={resource.loading || filters.offset===0}
      onClick={()=>setFilters(current=>({...current,offset:Math.max(0,current.offset-25)}))}>Previous interviews</button>
    <button type="button" className="text-action" disabled={resource.loading || !has_more}
      onClick={()=>setFilters(current=>({...current,offset:current.offset+25}))}>Next interviews</button>
  </nav>;
}

export default function BookingList({path,revision,onOpen}) {
  const {resource,filters,setFilters}=useBookingList(path,revision);
  return <>
    <BookingFilters filters={filters} setFilters={setFilters} loading={resource.loading}/>
    <ResourceStatus resource={resource}/>
    {resource.data && <BookingTable items={resource.data.items} onOpen={onOpen}/>}
    <BookingPagination resource={resource} filters={filters} setFilters={setFilters}/>
  </>;
}
