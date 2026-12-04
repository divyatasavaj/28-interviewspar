import {useState} from 'react';
import {Link} from 'react-router-dom';
import {dateLabel,request} from '../../utils/recruitment';
import {Field,Form,ResourceStatus} from './shared';
import {useResource} from './useRecruitmentResource';

function UpdateList({revision,onOpen,onChange}) {
  const [offset,setOffset]=useState(0),[local,setLocal]=useState(0);
  const [error,setError]=useState('');
  const resource=useResource('/notifications?offset='+offset,revision+':'+local);
  const settings=useResource('/notification-settings',local);
  async function markRead(id){
    setError('');
    try{await request('/notifications/'+id+'/read',{});setLocal(value=>value+1);onChange?.();}
    catch(failure){setError(failure.message);}
  }
  return <>
    <ResourceStatus resource={resource}/>
    {error && <p role="alert" className="recruit-error">{error}</p>}
    {resource.data && <>
      {!resource.data.items.length && <p>No updates on this page. Requests, booking changes and released feedback appear here.</p>}
      <ul className="recruit-updates-list">{resource.data.items.map(item=><li key={item._id} className={item.read_at?'':'recruit-update-unread'}>
        <div><strong>{item.title}</strong><span className="recruit-help">{dateLabel(item.created_at)}{!item.read_at?' · Unread':''}</span></div>
        <p>{item.message}</p>
        {item.email_state==='failed' && <p className="recruit-help">Email delivery failed. This update remains available here.</p>}
        {item.email_state==='pending' && <p className="recruit-help">Email queued; delivery depends on this installation’s email service.</p>}
        <div className="recruit-inline-actions">{item.path && <Link className="text-action" to={item.path}>Review update</Link>}{item.booking_id && <button type="button" className="text-action" onClick={()=>onOpen(item.booking_id)}>Open interview</button>}
          {!item.read_at && <button type="button" className="text-action" onClick={()=>markRead(item._id)}>Mark as read</button>}</div>
      </li>)}</ul>
      <nav className="recruit-inline-actions" aria-label="Update pages"><button className="text-action" type="button" disabled={!offset || resource.loading} onClick={()=>setOffset(value=>Math.max(0,value-20))}>Previous updates</button>
        <button className="text-action" type="button" disabled={!resource.data.has_more || resource.loading} onClick={()=>setOffset(value=>value+20)}>Next updates</button></nav>
    </>}
    <ResourceStatus resource={settings}/>
    {settings.data && <details className="recruit-disclosure"><summary>Email preferences</summary><Form key={String(settings.data.email_enabled)} title="Interview email updates" button="Save email preference"
      submit={form=>request('/notification-settings',{email_enabled:form.get('email_enabled')==='on'},'PUT')} onDone={()=>setLocal(value=>value+1)}>
      <Field label="Also email me booking changes and feedback updates"><input type="checkbox" name="email_enabled" defaultChecked={settings.data.email_enabled} disabled={!settings.data.email_verified}/></Field>
      {!settings.data.email_verified && <p>Verify your email before enabling delivery.</p>}
      {!settings.data.email_available && <p className="recruit-help">Email delivery is not configured on this installation. Updates remain available here.</p>}
      <p className="recruit-help">Email updates start with new activity after you enable them. You can turn them off here.</p>
    </Form></details>}
  </>;
}

export default function Notifications({revision,onOpen,onChange}) {
  const [open,setOpen]=useState(false);
  return <section className="recruit-panel"><button type="button" className="text-action" aria-expanded={open} aria-controls="recruitment-updates" onClick={()=>setOpen(value=>!value)}>{open?'Hide updates':'Updates'}</button><p className="recruit-help">Invitations, booking changes and feedback in one place.</p>
    {open && <div id="recruitment-updates"><h2>Interview updates</h2><p>Follow proposed times, confirmations, cancellations, and released feedback.</p><UpdateList revision={revision} onOpen={onOpen} onChange={onChange}/></div>}
  </section>;
}
