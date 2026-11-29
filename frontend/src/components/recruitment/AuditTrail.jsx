import {useState} from 'react';
import {ResourceStatus} from './shared';
import {dateLabel,statusLabel} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';

export default function AuditTrail({orgId,revision}) {
  const [open,setOpen]=useState(false);
  const resource=useResource(open?(orgId?'/organizations/'+orgId+'/audit':'/audit'):null,revision);
  return <details className="recruit-panel recruit-disclosure" onToggle={event=>setOpen(event.currentTarget.open)}>
    <summary>{orgId?'Organization activity history':'Platform audit history'}</summary>
    <p>Recent recorded actions are shown below. Financial events are marked as tests.</p>
    <ResourceStatus resource={resource}/>
    {!resource.data?.items.length && !resource.loading && <p>No activity to display.</p>}
    <ol>{resource.data?.items.map(event=><li key={event._id}>
      <strong>{statusLabel(event.event)}</strong> · {dateLabel(event.created_at)}
      <small>Record {event.entity_id} · Actor {event.actor_id}</small>
      {event.details.note && <p>{event.details.note}</p>}
    </li>)}</ol>
  </details>;
}
