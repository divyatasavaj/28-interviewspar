import {useState} from 'react';
import {Link,useLocation} from 'react-router-dom';
import {dateLabel,localInput,request,text} from '../../utils/recruitment';

export function ResourceStatus({resource}) {
  const {pathname,search,hash}=useLocation();
  if(resource.status===401)return <p role="alert" className="recruit-error">Your session has ended. <Link className="text-action" to="/login" state={{returnTo:{pathname,search,hash}}}>Sign in again</Link></p>;
  if(resource.error)return <p role="alert" className="recruit-error">{resource.error} <button type="button" onClick={resource.retry}>Retry</button></p>;
  if(resource.loading && !resource.data)return <p role="status">Loading…</p>;
  return null;
}

export function Form({title,submit,onDone,children,button='Save',className=''}) {
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  const [error,setError]=useState('');
  async function save(event) {
    event.preventDefault();
    if(busy)return;
    const form=event.currentTarget;
    const values=new FormData(form);
    setBusy(true);setError('');setMessage('');
    try{
      const result=await submit(values);
      setMessage(!result?._id && result?.message || 'Saved.');
      onDone?.(result);
    }catch(failure){setError(failure.message);}
    finally{setBusy(false);}
  }
  return <form onSubmit={save} aria-label={title || button} className={'recruit-form '+className}>
    {title && <h3>{title}</h3>}
    <fieldset disabled={busy}>
      {children}
      <div className="recruit-form-footer"><button className="spar-button" type="submit">{busy?'Saving…':button}</button></div>
    </fieldset>
    {message && <p role="status" className="save-confirmation">{message}</p>}
    {error && <p role="alert" className="recruit-error">{error}</p>}
  </form>;
}

export function Field({label,name,type='text',required=true,children,...props}) {
  return <label className="recruit-field">{label}{children || <input name={name} type={type} required={required} {...props}/>}</label>;
}

export function Note({name='note',label='Reason / notes',minLength=5,required=true}) {
  return <Field label={label}><textarea name={name} required={required} minLength={minLength} maxLength={2000} rows={3}/></Field>;
}

export function AvailabilityFields({windows=[],prefix='window'}) {
  const [rows,setRows]=useState(()=>windows.length?windows.map((window,index)=>({...window,id:index})): [{id:0}]);
  return <div className="recruit-availability">
    <p className="recruit-help">All times use your local time zone: {Intl.DateTimeFormat().resolvedOptions().timeZone}.</p>
    {rows.map((row,index)=><div className="recruit-window" key={row.id}>
      <div className="recruit-fields">
        <Field label={'Window '+(index+1)+' · available from'} name={prefix+'_start'} type="datetime-local" defaultValue={localInput(row.start)}/>
        <Field label={'Window '+(index+1)+' · available until'} name={prefix+'_end'} type="datetime-local" defaultValue={localInput(row.end)}/>
      </div>
      {rows.length>1 && <button type="button" className="text-action" onClick={()=>setRows(current=>current.filter(item=>item.id!==row.id))}>Remove availability window {index+1}</button>}
    </div>)}
    {rows.length<24 && <button type="button" className="text-action" onClick={()=>setRows(current=>[...current,{id:Math.max(...current.map(item=>item.id))+1}])}>Add availability window</button>}
  </div>;
}

export function WindowList({windows=[]}) {
  return <ul className="recruit-windows">{windows.map((window,index)=><li key={index}>{dateLabel(window.start)} – {dateLabel(window.end)}</li>)}</ul>;
}

export function InvitationLink({result}) {
  const [copied,setCopied]=useState('');
  if(!result?.path)return null;
  const url=window.location.origin+result.path;
  async function copy(){
    try{await navigator.clipboard.writeText(url);setCopied('Link copied.');}
    catch{setCopied('Select the link and copy it manually.');}
  }
  return <div className="recruit-invite-link">
    <p>{result.message || 'Private invitation link'} · Expires {dateLabel(result.expires_at)}</p>
    <label>Recipient invitation link<input readOnly value={url} onFocus={event=>event.target.select()}/></label>
    <button type="button" className="text-action" onClick={copy}>Copy private link</button>
    {copied && <p role="status">{copied}</p>}
  </div>;
}

export function SimpleAction({path,body,label,onDone}) {
  return <Form submit={()=>request(path,body)} onDone={onDone} button={label}/>;
}

export function ActionReason({path,version,action,label,onDone,minLength=5}) {
  return <details className="recruit-disclosure"><summary>{label}</summary>
    <Form submit={form=>request(path,{version,action,note:text(form,'note')})} onDone={onDone} button={label}>
      <Note minLength={minLength}/>
    </Form>
  </details>;
}
