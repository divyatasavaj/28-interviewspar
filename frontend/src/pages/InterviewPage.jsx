import {useEffect,useRef,useState} from 'react';
import {Link,useNavigate,useParams} from 'react-router-dom';
import {apiRequest,answerInterview} from '../api/auth';
import {useInterviewCall} from '../hooks/useInterviewCall';
import CallRoom from '../components/interview/CallRoom';
import {clearCodeDraft} from '../utils/codeDraft';

export default function InterviewPage(){
  const {sessionId}=useParams(); const navigate=useNavigate();
  const [loadRevision,setLoadRevision]=useState(0);
  const [session,setSession]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
  const started=useRef(Date.now()),requestId=useRef(null),gate=useRef(false);
  const question=session?.current_question;
  const call=useInterviewCall(question,()=>{requestId.current=null;});
  useEffect(()=>{
    let alive=true; setSession(null); setError('');
    apiRequest(`/interview/${sessionId}/voice`,{method:'POST'}).then(s=>{
      if(s.status==='completed')clearCodeDraft(sessionId);
      if(alive)setSession(s);
    }).catch(e=>{if(alive)setError(e.message);});
    return()=>{alive=false;};
  },[sessionId,loadRevision]);
  useEffect(()=>{started.current=Date.now();requestId.current=null;},[sessionId,question?.id]);
  function accept(next){clearCodeDraft(sessionId);setSession(next);requestId.current=null;if(next.status==='completed')navigate(`/interview/${sessionId}/report`,{replace:true});}
  async function submit(skipped=false, solution=null){
    if(gate.current)return; gate.current=true; setBusy(true); setError('');
    try{
      const coding=question.hands_on;
      const delivery=coding ? null : await call.finishAnswer();
      if(!coding && !skipped && !delivery?.transcript?.trim())throw new Error('No spoken answer was captured. Check your microphone and speak again.');
      requestId.current ||= crypto.randomUUID();
      accept(await answerInterview({session_id:sessionId,question_id:question.id,version:session.version,request_id:requestId.current,
        answer:skipped || coding ? '' : delivery.transcript,skipped,delivery:skipped?null:delivery,
        ...(coding && !skipped ? {...solution,coding_observation:call.codingObservation()} : {}),
        latency_ms:Math.max(0,Math.min(86400000,Date.now()-started.current))}));
    }catch(e){setError(e.message);if(e.status===409){try{setSession(await apiRequest(`/interview/${sessionId}`));requestId.current=null;}catch(reloadError){setError(reloadError.message);}}}
    finally{gate.current=false;setBusy(false);}
  }
  async function finish(){
    if(gate.current)return;gate.current=true;setBusy(true);call.leave();
    try{accept(await apiRequest(`/interview/${sessionId}/complete`,{method:'POST'}));}
    catch(e){setError(e.message);}finally{gate.current=false;setBusy(false);}
  }
  if(!session)return <main className="call-loading"><Link to="/dashboard">← Dashboard</Link>
    {error ? <><p role="alert">{error}</p><button className="spar-button" onClick={()=>setLoadRevision(value=>value+1)}>Retry opening interview</button></>
      : <p role="status">Opening your practice session…</p>}</main>;
  if(!question)return <main className="call-loading"><Link to={`/interview/${sessionId}/report`}>View completed interview report →</Link></main>;
  const last=session.answers?.at(-1);
  return <CallRoom call={call} question={question} sessionId={sessionId} hasCoding={session.coding_practice} codingOnly={session.coding_only} busy={busy} error={error}
    progress={session.progress} onSubmit={()=>submit()} onSkip={()=>submit(true)} onFinish={finish}
    onCodeChange={()=>{requestId.current=null;}} onCodeSubmit={solution=>submit(false,solution)}
    feedback={session.mode==='practice' && last && !last.skipped ? last.evaluation : null}/>;
}
