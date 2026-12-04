import {useState} from 'react';
import {Link} from 'react-router-dom';
import {Field,Form,InvitationLink,ResourceStatus} from './shared';
import {dateLabel,request,text} from '../../utils/recruitment';
import {useResource} from './useRecruitmentResource';

export function ActionSummary({revision}) {
  const resource=useResource('/action-summary',revision);
  if(resource.error)return <p role="alert">Pending actions could not be loaded. <button type="button" className="text-action" onClick={resource.retry}>Retry</button></p>;
  if(!resource.data)return null;
  const {total,actions,unread}=resource.data;
  return <section className="recruit-panel recruit-action-summary" aria-label="Your next steps"><h2>{total?'Needs your attention':'No pending requests'}</h2>
    {actions.length>0 && <ul className="recruit-list">{actions.map((item,index)=><li key={item.path+item.label+index}><Link className="text-action" to={item.path}>{item.label} ({item.count})</Link></li>)}</ul>}
    {unread>0 && <p className="recruit-help">{unread} unread {unread===1?'update':'updates'}. Open Updates to read them.</p>}
  </section>;
}

export function CollegeImport({organization,onRefresh}) {
  const [csv,setCsv]=useState(''),[preview,setPreview]=useState(null),[result,setResult]=useState(null),[fileError,setFileError]=useState('');
  const [importId,setImportId]=useState(()=>crypto.randomUUID());
  function change(value){setCsv(value);setPreview(null);setResult(null);setImportId(crypto.randomUUID());}
  async function loadFile(event){
    const file=event.target.files?.[0];if(!file)return;
    setFileError('');try{if(file.size>256000)throw new Error('CSV must be smaller than 256 KB.');change(await file.text());}catch(error){setFileError(error.message);}
  }
  const path='/organizations/'+organization._id+'/students/';
  return <details className="recruit-panel recruit-disclosure"><summary>Import students from CSV</summary>
    <p>Use name,email headers. Preview up to 100 students; fix every error before confirming.</p>
    <Field label="Student CSV file"><input type="file" accept=".csv,text/csv" onChange={loadFile}/></Field>
    {fileError && <p role="alert">{fileError}</p>}
    <Form submit={()=>request(path+'import-preview',{csv})} onDone={value=>{setPreview(value);setResult(null);}} button="Preview students">
      <Field label="Student CSV content"><textarea required value={csv} onChange={event=>change(event.target.value)} maxLength={256000} rows={5} placeholder={'name,email\nStudent Name,student@example.com'}/></Field>
    </Form>
    {preview && <section aria-label="CSV preview"><h3>{preview.valid} ready · {preview.errors} errors</h3>
      <div className="recruit-table-wrap"><table className="recruit-table"><thead><tr><th>Row</th><th>Name</th><th>Email</th><th>Check</th></tr></thead><tbody>{preview.items.map(row=><tr key={row.row}><td>{row.row}</td><td>{row.name}</td><td>{row.email}</td><td>{row.error || 'Ready'}</td></tr>)}</tbody></table></div>
      {preview.can_import && !result && <Form submit={()=>request(path+'import',{csv,checksum:preview.checksum,request_id:importId})} onDone={value=>{setResult(value);onRefresh(value);}} button={'Confirm '+preview.total+' invitations'}>
        <p>Students receive placement invitations and choose whether to join. Email is sent only when you select Send email.</p>
      </Form>}
    </section>}
    {result && <><p role="status">{result.message}</p>{result.invitations.map(item=><InvitationLink key={item.id} result={item}/>)}</>}
  </details>;
}

export function PlacementControls({item,onRefresh}) {
  return <article className="recruit-panel"><h3>{item.college_name || 'College placements'}</h3><p>Participation: {item.status} · Screening: {item.screening.replaceAll('_',' ')}</p>
    {item.status==='accepted' ? <>
      <Form key={item.version} submit={form=>request('/students/'+item._id+'/consent',{version:item.version,action:'update_sharing',share_with_employers:form.has('share')},'PUT')} onDone={onRefresh} button="Save sharing choice">
        <label className="recruit-checkbox"><input type="checkbox" name="share" defaultChecked={item.share_with_employers}/>Allow future referrals to this college’s employer partners</label>
        <p className="recruit-help">Turning this off stops new referrals. Companies already invited keep their interview records.</p>
      </Form>
      <details className="recruit-disclosure"><summary>Leave this college’s placements</summary>
        <Form submit={form=>request('/students/'+item._id+'/consent',{version:item.version,action:'withdraw',confirmed:form.has('confirm')},'PUT')} onDone={onRefresh} button="Leave placements">
          <p>This stops new referrals and this college’s access to your interview progress and feedback. Your separately accepted company interviews continue.</p>
          <label className="recruit-checkbox"><input type="checkbox" name="confirm" required/>I want to leave this placement roster.</label>
        </Form>
      </details>
    </>:<p className="recruit-help">{item.status==='withdrawn'?'You left this roster. The college can no longer see your interview progress. Contact the placement team if you want to rejoin.':'Accept your placement invitation to choose sharing permissions.'}</p>}
  </article>;
}

export function OwnershipHandover({organization,revision,onRefresh}) {
  const resource=useResource('/organizations/'+organization._id+'/ownership-transfer',revision);
  const row=resource.data?.transfer;
  const pending=row?.status==='pending' && new Date(row.expires_at).getTime()>Date.now();
  if(resource.data && !row && organization.access!=='owner')return null;
  // Ownership changes are always made by the people named in the request.
  return <details className="recruit-panel recruit-disclosure"><summary>Organization ownership</summary><ResourceStatus resource={resource}/>
    {row && <p>Handover to {row.recipient_email}: {row.status} · Expires {dateLabel(row.expires_at)}</p>}
    {pending && <Form submit={form=>request('/organizations/'+organization._id+'/ownership-transfer/respond',{
      version:row.version,action:text(form,'action'),current_password:text(form,'password'),
    })} onDone={onRefresh} button="Confirm handover action">
      <Field label="Handover action"><select name="action">{organization.access==='owner'?<option value="cancel">Cancel handover</option>:<><option value="accept">Accept ownership</option><option value="decline">Decline</option></>}</select></Field>
      {organization.access!=='owner' && <Field label="Your current password (required to accept)" name="password" type="password" autoComplete="current-password" required={false}/>}
    </Form>}
    {organization.access==='owner' && !pending && <Form submit={form=>request('/organizations/'+organization._id+'/ownership-transfer',{
      recipient_email:text(form,'email'),current_password:text(form,'password'),
    })} onDone={onRefresh} button="Request ownership handover">
      <Field label="Verified teammate email" name="email" type="email"/>
      <Field label="Your current password" name="password" type="password" autoComplete="current-password"/>
      <p className="recruit-help">Invite the new owner to your team first. They must accept this handover within 48 hours. You become a recruiter after acceptance.</p>
    </Form>}
  </details>;
}

export function WorkflowSettings({revision,onRefresh}) {
  const resource=useResource('/workflow-policy',revision);
  return <details className="recruit-panel recruit-disclosure"><summary>Request timing & reminders</summary><ResourceStatus resource={resource}/>
    {resource.data && <Form key={resource.data.version} submit={form=>request('/workflow-policy',{
      version:resource.data.version,response_days:Number(form.get('days')),reminder_after_hours:Number(form.get('after')),reminder_repeat_hours:Number(form.get('repeat')),reminders_enabled:form.has('enabled'),
    },'PUT')} onDone={onRefresh} button="Save request settings">
      <div className="recruit-fields"><Field label="Response target (days)" name="days" type="number" min={1} max={90} defaultValue={resource.data.response_days}/><Field label="First reminder after (hours)" name="after" type="number" min={1} max={720} defaultValue={resource.data.reminder_after_hours}/><Field label="Repeat every (hours)" name="repeat" type="number" min={12} max={720} defaultValue={resource.data.reminder_repeat_hours}/></div>
      <label className="recruit-checkbox"><input type="checkbox" name="enabled" defaultChecked={resource.data.reminders_enabled}/>Enable request reminders</label>
      <p className="recruit-help">Response targets guide both teams. They never approve, decline, or end requests automatically.</p>
    </Form>}
  </details>;
}
