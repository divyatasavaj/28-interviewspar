import {useEffect,useState} from 'react';
import {apiRequest,setToken} from '../api/auth';

const control='mt-1 w-full rounded-xl border border-gray-300 p-3';

export function FactorSetup({challenge='',onComplete}) {
  const [password,setPassword]=useState(''),[setup,setSetup]=useState(null),[code,setCode]=useState('');
  const [result,setResult]=useState(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function send(event){
    event.preventDefault();if(busy)return;setBusy(true);setError('');
    try{
      const body={current_password:password,challenge_token:challenge,...(setup?{code}:{})};
      const value=await apiRequest('/auth/security/'+(setup?'confirm':'enroll'),{method:'POST',body:JSON.stringify(body)});
      if(setup){setResult(value);setPassword('');setSetup(null);setCode('');}else setSetup(value);
    }catch(failure){setError(failure.message);}finally{setBusy(false);}
  }
  async function finish(){
    if(busy)return;setBusy(true);setError('');
    try{setToken(result.access_token);await onComplete(result);setResult(null);}
    catch(failure){setError(failure.message);}finally{setBusy(false);}
  }
  if(result)return <section className="space-y-3" aria-label="Recovery codes"><p className="font-semibold">Save these recovery codes somewhere private.</p><p className="text-sm">Each code works once if you lose your authenticator. They are shown only now.</p>
    <pre className="rounded-xl bg-gray-50 p-4 text-sm whitespace-pre-wrap">{result.recovery_codes.join('\n')}</pre>
    <button type="button" className="spar-button" disabled={busy} onClick={finish}>I saved my codes · Continue</button>{error && <p role="alert" className="text-sm text-red-700">{error}</p>}
  </section>;
  return <form className="space-y-3" onSubmit={send}>
    {!challenge && <label className="block text-sm">Current password<input className={control} type="password" autoComplete="current-password" value={password} onChange={event=>setPassword(event.target.value)} required maxLength={72}/></label>}
    {setup && <>
      <p className="text-sm">In your authenticator app, choose “Add account” and enter this setup key:</p><p className="select-all break-all rounded-xl bg-gray-50 p-3 font-mono text-sm">{setup.secret}</p>
      <a className="text-action" href={setup.uri}>Open installed authenticator</a>
      <label className="block text-sm">Six-digit authenticator code<input className={control} autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" value={code} onChange={event=>setCode(event.target.value)} required/></label>
    </>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    <button disabled={busy} className="spar-button" type="submit">{busy?'Checking…':setup?'Confirm two-step sign-in':'Set up authenticator'}</button>
  </form>;
}

export default function AccountSecurity() {
  const [state,setState]=useState(null),[revision,setRevision]=useState(0),[error,setError]=useState('');
  const [disable,setDisable]=useState(false),[recovery,setRecovery]=useState(null),[operation,setOperation]=useState('recovery-codes'),[password,setPassword]=useState(''),[code,setCode]=useState(''),[busy,setBusy]=useState(false);
  useEffect(()=>{let active=true;apiRequest('/auth/security').then(value=>{if(active)setState(value);}).catch(failure=>{if(active)setError(failure.message);});return()=>{active=false;};},[revision]);
  async function remove(event){event.preventDefault();if(busy)return;setBusy(true);setError('');try{const result=await apiRequest('/auth/security/'+operation,{method:'POST',body:JSON.stringify({current_password:password,code})});setToken(result.access_token);setRecovery(result.recovery_codes || null);setDisable(false);setPassword('');setCode('');setRevision(value=>value+1);}catch(failure){setError(failure.message);}finally{setBusy(false);}}
  return <section className="mt-6 border-t border-gray-100 pt-5"><h3 className="font-semibold">Two-step sign-in</h3>
    {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
    {state && <><p className="my-3 text-sm text-gray-600">{state.enabled?'Enabled · '+state.recovery_codes_remaining+' recovery codes left.':'Use an authenticator code after your password.'}</p>
      {!state.enabled && (state.setup_available?<details><summary className="text-action">Enable two-step sign-in</summary><FactorSetup onComplete={()=>setRevision(value=>value+1)}/></details>:<p className="text-sm text-gray-500">The platform operator needs to configure account security before setup is available.</p>)}
      {recovery && <section aria-label="New recovery codes"><p className="text-sm">Save these once-only codes privately. The old recovery codes no longer work.</p><pre className="rounded-xl bg-gray-50 p-3 text-sm">{recovery.join('\n')}</pre><button className="text-action" type="button" onClick={()=>setRecovery(null)}>I saved these codes</button></section>}
      {state.enabled && <button className="text-action" type="button" onClick={()=>setDisable(value=>!value)}>Manage recovery & two-step sign-in</button>}
      {state.enabled && state.required && <p className="text-sm text-gray-500">Two-step sign-in is required for administrators.</p>}
      {disable && <form className="mt-3 space-y-3" onSubmit={remove}><label className="block text-sm">Action<select className={control} value={operation} onChange={event=>setOperation(event.target.value)}><option value="recovery-codes">Replace recovery codes</option>{!state.required && <option value="disable">Disable two-step sign-in</option>}</select></label><label className="block text-sm">Current password<input className={control} type="password" autoComplete="current-password" required value={password} onChange={event=>setPassword(event.target.value)}/></label>
        <label className="block text-sm">Authenticator or unused recovery code<input className={control} autoComplete="one-time-code" required value={code} onChange={event=>setCode(event.target.value)}/></label><button className="spar-button" disabled={busy}>{operation==='disable'?'Disable two-step sign-in':'Replace recovery codes'}</button></form>}
    </>}
  </section>;
}
