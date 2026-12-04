import {useState} from 'react';
import {apiRequest} from '../api/auth';

export default function DeletionControls({request,canManage,mine,onSaved}) {
  const [plan,setPlan]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const control='mt-1 w-full rounded-xl border border-gray-300 p-3';
  if(request.kind!=='deletion' || ['resolved','declined'].includes(request.status))return null;
  async function load(){setError('');setBusy(true);try{setPlan(await apiRequest('/policies/requests/'+request._id+'/deletion-plan'));}catch(failure){setError(failure.message);}finally{setBusy(false);}}
  async function action(event,path,body){event.preventDefault();if(busy)return;setError('');setBusy(true);try{const result=await apiRequest('/policies/requests/'+request._id+'/'+path,{method:path==='retention-hold'?'PUT':'POST',body:JSON.stringify({version:request.version,...body})});setPlan(null);onSaved(result.message);}catch(failure){setError(failure.message);}finally{setBusy(false);}}
  return <section className="mt-4 border-t border-gray-200 pt-4 space-y-3"><h4 className="font-semibold">Account deletion review</h4>
    <button className="text-action" type="button" disabled={busy} onClick={load}>Review deletion plan</button>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {plan && <><p className="text-sm text-gray-600">{plan.retention_notice}</p>
      {plan.blockers.length>0 && <ul className="list-disc pl-5 text-sm text-amber-800">{plan.blockers.map(message=><li key={message}>{message}</li>)}</ul>}
      <p className="text-sm">Private records to remove: {Object.values(plan.private_records || {}).reduce((sum,value)=>sum+value,0)}. Completed interview records retained for review: {plan.retained_records}.</p>
      {mine && !request.deletion_confirmed_at && !plan.blockers.length && <form className="space-y-3" onSubmit={event=>{const form=new FormData(event.currentTarget);action(event,'confirm-deletion',{current_password:form.get('password'),confirmation:form.get('confirmation')});}}>
        <p className="text-sm">This deletes your whole account after administrator review. New activity pauses once you confirm. For a single record, use that record’s delete action or ask support.</p>
        <label className="block text-sm">Current password<input className={control} name="password" type="password" autoComplete="current-password" required/></label>
        <label className="block text-sm">Type DELETE MY ACCOUNT<input className={control} name="confirmation" pattern="DELETE MY ACCOUNT" required/></label>
        <button className="spar-button" disabled={busy}>Confirm account deletion request</button>
      </form>}
      {mine && request.deletion_confirmed_at && <form onSubmit={event=>action(event,'cancel-deletion',{})}><p className="text-sm">Your deletion is confirmed and waiting for review.</p><button className="text-action" disabled={busy}>Cancel deletion & resume account</button></form>}
      {canManage && <>
        <details><summary className="text-action">Retention hold</summary><form className="space-y-3" onSubmit={event=>{const form=new FormData(event.currentTarget);action(event,'retention-hold',{active:form.get('active')==='true',reason:form.get('reason')});}}>
          <label className="block text-sm">Hold action<select className={control} name="active"><option value="true">Place hold</option><option value="false">Remove hold</option></select></label>
          <label className="block text-sm">Reason visible to requester<textarea name="reason" className={control} minLength={20} maxLength={2000} required/></label><button className="spar-button" disabled={busy}>Save hold record</button>
        </form></details>
        {request.deletion_confirmed_at && !plan.blockers.length && <form className="space-y-3" onSubmit={event=>{const form=new FormData(event.currentTarget);action(event,'execute-deletion',{plan_hash:plan.plan_hash,retention_reason:form.get('retention'),narrative_reviewed:form.has('reviewed')});}}>
          <label className="block text-sm">Retention policy and evidence review<textarea className={control} name="retention" minLength={20} maxLength={2000} required placeholder="Record the applicable policy, retained records and review outcome."/></label>
          <label className="flex gap-2 text-sm"><input type="checkbox" name="reviewed" required/>I reviewed retained narrative evidence for identifying details, removed unnecessary personal information, and checked the applicable retention policy.</label>
          <button className="spar-button" disabled={busy}>Complete confirmed account deletion</button>
        </form>}
      </>}
    </>}
  </section>;
}
