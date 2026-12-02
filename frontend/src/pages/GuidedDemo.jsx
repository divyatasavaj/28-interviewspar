import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import VoicePanel from '../components/VoicePanel';
import FaceDetection from '../components/FaceDetection';
import InterviewAnalytics from '../components/InterviewAnalytics';
import { useInterviewCall } from '../hooks/useInterviewCall';
import { useWebcam } from '../hooks/useWebcam';
import { apiRequest } from '../api/auth';
import '../styles/guided-demo.css';

const question = {
  id: 'demo-teamwork', round: 'hr', type: 'text', evaluation_kind: 'behavioral',
  prompt: 'Tell me about a project or responsibility you owned. What did you contribute?',
};
const exampleAnswer = 'In a university team project, I owned the order-tracking screen. Customers could not tell whether an order had been saved, so I added clear loading and confirmation states and checked the failure cases with our backend developer. I tested the screen with five classmates and used their feedback to simplify the wording. We delivered the screen before the demo, and every tester could identify the order status without asking for help. I learned to test the feedback a user sees, as well as the successful request.';
const steps = ['Read the question', 'Answer & review', 'See feedback'];

function DemoExperience({ onRestart }) {
  const [step, setStep] = useState(0);
  const [mode, setMode] = useState('');
  const [exampleReviewed, setExampleReviewed] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [submittedAnswer, setSubmittedAnswer] = useState('');
  const [detector, setDetector] = useState({ status: 'off' });
  const [faces, setFaces] = useState(null);
  const [recording, setRecording] = useState(false);
  const [clipUrl, setClipUrl] = useState('');
  const [clipError, setClipError] = useState('');
  const [clipNotice, setClipNotice] = useState('');
  const [capturedAnswer, setCapturedAnswer] = useState('');
  const recorder = useRef(null);
  const recordingTimer = useRef(null);
  const stopResolver = useRef(null);
  const stopPromise = useRef(null);
  const stopFallback = useRef(null);
  const clipUrlRef = useRef('');
  const alive = useRef(true);
  const gate = useRef(false);
  const reviewedSubmission = useRef(null);
  const requestController = useRef(null);
  const heading = useRef(null);
  const call = useInterviewCall(question, () => {});
  const webcam = useWebcam();
  const speechAvailable = typeof window !== 'undefined' && Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);

  useEffect(() => {
    if (step) heading.current?.focus();
  }, [step]);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      requestController.current?.abort();
      clearTimeout(recordingTimer.current);
      clearTimeout(stopFallback.current);
      const capture = recorder.current;
      if (capture) {
        capture.ondataavailable = null;
        capture.onstop = null;
        capture.onerror = null;
        if (capture.state === 'recording') {
          try { capture.stop(); } catch { /* Releasing the camera also ends capture. */ }
        }
      }
      if (clipUrlRef.current) URL.revokeObjectURL(clipUrlRef.current);
      stopResolver.current?.();
    };
  }, []);

  function observe(detected) {
    setFaces(detected);
    const video = webcam.videoRef.current;
    call.observeFaces(detected, video?.videoWidth, video?.videoHeight);
  }

  function settleRecordingStop() {
    clearTimeout(stopFallback.current);
    stopResolver.current?.();
    stopResolver.current = null;
    stopPromise.current = null;
  }

  function stopRecording() {
    clearTimeout(recordingTimer.current);
    if (stopPromise.current) return stopPromise.current;
    const capture = recorder.current;
    if (!capture || capture.state !== 'recording') return Promise.resolve();
    const pending = new Promise(resolve => { stopResolver.current = resolve; });
    stopPromise.current = pending;
    stopFallback.current = setTimeout(() => {
      capture.ondataavailable = null;
      capture.onstop = null;
      capture.onerror = null;
      recorder.current = null;
      if (alive.current) {
        setRecording(false);
        setClipError('The camera clip could not finish. Your answer can still receive feedback.');
      }
      settleRecordingStop();
    }, 3000);
    try {
      capture.stop();
    } catch {
      recorder.current = null;
      if (alive.current) {
        setRecording(false);
        setClipError('The camera clip could not finish. Your answer can still receive feedback.');
      }
      settleRecordingStop();
    }
    return pending;
  }

  function recordClip() {
    setClipError('');
    setClipNotice('');
    const stream = webcam.videoRef.current?.srcObject;
    if (!stream?.active || typeof MediaRecorder === 'undefined') {
      setClipError('Camera recording is unavailable in this browser. You can still answer and review feedback.');
      return;
    }
    try {
      if (clipUrlRef.current) URL.revokeObjectURL(clipUrlRef.current);
      clipUrlRef.current = '';
      setClipUrl('');
      const mimeType = ['video/webm;codecs=vp8', 'video/webm', 'video/mp4'].find(type => MediaRecorder.isTypeSupported(type));
      const capture = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      const chunks = [];
      capture.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      capture.onerror = () => {
        clearTimeout(recordingTimer.current);
        capture.ondataavailable = null;
        capture.onstop = null;
        capture.onerror = null;
        recorder.current = null;
        webcam.stop();
        if (alive.current) {
          setRecording(false);
          setClipError('The camera clip could not be recorded. Your spoken answer can still be submitted.');
        }
        settleRecordingStop();
      };
      capture.onstop = () => {
        if (recorder.current !== capture) return;
        clearTimeout(recordingTimer.current);
        recorder.current = null;
        if (alive.current) {
          setRecording(false);
          if (chunks.length) {
            const url = URL.createObjectURL(new Blob(chunks, { type: capture.mimeType || 'video/webm' }));
            clipUrlRef.current = url;
            setClipUrl(url);
          }
        }
        settleRecordingStop();
      };
      recorder.current = capture;
      capture.start(1000);
      setRecording(true);
      recordingTimer.current = setTimeout(() => {
        if (alive.current) setClipNotice('The two-minute camera clip is ready to review.');
        void stopRecording();
      }, 120000);
    } catch {
      setRecording(false);
      setClipError('Camera recording could not start. You can continue with the spoken answer.');
    }
  }

  async function stopCamera() {
    await stopRecording();
    webcam.stop();
  }

  async function useExampleInstead() {
    call.leave();
    await stopCamera();
    if (!alive.current) return;
    if (clipUrlRef.current) URL.revokeObjectURL(clipUrlRef.current);
    clipUrlRef.current = '';
    setClipUrl('');
    reviewedSubmission.current = null;
    setCapturedAnswer('');
    setError('');
    setMode('example');
  }

  async function submitAnswer() {
    if (gate.current) return;
    gate.current = true;
    setBusy(true);
    setError('');
    try {
      let payload = reviewedSubmission.current;
      if (!payload) {
        const delivery = mode === 'personal' ? await call.finishAnswer() : null;
        if (!alive.current) return;
        const answer = mode === 'example' ? exampleAnswer : delivery?.transcript?.trim();
        if (!answer) throw new Error('No spoken answer was captured. Start the microphone and try again, or use the example answer.');
        payload = { answer, ...(delivery ? { delivery } : {}) };
        reviewedSubmission.current = payload;
        setCapturedAnswer(answer);
      }
      await stopRecording();
      if (!alive.current) return;
      call.leave();
      webcam.stop();
      requestController.current = new AbortController();
      const feedback = await apiRequest('/interview/demo-feedback', { method: 'POST', body: JSON.stringify(payload), signal: requestController.current.signal });
      if (!alive.current) return;
      setSubmittedAnswer(payload.answer);
      setResult(feedback);
      setStep(2);
    } catch (failure) {
      if (alive.current) setError(failure.message);
    } finally {
      gate.current = false;
      if (alive.current) setBusy(false);
    }
  }

  function chooseMode(next) {
    setMode(next);
    setStep(1);
    setError('');
  }

  const hasVideoPanel = mode === 'personal' && step > 0;
  return <div className="guided-demo">
    <Navbar />
    <main className="workspace-page demo-page page-enter">
      <header className="demo-heading">
        <div><p className="section-kicker">Try the interview flow</p><h1>Try one interview answer.</h1>
          <p>About two minutes to learn how to answer, review, and use your feedback. No account needed.</p></div>
        <Link className="text-action" to="/interview/start">Set up a full practice session</Link>
      </header>
      <ol className="demo-stepper" aria-label="Guided demo progress">{steps.map((label, index) => <li key={label} aria-current={step === index ? 'step' : undefined} data-completed={step > index}>{label}</li>)}</ol>
      <div className={hasVideoPanel ? 'demo-layout' : 'demo-layout demo-layout--single'}>
        <section className="demo-card demo-step" aria-labelledby="demo-step-title">
          <p className="section-kicker">{step === 2 ? 'Your practice feedback' : 'HR & behavioral example'}</p>
          <h2 id="demo-step-title" ref={heading} tabIndex={-1}>{step === 0 ? 'Your practice question' : step === 1 ? 'Answer, then review before sending' : 'Review what worked and what to try next'}</h2>
          {step < 2 && <blockquote className="demo-question">{question.prompt}</blockquote>}
          {step === 0 && <>
            <p>Describe the situation, your own contribution, and what happened as a result. A coursework or personal project works too.</p>
            <div className="demo-intro-options">
              <div><button className="spar-button" onClick={() => chooseMode('example')}>Use example answer</button></div>
              <div><button className="spar-button secondary" onClick={() => chooseMode('personal')}>Try my own answer</button></div>
            </div>
          </>}
          {step === 1 && mode === 'example' && <>
            <p className="demo-example-label">Example answer</p>
            <p className="demo-example-transcript">{exampleAnswer}</p>
            {!exampleReviewed ? <><p>Select Review transcript to check the answer before sending it.</p><button className="spar-button" onClick={() => setExampleReviewed(true)}>Review example transcript</button></>
              : <><p>The answer names the person’s contribution and an observed result. Select Send example answer to open its feedback.</p><button className="spar-button" disabled={busy} onClick={submitAnswer}>{busy ? 'Getting feedback…' : 'Send example answer'}</button></>}
          </>}
          {step === 1 && mode === 'personal' && <>
            {!call.enabled && !capturedAnswer && <>
              <p>Use Chrome or Edge for spoken captions. After speaking, select <strong>Review transcript</strong>, then <strong>Send spoken answer</strong>.</p>
              <label className="demo-consent"><input type="checkbox" checked={consent} onChange={event => setConsent(event.target.checked)}/>I agree to browser speech recognition. The browser may send audio to its speech provider. The demo sends the recognized text and observations for feedback.</label>
              {!speechAvailable && <p role="status">Speech recognition is unavailable in this browser. You can use the example answer to complete this demo.</p>}
              <div className="demo-actions"><button className="spar-button" disabled={!consent || !speechAvailable || busy} onClick={call.join}>Start my answer</button><button className="text-action" disabled={busy} onClick={useExampleInstead}>Use example answer</button></div>
            </>}
            {call.enabled && <><VoicePanel call={call} disabled={busy} submitError={error} onSubmit={submitAnswer} onSkip={onRestart}/><button className="text-action demo-device-fallback" disabled={busy} onClick={useExampleInstead}>Use example answer instead</button></>}
            {capturedAnswer && !call.enabled && <div className="demo-submission-retry"><h3>Your reviewed answer</h3><p className="demo-example-transcript">{capturedAnswer}</p><button className="spar-button" disabled={busy} onClick={submitAnswer}>{busy ? 'Getting feedback…' : 'Retry feedback'}</button></div>}
          </>}
          {error && !(call.enabled && mode === 'personal') && <p className="inline-error" role="alert">{error}</p>}
          {step === 2 && result && <div className="demo-feedback">
            {mode === 'example' && <p className="demo-example-label">Feedback on the example answer</p>}
            <section className="demo-feedback-summary"><h3>Answer guidance</h3><p>{result.evaluation?.feedback}</p>
              {Number.isFinite(result.evaluation?.communication_score) && <p className="demo-structure-indicator">Answer structure indicator <strong>{result.evaluation.communication_score}/100</strong></p>}
              <p className="demo-caption">This indicator uses transcript length and example, reasoning, and outcome cues. Check the answer’s relevance and accuracy yourself.</p>
            </section>
            <details className="demo-reviewed-answer" open><summary>Your submitted {mode === 'example' ? 'example ' : ''}answer</summary><p>{submittedAnswer}</p></details>
            {result.guidance && <section className="demo-answer-guidance"><h3>A way to make your next answer stronger</h3>
              <p>{result.guidance.approach}</p>{result.guidance.mistake && <p><strong>Common mistake</strong> · {result.guidance.mistake}</p>}
              {result.guidance.example && <details><summary>{result.guidance.example_label || 'Example spoken answer'}</summary><p>{result.guidance.example}</p></details>}
            </section>}
            {result.delivery ? <InterviewAnalytics delivery={result.delivery}/> : <p className="demo-observations-note">{mode === 'example' ? 'No microphone or camera observations were collected for this example.' : 'Device observations were unavailable for this answer.'} In your own video session, feedback can show measured speaking pace, pauses, framing, and tab visibility when enough evidence is available.</p>}
            <div className="demo-actions"><button className="spar-button secondary" onClick={onRestart}>Try the demo again</button><Link className="spar-button" to="/interview/start">Start my practice</Link></div>
            <nav className="demo-next-tracks" aria-label="Practice tracks after the demo"><Link to="/interview/start?persona=hr">HR practice</Link><Link to="/interview/start">Technical practice</Link><Link to="/interview/start?track=coding">Coding practice</Link></nav>
          </div>}
        </section>
        {hasVideoPanel && <aside className="demo-card demo-video-panel" aria-label="Your local camera practice">
          <h2>{step === 2 ? 'Review your camera clip' : 'Optional camera practice'}</h2>
          <p>Check your framing while you answer. Camera frames stay on this device.</p>
          <div className="demo-camera-frame" hidden={step === 2 || !webcam.on}>
            <video ref={webcam.videoRef} autoPlay muted playsInline aria-label="Your local demo camera preview"/>
            {webcam.on && <FaceDetection active videoRef={webcam.videoRef} onFacesDetected={observe} onDebug={setDetector}/>}
          </div>
          {step === 1 && <>
            {!webcam.on && <div className="demo-camera-empty"><p>{webcam.pending ? 'Connecting camera…' : 'Camera is off'}</p></div>}
            {webcam.on && <p className="demo-camera-status" role="status">{detector.status !== 'ready' ? 'Face detection unavailable or loading' : faces?.length ? 'Face visible in the preview' : 'No face detected in the preview'}</p>}
            <button className="spar-button secondary" disabled={busy} onClick={webcam.on || webcam.pending ? stopCamera : webcam.start}>{webcam.pending ? 'Cancel camera' : webcam.on ? 'Turn camera off' : 'Enable camera'}</button>
            {webcam.on && <div className="demo-clip-controls"><p>A camera clip records video only, for up to two minutes. Replay it here to review framing and posture. The clip is cleared when you leave or restart the demo.</p>
              <button className="spar-button secondary" disabled={busy} onClick={recording ? stopRecording : recordClip}>{recording ? 'Stop camera recording' : 'Record camera practice clip'}</button>
              {recording && <p role="status">Recording your local camera clip…</p>}
            </div>}
          </>}
          {clipUrl && <div className="demo-clip-playback"><h3>Local camera replay · silent video</h3><video src={clipUrl} controls playsInline aria-label="Your silent local camera replay"/><p>Look for comfortable framing and a clear view of your face. Use the transcript to review what you said.</p></div>}
          {step === 2 && !clipUrl && <p>You did not record a camera clip. You can try again with the camera enabled.</p>}
          {(webcam.error || clipError) && <p role="status" className="inline-error">{clipError || webcam.error}</p>}
          {clipNotice && <p role="status">{clipNotice}</p>}
        </aside>}
      </div>
      <p className="demo-privacy">The demo is not saved to interview history. Feedback uses your submitted text and measurements. Your camera clip stays in this tab.</p>
    </main>
  </div>;
}

export default function GuidedDemo() {
  const [revision, setRevision] = useState(0);
  return <DemoExperience key={revision} onRestart={() => setRevision(value => value + 1)}/>;
}
