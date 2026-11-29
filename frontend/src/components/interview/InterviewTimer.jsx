import { useEffect, useRef, useState } from 'react';
import { readInterviewTimer, timerSnapshot, writeInterviewTimer } from '../../utils/interviewTimer';

export default function InterviewTimer({ sessionId, minutes, running, busy, onFinish }) {
  const timer = useRef(null);
  if (!timer.current) timer.current = readInterviewTimer(sessionId);
  const [elapsed, setElapsed] = useState(timer.current.elapsed);
  const [extra, setExtra] = useState(timer.current.extra);

  useEffect(() => {
    const state = timerSnapshot(timer.current);
    timer.current = {...state, since:running ? Date.now() : null};
    setElapsed(state.elapsed);
    writeInterviewTimer(sessionId, timerSnapshot(timer.current));
    if (!running) return;
    const tick = setInterval(() => {
      setElapsed(timerSnapshot(timer.current).elapsed);
      writeInterviewTimer(sessionId, timerSnapshot(timer.current));
    }, 1000);
    return () => {
      clearInterval(tick);
      timer.current = timerSnapshot(timer.current);
      writeInterviewTimer(sessionId, timerSnapshot(timer.current));
    };
  }, [sessionId, running]);

  if (!minutes) return null;
  const remaining = Math.max(0, minutes * 60000 + extra - elapsed);
  const seconds = Math.ceil(remaining / 1000);
  const label = String(Math.floor(seconds / 60)).padStart(2, '0') + ':' + String(seconds % 60).padStart(2, '0');
  function extend() {
    timer.current.extra += 300000;
    writeInterviewTimer(sessionId, timerSnapshot(timer.current));
    setExtra(timer.current.extra);
  }

  return <div className="interview-timer" data-expired={!remaining}>
    <div className="interview-timer-reading"><strong role="timer" aria-label="Practice time remaining">{label}</strong>
      <span>{remaining ? running ? 'remaining' : 'paused' : 'Time target reached'}</span></div>
    {!remaining && <div className="interview-time-notice" role="status">
      <p>You’ve reached your time target. Finish your current answer, or add five minutes.</p>
      <button type="button" disabled={busy} onClick={onFinish}>Finish & review</button>
      <button type="button" onClick={extend}>Add 5 minutes</button>
    </div>}
  </div>;
}
