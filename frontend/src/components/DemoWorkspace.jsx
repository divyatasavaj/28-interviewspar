import {useEffect,useState} from 'react';
import {clearToken,login,setToken} from '../api/auth';
import '../styles/demo-workspace.css';

const accounts=[
  ['Student','demo.student@example.com','/dashboard'],
  ['Company','demo.company@example.com','/recruitment?view=organizations'],
  ['Interviewer','demo.interviewer@example.com','/recruitment?view=professional'],
  ['Candidate','demo.candidate@example.com','/recruitment?view=inbox'],
  ['College','demo.college@example.com','/recruitment?view=organizations'],
  ['Admin','demo.admin@example.com','/recruitment?view=admin'],
  ['Read-only teammate','demo.teammate@example.com','/recruitment?view=organizations'],
  ['Pending interviewer','demo.pending-interviewer@example.com','/recruitment?view=professional'],
  ['Unverified account','demo.unverified@example.com','/account?tab=profile'],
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
      const result=await login(email,'DemoPass@123');
      clearToken();setToken(result.token);
      // Reload the workspace so no private data from another demo role remains.
      window.location.assign(path);
    }catch(failure){setError(failure.message+' Reset the demo if you changed its password.');setBusy('');}
  }
  return <aside className="demo-workspace-bar" aria-label="Demo workspace">
    <p><strong>DEMO</strong><span>Fictional people, results and test payments.</span></p>
    <button type="button" aria-expanded={open} aria-controls="demo-account-menu" onClick={()=>setOpen(value=>!value)}>{open?'Close accounts':'Switch demo role'}</button>
    {open && <section className="demo-account-menu" id="demo-account-menu" aria-labelledby="demo-account-title">
      <h2 id="demo-account-title">Try another role</h2><p>Each tab keeps its own login. Switching clears this tab’s unsent demo drafts. All passwords: <code>DemoPass@123</code></p>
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
