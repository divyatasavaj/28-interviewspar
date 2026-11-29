import { Component, lazy, Suspense, useEffect, useState } from 'react';
import { apiRequest } from '../../api/auth';
import { readCodeDraft, writeCodeDraft } from '../../utils/codeDraft';

const SyntaxEditor = lazy(() => import('./SyntaxEditor'));

class EditorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) return <>
      <p role="status">The advanced editor could not load. You can continue writing and submitting below.</p>
      <textarea id="solution-code" aria-label="Your code" aria-describedby="editor-help"
        className="coding-fallback-editor" spellCheck={false} maxLength={12000}
        value={this.props.value} disabled={this.props.disabled}
        onChange={event => this.props.onChange(event.target.value)}/>
    </>;
    return this.props.children;
  }
}

function SampleResults({ output, samples }) {
  if (!output) return null;
  if (output.status !== 'evaluated') return <p role="status">{output.message || 'Sample execution is unavailable.'}</p>;
  return <div role="status">
    <p>{output.passed} of {output.total} sample tests passed.</p>
    {samples.length > 0 && <ul>{output.results.map((result, index) => (
      <li key={index} className="coding-sample-result">
        <strong>Sample {index + 1} · {result.passed ? 'Passed' : result.has_return_value ? 'Wrong return value' : result.status === 'Accepted' ? 'No JSON return value' : result.status}</strong>
        {!result.passed && <dl className="coding-output-comparison">
          <div><dt>Expected</dt><dd><code>{JSON.stringify(samples[index]?.expected)}</code></dd></div>
          <div><dt>Returned</dt><dd><code>{result.has_return_value ? JSON.stringify(result.actual).slice(0,1200) : 'No result'}</code></dd></div>
        </dl>}
        {result.diagnostic && <details className="coding-diagnostic" open><summary>Compiler / runtime details</summary><pre>{result.diagnostic}</pre></details>}
      </li>
    ))}</ul>}
  </div>;
}

export default function CodeEditor({ question, sessionId, onChange, onSubmit, onSkip, disabled = false }) {
  const [restored] = useState(() => readCodeDraft(sessionId, question.id));
  const [language, setLanguage] = useState(restored?.language || 'javascript');
  const [drafts, setDrafts] = useState(() => ({ ...question.starter_code, ...restored?.code }));
  const [panel, setPanel] = useState('editor');
  const [output, setOutput] = useState(null);
  const [running, setRunning] = useState(false);
  const [runner,setRunner]=useState({status:'checking',configured:false});
  const [runnerCheck,setRunnerCheck]=useState(0);
  useEffect(()=>{
    let active=true;
    const controller=new AbortController();
    setRunner({status:'checking',configured:false});
    apiRequest('/code/runner',{signal:controller.signal}).then(result=>{
      if(active)setRunner(result);
    }).catch(()=>{
      if(active)setRunner({status:'unknown',configured:false,message:'The test runner could not be checked. Check your connection and try again.'});
    });
    return()=>{active=false;controller.abort();};
  },[runnerCheck]);
  const code = drafts[language] || '';
  const samples = question.samples || [];
  const locked = running || disabled;
  const hasSolution = Boolean(code.trim()) && code !== question.starter_code?.[language];

  function change(value) {
    const updated = {...drafts, [language]:value};
    setDrafts(updated);
    writeCodeDraft(sessionId, question.id, language, updated);
    setOutput(null);
    onChange?.({ code: value, language });
  }

  function chooseLanguage(event) {
    const next = event.target.value;
    setLanguage(next);
    writeCodeDraft(sessionId, question.id, next, drafts);
    setOutput(null);
    onChange?.({ code: drafts[next] || '', language: next });
  }

  async function run() {
    if(running || disabled || !runner.configured)return;
    setPanel('tests');
    setRunning(true);
    setOutput(null);
    try {
      setOutput(await apiRequest('/code/run', {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, problem_id: question.problem_id, code, language }),
      }));
    } catch (error) {
      setOutput({ message: error.message });
    } finally {
      setRunning(false);
    }
  }

  return <section className="coding-editor" aria-label="Coding editor" data-panel={panel}>
    <h1 className="coding-exercise-title">{question.title}</h1>
    <nav className="coding-tabs" aria-label="Coding workspace">
      {['problem', 'editor', 'tests'].map(tab => <button key={tab} type="button" aria-pressed={panel === tab}
        onClick={() => setPanel(tab)}>{tab[0].toUpperCase() + tab.slice(1)}</button>)}
    </nav>
    <section className="coding-problem">
      <p>{question.prompt}</p>
      {samples.length > 0 && <details className="coding-samples" open>
        <summary>Sample tests</summary>
        <ol>{samples.map((sample, index) => <li key={index}>
          <code>solve({sample.args.map(arg => JSON.stringify(arg)).join(', ')})</code>
          <code>Expected return: {JSON.stringify(sample.expected)}</code>
        </li>)}</ol>
      </details>}
    </section>
    <div className="coding-solution">
      <label className="coding-language">Language
        <select aria-label="Code language" value={language} disabled={locked} onChange={chooseLanguage}>
          <option value="javascript">JavaScript</option>
          <option value="python">Python</option>
        </select>
      </label>
      <label htmlFor="solution-code">Your code</label>
      {restored && <span className="coding-draft-note">Draft restored from this tab</span>}
      <EditorBoundary value={code} disabled={locked} onChange={change}>
      <Suspense fallback={<p role="status">Loading code editor…</p>}>
        <SyntaxEditor key={language} value={code} language={language} disabled={locked} onChange={change}/>
      </Suspense>
      </EditorBoundary>
      <p id="editor-help" className="editor-help">Tab to indent · Escape, then Tab to leave the editor · {code.length.toLocaleString()}/12,000 characters</p>
    </div>
    <section className="coding-results" aria-label="Sample results">
      <h2>Sample results</h2>
      {running ? <p role="status">Running samples…</p> : output ? <SampleResults output={output} samples={samples}/>
        : runner.configured?<p>Run samples to check the displayed examples.</p>:null}
    </section>
    {!runner.configured && <div className="coding-runner-status" role="status">
        <p>{runner.status==='checking'?'Checking sample runner…':runner.message || 'Sample execution is unavailable on this installation.'}</p>
        {runner.status!=='checking' && <><p>You can write and save your solution. Sample and hidden tests need a connected code runner; correctness cannot be scored until it is available.</p>
          <button type="button" disabled={locked} onClick={()=>setRunnerCheck(value=>value+1)}>Check runner again</button></>}
      </div>}
    <div className="coding-actions">
      <button type="button" disabled={locked || !hasSolution || !runner.configured} onClick={run}>{running ? 'Running samples…' : 'Run samples'}</button>
      {onSkip && <button type="button" disabled={locked} onClick={onSkip}>Skip exercise</button>}
      {onSubmit && <button type="button" className="coding-submit" disabled={locked || !hasSolution}
        onClick={() => onSubmit({ code, language })}>{disabled ? 'Saving solution…' : 'Submit solution'}</button>}
    </div>
  </section>;
}
