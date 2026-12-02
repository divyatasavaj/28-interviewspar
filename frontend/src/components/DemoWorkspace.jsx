import {useEffect,useState} from 'react';
import {clearToken,login,setToken} from '../api/auth';
import '../styles/demo-workspace.css';

const accounts=[
  ['Student','student@example.com','/dashboard'],
  ['Company','company@example.com','/recruitment?view=organizations'],
  ['Interviewer','interviewer@example.com','/recruitment?view=professional'],
  ['Candidate','candidate@example.com','/recruitment?view=inbox'],
  ['College','college@example.com','/recruitment?view=organizations'],
  ['Admin','admin@example.com','/recruitment?view=admin'],
  ['Read-only teammate','viewer@example.com','/recruitment?view=organizations'],
  ['Pending interviewer','pending@example.com','/recruitment?view=professional'],
  ['Unverified account','unverified@example.com','/account?tab=profile'],
];

function DemoControls() {
  const [open,setOpen]=useState(false),[busy,setBusy]=useState(''),[error,setError]=useState('');
  useEffect(()=>{
    document.documentElement.dataset.demoWorkspace='true';
    const title=document.title;
    document.title='DEMO · '+title;
    return()=>{delete document.documentElement.dataset.demoWorkspace;document.title=title;};
  },[]);
  async function switchRole(email,path){
    if(busy)return;
    setBusy(email);setError('');
    try{
      const result=await login(email,'Practice123');
      clearToken();setToken(result.token);
      // Reload the workspace so no private data from another demo role remains.
      window.location.assign(path);
    }catch(failure){setError(failure.message+' Restart the demo with --refresh-logins to restore its test accounts.');setBusy('');}
  }
  return <aside className="demo-workspace-bar" aria-label="Demo workspace">
    <p><strong>DEMO</strong><span>Fictional people, results and test payments.</span></p>
    <button type="button" aria-expanded={open} aria-controls="demo-account-menu" onClick={()=>setOpen(value=>!value)}>{open?'Close accounts':'Switch demo role'}</button>
    {open && <section className="demo-account-menu" id="demo-account-menu" aria-labelledby="demo-account-title">
      <h2 id="demo-account-title">Try another role</h2><p>Each tab keeps its own login. Switching clears this tab’s unsent demo drafts. All passwords: <code>Practice123</code></p>
      <div className="demo-account-options">{accounts.map(([label,email,path])=><button type="button" key={email} disabled={Boolean(busy)} onClick={()=>switchRole(email,path)}>
        <strong>{busy===email?'Signing in…':label}</strong><small>{email}</small>
      </button>)}</div>
      {error && <p role="alert">{error}</p>}
    </section>}
  </aside>;
}

export default function DemoWorkspace(){
  return import.meta.env.VITE_DEMO_MODE==='true'?<DemoControls/>:null;
}
