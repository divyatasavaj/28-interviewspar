import {useEffect,useRef,useState} from 'react';
import {Link,useNavigate,useParams} from 'react-router-dom';
import {apiRequest,answerInterview} from '../api/auth';
import {useInterviewCall} from '../hooks/useInterviewCall';
import CallRoom from '../components/interview/CallRoom';
import {clearSpokenDraft} from '../utils/spokenDraft';
import {clearCodeDraft,readCodeDraft} from '../utils/codeDraft';

export default function InterviewPage(){
  const {sessionId}=useParams();
  const navigate=useNavigate();
  const [loadRevision,setLoadRevision]=useState(0);
  const [session,setSession]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const [finishOpen,setFinishOpen]=useState(false);
  const [hasCodeDraft,setHasCodeDraft]=useState(false);
  const started=useRef(Date.now()),requestId=useRef(null),gate=useRef(false);
  const finishDialog=useRef(null),finishTrigger=useRef(null),solutionDraft=useRef(null);
  const question=session?.current_question;
  const call=useInterviewCall(question,()=>{requestId.current=null;},sessionId);

  useEffect(()=>{
    let alive=true;
    setSession(null);
    setError('');
    apiRequest(`/interview/${sessionId}/voice`,{method:'POST'}).then(next=>{
      if(next.status==='completed'){clearCodeDraft(sessionId);clearSpokenDraft(sessionId);}
      if(alive)setSession(next);
    }).catch(failure=>{if(alive)setError(failure.message);});
    return()=>{alive=false;};
  },[sessionId,loadRevision]);

  useEffect(()=>{
    started.current=Date.now();
    requestId.current=null;
    const draft=readCodeDraft(sessionId,question?.id);
    const code=draft?.code[draft.language];
    solutionDraft.current=draft ? {language:draft.language,code} : null;
    setHasCodeDraft(Boolean(code?.trim()) && code !== question?.starter_code?.[draft?.language]);
  },[sessionId,question?.id,question?.starter_code]);

  useEffect(()=>{
    const dialog=finishDialog.current;
    if(!dialog)return;
    if(finishOpen)dialog.showModal();
    else if(dialog.open)dialog.close();
  },[finishOpen]);

  function accept(next){
    clearCodeDraft(sessionId);
    clearSpokenDraft(sessionId);
    setSession(next);
    requestId.current=null;
    if(next.status==='completed'){
      call.leave();
      navigate(`/interview/${sessionId}/report`,{replace:true});
    }
  }

  async function saveAnswer(skipped=false,solution=null){
    const coding=question.hands_on;
    const delivery=coding || skipped ? null : await call.finishAnswer();
    if(!coding && !skipped && !delivery?.transcript?.trim()){
      throw new Error('No spoken answer was captured. Check your microphone and speak again.');
    }
    requestId.current ||= crypto.randomUUID();
    return answerInterview({
      session_id:sessionId,question_id:question.id,version:session.version,request_id:requestId.current,
      answer:skipped || coding ? '' : delivery.transcript,skipped,delivery,
      ...(coding && !skipped ? {...solution,coding_observation:call.codingObservation()} : {}),
      latency_ms:Math.max(0,Math.min(86400000,Date.now()-started.current)),
    });
  }

  async function recover(failure){
    setError(failure.message);
    if(failure.status===409){
      try{
        const current=await apiRequest(`/interview/${sessionId}`);
        if(current.status==='completed')accept(current);
        else setSession(current);
        requestId.current=null;
      }catch(reloadError){setError(reloadError.message);}
    }
  }

  async function submit(skipped=false,solution=null){
    if(gate.current)return;
    gate.current=true;
    setBusy(true);
    setError('');
    try{accept(await saveAnswer(skipped,solution));}
    catch(failure){await recover(failure);}
    finally{gate.current=false;setBusy(false);}
  }

  function requestFinish(){
    finishTrigger.current=document.activeElement;
    setFinishOpen(true);
    void call.pauseTurn().catch(failure=>setError(failure.message));
  }

  function cancelFinish(){
    setFinishOpen(false);
    call.resumeTurn();
    finishTrigger.current?.focus();
  }

  async function finish(saveCurrent=false){
    if(gate.current)return;
    gate.current=true;
    setBusy(true);
    setError('');
    try{
      if(saveCurrent){
        const draft=readCodeDraft(sessionId,question.id);
        const solution=question.hands_on ? solutionDraft.current || (draft ? {language:draft.language,code:draft.code[draft.language]} : null) : null;
        if(question.hands_on && !solution)throw new Error('Your code draft is unavailable. Return to the editor and submit it before finishing.');
        const next=await saveAnswer(false,solution);
        call.leave();
        clearCodeDraft(sessionId);
        clearSpokenDraft(sessionId);
        setSession(next);
        requestId.current=null;
        if(next.status==='completed'){setFinishOpen(false);accept(next);return;}
      }
      const completed=await apiRequest(`/interview/${sessionId}/complete`,{method:'POST'});
      setFinishOpen(false);
      accept(completed);
    }catch(failure){await recover(failure);}
    finally{gate.current=false;setBusy(false);}
  }

  if(!session)return <main className="call-loading"><Link to="/dashboard">← Dashboard</Link>
    {error ? <><p role="alert">{error}</p><button className="spar-button" onClick={()=>setLoadRevision(value=>value+1)}>Retry opening interview</button></>
      : <p role="status">Opening your practice session…</p>}</main>;
  if(!question)return <main className="call-loading"><Link to={`/interview/${sessionId}/report`}>View completed interview report →</Link></main>;
  const last=session.answers?.at(-1);
  const hasDraft=question.hands_on ? hasCodeDraft : Boolean(call.voiceText?.trim() || call.interim?.trim() || call.status==='finalizing');
  return <>
    <CallRoom call={call} question={question} sessionId={sessionId} hasCoding={session.coding_practice} codingOnly={session.coding_only}
      finishing={finishOpen} durationMinutes={session.duration_minutes} targetRole={session.target_role} busy={busy} error={error}
      progress={session.progress} onSubmit={()=>submit()} onSkip={()=>submit(true)} onFinish={requestFinish}
      onCodeChange={solution=>{solutionDraft.current=solution;requestId.current=null;setHasCodeDraft(Boolean(solution.code?.trim()) && solution.code !== question.starter_code?.[solution.language]);}}
      onCodeSubmit={solution=>submit(false,solution)}
      feedback={session.mode==='practice' && last && !last.skipped ? last.evaluation : null}>
      <dialog ref={finishDialog} className="finish-dialog" aria-labelledby="finish-title"
        onCancel={event=>{event.preventDefault();if(!busy)cancelFinish();}}>
        <h2 id="finish-title">Finish your interview?</h2>
        <p>{session.progress.answered} of {session.progress.total} questions completed. Your submitted answers will be available in your feedback report.</p>
        {hasDraft && <p>Your current {question.hands_on ? 'code' : 'spoken answer'} has not been submitted. Save it before finishing, or finish with the answers already submitted.</p>}
        {error && <p role="alert" className="call-error">{error}</p>}
        <div className="finish-dialog-actions">
          {hasDraft && <button className="spar-button" disabled={busy} onClick={()=>finish(true)}>Save answer & finish</button>}
          <button className={hasDraft ? 'spar-button secondary' : 'spar-button'} disabled={busy} onClick={()=>finish(false)}>
            {busy ? 'Finishing…' : hasDraft ? 'Finish without current answer' : 'Finish & view feedback'}
          </button>
          <button className="text-action" disabled={busy} onClick={cancelFinish}>Keep practicing</button>
        </div>
      </dialog>
    </CallRoom>
  </>;
}
